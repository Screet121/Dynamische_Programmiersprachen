"""Interactive coffee machine with menu selection and coin payments."""

import csv
import time
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import NamedTemporaryFile

STATE_FILE = Path("machine_state.csv")
PRICES_FILE = Path(__file__).resolve().with_name("console_prices.csv")

# Temporary capacities & menu; will be moved to separate file later
MACHINE_CURRENCY = "€"
RESOURCE_CAPACITIES = {
    "water": 2000,
    "coffee": 500,
    "oat_milk": 1000,
}  # Max capacities of each ingredient. Will be moved to external config file later.
RESOURCE_TANKS: dict[str, int] = {}  # Actual tank levels


# All coin values and earned money are stored as integer euro cents.
COINS = {10: "10 Cent", 20: "20 Cent", 50: "50 Cent", 100: "1 Euro", 200: "2 Euro"}
CASH_DRAWER = dict.fromkeys(COINS, 0)
EARNED_CENTS = 0

menu = {
    "(1) Latte": {
        "price": 5.0,
        "recipe": {"water": 100, "coffee": 25, "oat_milk": 250},
    },
    "(2) Espresso": {
        "price": 3.0,
        "recipe": {"water": 50, "coffee": 20, "oat_milk": 0},
    },
    "(3) Cappuccino": {
        "price": 4.5,
        "recipe": {"water": 250, "coffee": 25, "oat_milk": 100},
    },
}


def read_csv_values(path: Path, header: tuple[str, str]) -> dict[str, str]:
    """Read a two-column CSV with unique keys."""
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source, strict=True)
        if next(rows, []) != list(header):
            raise ValueError(f"{path}: expected columns {', '.join(header)}")
        values: dict[str, str] = {}
        for key, value in rows:
            if key in values:
                raise ValueError(f"{path}: duplicate key {key!r}")
            values[key] = value
    return values


def load_prices() -> None:
    """Load euro prices that can be paid using the accepted coins."""
    values = read_csv_values(PRICES_FILE, ("drink", "price_eur"))
    drinks = {item.split(" ", 1)[1]: item for item in menu}
    if values.keys() != drinks.keys():
        raise ValueError(f"{PRICES_FILE}: expected one price for each menu drink")

    prices = {}
    for drink, value in values.items():
        try:
            price = Decimal(value)
            valid = price.is_finite() and price > 0 and price % Decimal("0.10") == 0
        except InvalidOperation as error:
            raise ValueError(f"{PRICES_FILE}: invalid price for {drink}") from error
        if not valid:
            raise ValueError(f"{PRICES_FILE}: invalid price for {drink}")
        prices[drinks[drink]] = price

    for item, price in prices.items():
        menu[item]["price"] = price


def load_state() -> None:
    """Restore a complete snapshot, or start with full tanks and an empty drawer."""
    global EARNED_CENTS  # pylint: disable=global-statement
    coin_keys = {value: f"coins_{value}_cents" for value in COINS}
    try:
        raw = read_csv_values(STATE_FILE, ("item", "value"))
    except FileNotFoundError:
        replenish_tanks()
        CASH_DRAWER.update(dict.fromkeys(COINS, 0))
        EARNED_CENTS = 0
        return

    if raw.keys() != {*RESOURCE_CAPACITIES, *coin_keys.values(), "earned_cents"}:
        raise ValueError(f"{STATE_FILE}: missing or unknown snapshot items")
    values = {key: int(value) for key, value in raw.items()}
    if any(value < 0 for value in values.values()) or any(
        values[resource] > capacity
        for resource, capacity in RESOURCE_CAPACITIES.items()
    ):
        raise ValueError(f"{STATE_FILE}: snapshot values are out of range")

    RESOURCE_TANKS.clear()
    RESOURCE_TANKS.update(
        {resource: values[resource] for resource in RESOURCE_CAPACITIES}
    )
    CASH_DRAWER.update({value: values[key] for value, key in coin_keys.items()})
    EARNED_CENTS = values["earned_cents"]


def save_state() -> None:
    """Write a complete snapshot before replacing the previous one."""
    snapshot = NamedTemporaryFile(
        mode="w", encoding="utf-8", newline="", dir=STATE_FILE.parent, delete=False
    )
    temporary_path = Path(snapshot.name)
    try:
        with snapshot:
            writer = csv.writer(snapshot)
            writer.writerow(("item", "value"))
            writer.writerows(RESOURCE_TANKS.items())
            writer.writerows(
                (f"coins_{value}_cents", count) for value, count in CASH_DRAWER.items()
            )
            writer.writerow(("earned_cents", EARNED_CENTS))
        temporary_path.replace(STATE_FILE)
    finally:
        temporary_path.unlink(missing_ok=True)


def display_menu():
    """Prompt until a valid drink is selected, or exit the program."""
    for item, details in menu.items():
        print(f"{item}: {details['price']:.2f}{MACHINE_CURRENCY}")

    while True:
        order = input("Choose a drink (1-3), or off to shut down:\n").strip().lower()
        if order in {"exit", "off"}:
            generate_report()
            raise SystemExit
        if order == "report":
            generate_report()
            continue
        if order == "replenish":
            replenish_tanks()
            continue
        try:
            selection = int(order)
        except ValueError:
            print("Invalid order. Please try again.")
            continue
        if 1 <= selection <= len(menu):
            return list(menu)[selection - 1]
        print("Invalid order. Please try again.")


def pour_coffee(order):
    """Simulate pouring the selected drink after checking stock and payment."""
    if check_ingredients(order):
        if pay_coffee(order):
            deduct_ingredients(order)
            item = order[order.find(" ") + 1 :]
            print(f"Pouring {item}...")
            time.sleep(3)
            print(f"{item} is ready!")
        else:
            print("Payment was not successful")


def find_change(amount, available):
    """Find exact change with bounded coin counts; return None if impossible."""
    combinations = {0: dict.fromkeys(COINS, 0)}
    for value in sorted(COINS, reverse=True):
        for total, counts in list(combinations.items()):
            limit = min(available[value], (amount - total) // value)
            for count in range(1, limit + 1):
                new_total = total + count * value
                if new_total not in combinations:
                    combination = counts.copy()
                    combination[value] = count
                    combinations[new_total] = combination
    return combinations.get(amount)


def refund(inserted):
    """Return escrowed coins without changing the cash drawer."""
    amount = sum(value * count for value, count in inserted.items())
    print(f"Refund: {amount / 100:.2f}{MACHINE_CURRENCY}")


def complete_payment(price, inserted):
    """Commit cash and sales earnings only if exact change is available."""
    global EARNED_CENTS  # pylint: disable=global-statement
    paid = sum(value * count for value, count in inserted.items())
    available = {value: CASH_DRAWER[value] + inserted[value] for value in COINS}
    change = find_change(paid - price, available)
    if change is None:
        print("Cannot make exact change. Order refused.")
        refund(inserted)
        return False
    for value in COINS:
        CASH_DRAWER[value] = available[value] - change[value]
    EARNED_CENTS += price
    if paid > price:
        print(f"You get: {(paid - price) / 100:.2f}{MACHINE_CURRENCY} back")
    return True


def pay_coffee(order):
    """Collect coins in escrow; refund cancellations and refused payments."""
    price = round(menu[order]["price"] * 100)
    inserted = dict.fromkeys(COINS, 0)
    paid = 0
    print(f"Your total is: {price / 100:.2f}{MACHINE_CURRENCY}")
    for number, label in enumerate(COINS.values(), start=1):
        print(f"({number}) {label}")

    while paid < price:
        try:
            coin = input("Coin (1-5), done, cancel, or off: ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            refund(inserted)
            raise SystemExit from None
        if coin in {"done", "cancel", "exit", "off"}:
            print(
                "Insufficient payment. Order refused."
                if coin == "done"
                else "Order cancelled."
            )
            refund(inserted)
            if coin == "off":
                raise SystemExit
            return False
        try:
            selection = int(coin)
        except ValueError:
            print("Invalid coin. Please try again.")
            continue
        if not 1 <= selection <= len(COINS):
            print("Invalid coin. Please try again.")
            continue
        value = list(COINS)[selection - 1]
        inserted[value] += 1
        paid += value
    return complete_payment(price, inserted)


def check_ingredients(order):
    """Check availability without changing stock or accepting payment."""

    recipe = menu[order]["recipe"]
    for ingredient, required in recipe.items():
        if RESOURCE_TANKS[ingredient] < required:
            print(f"Insufficient ingredient: {ingredient}!")
            generate_report()
            print("Check ingredients in report file!")
            return False

    return True


def deduct_ingredients(order):
    """Consume ingredients only after a successful payment."""
    recipe = menu[order]["recipe"]
    for ingredient, required in recipe.items():
        RESOURCE_TANKS[ingredient] -= required


def card_sale(price_cents: int, recipe_order: str | None) -> bool:
    """Accept an exact card payment and consume any configured recipe."""
    global EARNED_CENTS  # pylint: disable=global-statement
    if recipe_order is not None:
        if not check_ingredients(recipe_order):
            return False
        deduct_ingredients(recipe_order)
    EARNED_CENTS += price_cents
    return True


def generate_report():
    """Generate a report with the remaining contents of resources."""
    report_file = "levels.txt"

    with open(report_file, "w", encoding="utf-8") as report:
        print("=== Coffee Machine Ingredient Levels ===\n", file=report)
        for ingredient, amount in RESOURCE_TANKS.items():
            print(
                f"{ingredient[:1].upper()}{ingredient[1:]}:",
                f"{amount}/{RESOURCE_CAPACITIES[ingredient]}",
                file=report,
            )
        print(
            f"\nMoney Earned since last emptying: {EARNED_CENTS / 100}€\n",
            f"\n\nReport generated on {datetime.now().strftime('%B %d, %Y')}",
            f"at {datetime.now().strftime('%H:%M:%S')}",
            file=report,
        )
    print(f"Report Generated to {report_file}")


def replenish_tanks():
    """Replenishes all resources of the machine"""
    for ingredient, capacity in RESOURCE_CAPACITIES.items():
        RESOURCE_TANKS[ingredient] = capacity


def main():
    """Run the interactive ordering loop."""
    try:
        load_prices()
        load_state()
    except (OSError, ValueError, csv.Error) as error:
        raise SystemExit(f"Cannot load coffee machine data: {error}") from None

    try:
        while True:
            pour_coffee(display_menu())
            time.sleep(2)
    except (SystemExit, EOFError, KeyboardInterrupt):
        try:
            save_state()
        except OSError as error:
            raise SystemExit(f"Cannot save {STATE_FILE}: {error}") from None
        raise SystemExit from None


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["--console"]:
        main()
    else:
        from gui import run

        run(sys.modules[__name__])
