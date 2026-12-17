# PickPath

PickPath is a desktop warehouse picking planner built with Python, Tkinter
and sqlite3. Use Python 3.10+ with Tk installed. No pip packages are required.

Run `python main.py` in the project folder. Close the window to exit.
Run `python -m unittest discover -v` to test storage and routes.

On first launch PickPath creates pickpath.db beside database.py with five
sample products and two orders. Existing databases are kept. This file
is ignored by Git. Use one desktop session at a time.

## Using the app

1. In Inventory, add products and select a shelf. Available stock excludes reservations.
2. In Orders & routes, choose New order. Double-click each product to set
   its quantity, then choose Create order to reserve all lines together.
3. Select an order from the list. Follow numbered stops from the green dock
   and return to it. One step is one grid edge.
4. Edit quantity changes a selected line. Zero removes it. Cancelling a
   pending order returns its stock. Completing it locks its lines and
   retains the deduction. Past orders show current product names and shelves.

## Map and routing

The demo uses five rows of eight shelves with left, center and right aisles.
Database (0, 0) is A1. Picks use the cell above a shelf. Products sharing
a shelf share a stop. Steps have equal cost and are not measured in meters.

routing.py uses breadth-first search between stops, then Held–Karp for
the shortest round trip up to 12 distinct stops. Larger trips use a
nearest-neighbor heuristic without an optimality guarantee.
See DATABASE.md for the SQLite schema and operations.
