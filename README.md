# Konzepte dynamischer Programmiersprachen (Python) | FOM Hochschulzentrum Düsseldorf | B.Sc Wirtschaftsinformatik

Repo für die Aufgabe "Coffee Machine" innerhalb des Moduls.

## Using the machine

The default interface is a Windows desktop GUI. It requires Python 3.12 or
later, PySide6 for the window, and the Windows `winsound` module for playback.
From the project directory, run the following commands.

```powershell
python -m pip install -r requirements.txt
python main.py
```

Select one of the 26 drink tiles on the machine. The right side of the display
shows `GUTHABEN` and the selected price. A pointing hand marks active tiles and,
after selection, the card reader. Click the reader to simulate paying the exact
price. The success image appears as `confirm.wav` starts and stays on screen
during `brewing.wav`. The ready screen lasts five seconds, then the menu returns
with zero credit.

### Payment and ingredients

The GUI currently accepts simulated card payments only. Each accepted payment
adds the sale price to earnings and leaves the coin drawer untouched. Espresso,
Cappuccino and Latte Macchiato check and consume their configured ingredients.
The other 23 drinks can be purchased even with empty tanks because they have
no recipe mapping yet.

The console provides the existing coin workflow for Latte, Espresso and
Cappuccino. Run `python main.py --console`, select a drink with `1` through
`3`, then use `1` through `5` for 10, 20, 50, 100 or 200 cents. Payment
completes when the price is reached. The drawer starts empty. If exact change
cannot be made from the drawer and inserted coins, the machine refunds the
payment. During payment, `done` ends an underpaid order, `cancel` or `exit`
cancels it, and `off` shuts down. Each returns the inserted coins.

At the console drink menu, `report` writes current levels and earnings to
`levels.txt`, `replenish` fills the tanks, and `off` or `exit` shuts down.
Refills currently have no history log.

### Changing prices and adding drinks

- **Change a GUI price** in `prices.csv`. Keep the exact drink name and use a
  positive euro amount in whole cents. Restart the GUI to reload it. CSV row
  order does not affect the tile mapping.
- **Add or rename a GUI drink** in both `prices.csv` and `gui.py` (`ROWS`).
  The CSV supplies prices, while the labels are part of
  `rsc/vending-machine.png`. A CSV-only addition has no clickable tile, and a
  tile with a missing price prevents startup. Update the artwork and hit areas
  when the layout changes. To track ingredients, define a backend recipe and
  map the tile to it in `gui.py` (`RECIPES`).
- **Change a console price** in `console_prices.csv`. Console prices use
  multiples of EUR 0.10 to match the available coins. Both price files live
  next to `main.py` and use the header `drink,price_eur`.

### Saved state

Both interfaces load and save `machine_state.csv` in the **working directory**.
Launch them from the same directory to share tank levels, coin counts and
earnings. The first run starts with full tanks, an empty drawer and zero
earnings. The snapshot is written on normal shutdown. Run one instance at a
time when sharing a snapshot, since each instance saves its own in-memory state.

## Local Git checks

Install development dependencies and enable both hooks after cloning:

```powershell
python -m pip install -r requirements-dev.txt
python -m pre_commit install --install-hooks
```

Use the project's virtual environment for these commands. On Windows, you can
replace `python` with `.\.venv\Scripts\python.exe` without activating it.

- Before committing: Black checks formatting across the project; Pylint checks
  staged Python files. Black reports formatting changes rather than applying them.
- Before pushing: pytest runs the full test suite and Mypy checks the project.

Run both stages manually before committing or pushing:

```powershell
python -m pre_commit run --all-files
python -m pre_commit run --all-files --hook-stage pre-push
```

To fix formatting, run `python -m black .`, review the changes, and stage them.
Hooks install their tools in isolated environments on first setup, which requires
network access. Subsequent runs reuse those environments and do not require an
activated virtual environment. Install the hooks again if you recreate `.venv`.
GitHub Actions remains the final check; hooks use your local Python version,
while CI uses Python 3.12.
