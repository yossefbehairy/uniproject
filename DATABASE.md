# PickPath database

`main.py` calls the methods of one `Database` object. The GUI and routing code
receive ordinary Python values through `main.py`. The module uses only the
Python standard library.

## Start here

```python
from database import Database

db = Database()
db.init_db()
products = db.get_products()
orders = db.get_orders()
```

`Database(db_path=DEFAULT_DB_PATH)` stores the path. The default is
`pickpath.db` beside `database.py`, independent of the working directory. Pass
a different file path to use a different database. Relative paths supplied by
the caller are relative to the working directory. Use a file because each
operation opens and closes its own connection.

- `init_db()` creates missing tables and returns `None`. It does not load samples.
- `seed_demo_data()` initializes the schema, then loads sample data. It returns
  the numbers inserted, such as `{"products": 5, "orders": 2}`. Run it only
  when you want demo data. main.py seeds a new database file on first launch.
- `_connect()` is an internal helper. It returns a `sqlite3.Connection` configured
  with `sqlite3.Row` and `PRAGMA foreign_keys = ON`. The module closes the
  connection after each operation. Tests that call it directly use `closing()`.

### Existing files

Back up an existing file before using a different schema. `CREATE TABLE IF NOT EXISTS`
does not migrate old tables. For example, an earlier file may lack AUTOINCREMENT,
order defaults or the unique order line constraint. Keep that file separate
and use a fresh path for a demo. A data migration would need to reconcile
old status spellings, local dates, duplicate lines and any orders whose stock
was never deducted. Do not assume that an old file contains only sample data.

## Shimaa's schema

Each application table has an `id INTEGER PRIMARY KEY AUTOINCREMENT`.
Automatically generated IDs do not reuse deleted, committed IDs. Gaps are valid.
SQLite maintains an internal `sqlite_sequence` table for these counters.
The three application tables have the following columns in order.

| Table | Columns |
| --- | --- |
| `products` | `id`, `name`, `sku`, `row`, `col`, `quantity` |
| `orders` | `id`, `order_date`, `status` |
| `order_items` | `id`, `order_id`, `product_id`, `quantity` |

All non-key fields and both foreign keys are required.

| Field | SQLite type and constraints |
| --- | --- |
| `products.name` | TEXT, nonempty after trimming spaces |
| `products.sku` | TEXT, nonempty after trimming spaces, unique and case-sensitive |
| `products.row`, `products.col` | INTEGER, each at least zero, always in (row, col) order |
| `products.quantity` | INTEGER, available stock, at least zero |
| `orders.order_date` | TEXT, defaults to CURRENT_TIMESTAMP in UTC, formatted as `YYYY-MM-DD HH:MM:SS` |
| `orders.status` | TEXT, defaults to `Pending`. Only `Pending` and `Completed` are valid |
| `order_items.order_id` | INTEGER, references `orders.id` with ON DELETE CASCADE |
| `order_items.product_id` | INTEGER, references `products.id` with ON DELETE RESTRICT |
| `order_items.quantity` | INTEGER, requested units, greater than zero |

The pair `(order_id, product_id)` is unique. Both coordinates and both quantities
use `typeof(...) = 'integer'` checks to reject fractional or nonnumeric values.
SQLite may convert numeric text to integers before checking. The Python
interface rejects numeric strings, floats and booleans. IDs and requested
quantities start at one. Coordinates and stock start at zero. All these
numbers must fit in a signed 64-bit integer. Names and SKUs are stripped of
surrounding whitespace and must contain text.

## Hajar's operations

| Method | Result on success |
| --- | --- |
| `add_product(name, sku, row, col, quantity)` | New product ID as an integer |
| `update_product(product_id, name, sku, row, col, quantity)` | `True`. Replaces the current available balance |
| `delete_product(product_id)` | `True` for an unreferenced product |
| `get_products()` | List of product dictionaries |
| `create_order()` | New empty Pending order ID as an integer |
| `add_order_item(order_id, product_id, quantity)` | Integer ID of the new or combined item |
| `get_order_items(order_id)` | List of item dictionaries joined to current product details |
| `get_orders()` | List of order dictionaries |
| `delete_order(order_id)` | `True` after releasing stock and deleting a Pending order |

Reads return lists in ascending ID order. No matches give `[]`, including
an empty order or an unknown positive order ID in `get_order_items()`.

Example records from a freshly seeded file follow. Actual IDs and UTC dates
depend on the file and the time of seeding.

```python
# get_products() includes available stock.
{"id": 1, "name": "Wireless Keyboard", "sku": "KB-001",
 "row": 1, "col": 1, "quantity": 14}

# get_orders()
{"id": 2, "order_date": "2026-12-14 12:00:00", "status": "Pending"}

# get_order_items(2) includes requested units. id identifies the line.
{"id": 2, "order_id": 2, "product_id": 1, "name": "Wireless Keyboard",
 "sku": "KB-001", "row": 1, "col": 1, "quantity": 1}
```

## Inventory and transactions

1. Creating an order does not reserve anything. Each call to `add_order_item`
   checks the Pending order and the available balance. It deducts only the
   requested units. A repeated product increases the same line and keeps its ID.
2. `delete_order` adds the quantities on that Pending order back to their
   products before deleting it. SQLite then removes its lines by cascade.
   Other orders keep their reservations. A second deletion fails.
3. Completed orders retain their deductions. Their lines cannot be extended
   and the order cannot be deleted through the class. Any referenced product
   is protected from deletion. complete_order(order_id) completes a nonempty pending order without another deduction.
4. The module binds SQL values as parameters. `BEGIN IMMEDIATE` starts a
   write transaction before checking stock. A successful transaction commits.
   Exceptions roll it back, including any stock changes. A normal public write
   is one transaction. A later failed item does not undo a previously committed
   call to `create_order()` or `add_order_item()`.
5. Use the class for changes. Direct SQL bypasses Python's status checks and
   stock adjustments. The foreign keys alone do not restore stock.

## Demo data

To create a separate demonstration file, choose an unused path.

```python
from database import Database

demo = Database("classroom-demo.db")
print(demo.seed_demo_data())
```

The seed adds missing products by SKU without resetting existing details.
If any order already exists, it adds no orders or lines. If the orders table
is empty, existing matching SKUs supply their **current** stock, so deliberately
seeding an order-free catalog may reduce those balances. Use a separate demo file.

| Product | SKU | (row, col) | Starting stock | Units in orders | Available |
| --- | --- | --- | ---: | ---: | ---: |
| Wireless Keyboard | KB-001 | (1, 1) | 15 | 1 | 14 |
| USB Mouse | MS-002 | (1, 2) | 25 | 1 | 24 |
| USB-C Cable | CB-003 | (2, 1) | 40 | 2 | 38 |
| A5 Notebook | NB-004 | (2, 4) | 30 | 2 | 28 |
| Water Bottle | WB-005 | (3, 3) | 12 | 0 | 12 |

The first order is dated two days earlier in UTC and uses two cables.
The second order is dated at seeding time and requests one keyboard, one
mouse and two notebooks. Both start Pending and use the same reservation
helper as regular orders. The first becomes Completed after its items are
reserved, without a second deduction.

All sample rows and stock changes share one transaction after schema
initialization. A shortage or unknown SKU rolls back the entire data load.
On an unchanged second run the result is `{"products": 0, "orders": 0}`.
Cancelling the Pending demo restores the keyboard, mouse and notebooks.
The Completed order remains, so seeding again cannot recreate that cancellation.

## Errors visible to main.py

| Exception | Typical cause |
| --- | --- |
| `ValueError` | Invalid input, a record missing on a write, insufficient stock, a non-Pending order, or deleting a referenced product |
| `sqlite3.IntegrityError` | Duplicate SKU or another unhandled database constraint violation |
| `RuntimeError` | A demo order refers to a SKU absent from the catalog |
| `sqlite3.OperationalError` | An inaccessible file, incompatible schema, or a lock timeout |

Other SQLite errors propagate to the caller. Handle them in `main.py`
without coupling this module to the GUI.

## Testing and team decisions

Run the suite in the directory containing both Python files.

```powershell
python -B -m unittest discover -v
```

Tests use isolated temporary databases. They check the schema, validation,
CRUD operations, joins, ID reuse, UTC dates, demo balances, cancellation,
persistence and rollback after forced failures.

Confirm the two allowed statuses, the Pending-only cancellation policy,
combining repeated lines, and the rule for seeding an order-free catalog
with the team. The sample coordinates are placeholders. Validate them against
the actual warehouse layout before routing. The Tkinter app enforces the sample grid documented in README.md.


## Desktop application operations

- create_with_items(lines) creates an order and reserves all lines in a single
  transaction. Each dictionary provides a product id and quantity.
- set_item(order_id, product_id, quantity) sets the absolute requested amount
  for a pending order. Zero removes a line. Stock changes by the difference.
- complete_order(order_id) marks a nonempty pending order Completed.
