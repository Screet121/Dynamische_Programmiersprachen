# Coffee Machine - agent guide

This student project has a Windows PySide6 GUI and a three-drink console
interface. Keep the shared backend in `main.py` import-safe and changes
proportionate to the learning project. See README.md for launch commands,
operator controls and catalog editing.

## GUI and catalog

- `python main.py` opens `gui.MachineView`. `python main.py --console` runs the
  coin interface. Keep GUI and Windows audio imports out of the console path.
- `gui.py` reads `prices.csv` by exact drink name. `ROWS`, `ROW_EDGES` and
  tile geometry describe 26 positions on a 768 × 512 reference grid. The
  rendered image retains its own aspect ratio. Use the same frame and
  `target_at` hit test for clicks and hover when changing the layout.
- The intended single master catalog is still an open design issue. A price
  edit needs only the CSV. Adding a product also requires a tile definition
  and matching artwork. A missing tile price stops startup. Extra CSV products
  have no visible tile. Keep names aligned when renaming products.
- The GUI card reader accepts the selected price in integer cents. Preserve
  the transition from payment acceptance to `rsc/sucess.png` (asset spelling)
  before `confirm.wav` starts. Keep this image through `brewing.wav`, then
  show `ready.png` for five seconds and clear selection and credit. Input is
  disabled during this cycle. Audio uses Windows-only `winsound`.

## Backend invariants

- `RESOURCE_CAPACITIES` holds refill targets (2000 ml water, 500 g coffee,
  1000 ml oat milk). `RESOURCE_TANKS` holds current stock. GUI `RECIPES`
  maps Espresso, Cappuccino and Latte Macchiato to backend menu entries.
  GUI items without mappings record revenue and skip ingredient checks and
  deductions. Define actual recipes before extending stock accounting.
- `card_sale` checks mapped ingredients before accepting payment and deducts
  them once on success. Card sales increase `EARNED_CENTS` and leave
  `CASH_DRAWER` untouched. Console orders go through `pour_coffee`, which
  checks stock, calls `pay_coffee` and deducts ingredients only after success.
- Keep coin denominations, drawer counts and earnings distinct. `COINS` and
  `CASH_DRAWER` use integer cent keys. Inserted coins stay in escrow until
  `complete_payment` finds exact change from drawer plus escrow using bounded
  combinations. Cancellation, underpayment and unavailable change refund the
  entire tender. Preserve the empty initial drawer.
- Console startup reads `console_prices.csv` for its three menu entries and
  validates prices in 10-cent increments. Card prices support whole cents.
  Convert euro prices to cents at the payment boundary.

## Reports and persistence

- Console `report` writes `levels.txt`. A shortage also generates a report.
  Console `replenish` restores tank capacities and preserves cash and earnings.
  The timestamped replenishment log remains outstanding.
- Both interfaces restore `machine_state.csv` on startup and save on orderly
  shutdown. Paths for reports and snapshots follow the working directory.
  The snapshot schema is `item,value` with one row per tank, per denomination
  (`coins_<denomination>_cents`) and `earned_cents`. Validate the complete
  snapshot before applying it and replace the old file atomically. Concurrent
  instances can overwrite each other's changes.

## Verification

Install development dependencies and hooks as documented in README.md. Run
the following checks from the project root.

```powershell
python -m pytest
python -m black --check .
python -m pylint main.py gui.py tests/test_ordering.py
python -m mypy .
```

`tests/test_ordering.py` covers console ordering, transactions and CSV
persistence. Run `python tests/test_ordering.py` when changing test imports.
For GUI changes, also exercise tile and reader hit areas after resizing,
cursor feedback, payment and sound order, the ready timeout and menu reset
on Windows. Keep automated tests free of real delays and interactive input.

Pre-commit checks Black and staged Python files with Pylint. Pre-push runs
pytest and Mypy. Hook environments are isolated and currently omit PySide6.
GitHub Actions runs Black, Pylint and Mypy on Ubuntu with Python 3.12. It
does not exercise the Windows GUI or run pytest.

Preserve unrelated user work, IDE files and assets. Do not commit or push
unless requested.
