# PickPath

A desktop warehouse planner using Python, Tkinter and SQLite.

Run `python main.py` with Python 3.10+ and Tkinter. No pip packages are needed.

Manage products in **Inventory**. In **Orders & routes**, create an order,
set quantities and follow the numbered stops back to the dock.
Cancelling restores stock. Completing locks the order.

The first run creates `pickpath.db` beside the script with sample data.
Keep this local file to preserve your inventory and orders.
