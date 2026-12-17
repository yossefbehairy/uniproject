# PickPath

PickPath plans a warehouse picking trip and tracks products and orders in SQLite.

## Run locally

Use Python 3.10 or later. The application uses the standard library only.
From the project folder run `python main.py`, then open http://127.0.0.1:8765/
in your browser. Stop the server with Ctrl+C in that terminal.
Run `python -m unittest discover -v` for isolated tests.

The first launch creates pickpath.db beside database.py with five products
and two orders. Subsequent launches keep your changes. The database is
ignored by Git. Use a single local session as the interface does not sync
changes between tabs. This is a local classroom application.

## Try a pick

1. Open the pending demo order in Route planner. Follow the numbered stops
   from the green dock and return to it. Each step is one grid edge.
2. In Inventory, add or edit a product and choose its shelf.
3. In Orders, choose New order and enter quantities. Saving reserves stock
   for all lines together. Edit a pending line to change its quantity or
   set it to zero to remove it.
4. Complete the order after picking. Cancelling a pending order instead
   removes it and releases stock. Completed orders use current product
   details and locations when viewed again.

## Map and routing

The sample layout has 5 rows of 8 shelves, with cross aisles on the left,
middle and right. Database (0, 0) is A1. Each pick uses the aisle cell
directly above its shelf. Several products can share one stop.
The map uses example dimensions and equal step costs, independent of meters.

routing.py uses breadth-first search between stops and the dock, then
Held–Karp dynamic programming for the shortest round trip through up to
12 distinct stops. Larger trips use a nearest-neighbor heuristic without
an optimality guarantee. main.py serves index.html and handles JSON
requests on loopback. See DATABASE.md for storage details.
