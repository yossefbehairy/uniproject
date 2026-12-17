"""SQLite storage for PickPath. main.py calls init_db() before using the database.

Inventory rules
    Products hold available stock. Updating a product sets the available amount.
    Pending orders reserve stock immediately and combine repeated products.
    Only pending orders can change. Deleting one releases its reservations.
    Any order reference, including a completed order, protects a product.

Invalid inputs, missing records on writes and business rule violations raise
ValueError. Duplicate SKUs raise sqlite3.IntegrityError. Reads return lists
of dictionaries, including an empty list when there are no matching rows.
"""

import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path


# Part 1 — Shimaa: database structure and demo data
DEFAULT_DB_PATH = Path(__file__).resolve().with_name("pickpath.db")

# Example (row, col) values still need to be checked against the warehouse grid.
DEMO_PRODUCTS = [
    {"name": "Wireless Keyboard", "sku": "KB-001", "row": 1, "col": 1, "quantity": 15},
    {"name": "USB Mouse", "sku": "MS-002", "row": 1, "col": 2, "quantity": 25},
    {"name": "USB-C Cable", "sku": "CB-003", "row": 2, "col": 1, "quantity": 40},
    {"name": "A5 Notebook", "sku": "NB-004", "row": 2, "col": 4, "quantity": 30},
    {"name": "Water Bottle", "sku": "WB-005", "row": 3, "col": 3, "quantity": 12},
]

# Dates are relative to today in UTC. Each item is a (sku, quantity) pair.
DEMO_ORDERS = [
    {"days_ago": 2, "status": "Completed", "items": [("CB-003", 2)]},
    {
        "days_ago": 0,
        "status": "Pending",
        "items": [("KB-001", 1), ("MS-002", 1), ("NB-004", 2)],
    },
]


class Database:
    """Use a file-backed database, one connection per operation."""

    def __init__(self, db_path=DEFAULT_DB_PATH):
        self.db_path = db_path

    def _connect(self):
        """Open a connection with named columns and enforced foreign keys."""
        conn = sqlite3.connect(self.db_path)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        except sqlite3.Error:
            conn.close()
            raise

    @contextmanager
    def _transaction(self):
        # Reserve the write lock before reading stock or order status.
        # The connection context commits or rolls back. closing() then closes it.
        with closing(self._connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            yield conn

    def init_db(self):
        """Create missing tables without replacing existing data."""
        with self._transaction() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS products (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL CHECK (length(trim(name)) > 0),
                    sku TEXT NOT NULL UNIQUE CHECK (length(trim(sku)) > 0),
                    "row" INTEGER NOT NULL CHECK (typeof("row") = 'integer' AND "row" >= 0),
                    "col" INTEGER NOT NULL CHECK (typeof("col") = 'integer' AND "col" >= 0),
                    quantity INTEGER NOT NULL
                        CHECK (typeof(quantity) = 'integer' AND quantity >= 0)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_date TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    status TEXT NOT NULL DEFAULT 'Pending'
                        CHECK (status IN ('Pending', 'Completed'))
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS order_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
                    product_id INTEGER NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
                    quantity INTEGER NOT NULL
                        CHECK (typeof(quantity) = 'integer' AND quantity > 0),
                    UNIQUE (order_id, product_id)
                )
            """)

    def seed_demo_data(self):
        """Add missing products and, only if there are no orders, both demo orders.

        Return the numbers of products and orders inserted. An existing demo SKU
        keeps its current details and supplies stock only for new reservations.
        """
        self.init_db()
        counts = {"products": 0, "orders": 0}
        with self._transaction() as conn:
            for product in DEMO_PRODUCTS:
                # Skip matches without advancing the AUTOINCREMENT counter.
                exists = conn.execute(
                    "SELECT 1 FROM products WHERE sku = ?", (product["sku"],)
                ).fetchone()
                if exists is not None:
                    continue
                conn.execute("""
                    INSERT INTO products (name, sku, "row", "col", quantity)
                    VALUES (:name, :sku, :row, :col, :quantity)
                """, product)
                counts["products"] += 1

            if conn.execute("SELECT 1 FROM orders LIMIT 1").fetchone():
                return counts

            now = datetime.now(timezone.utc)
            for demo in DEMO_ORDERS:
                # Start Pending so every item follows the normal reservation rules.
                date = now - timedelta(days=demo["days_ago"])
                cursor = conn.execute(
                    "INSERT INTO orders (order_date) VALUES (?)",
                    (date.strftime("%Y-%m-%d %H:%M:%S"),)
                )
                order_id = cursor.lastrowid
                for sku, quantity in demo["items"]:
                    product = conn.execute(
                        "SELECT id FROM products WHERE sku = ?", (sku,)
                    ).fetchone()
                    if product is None:
                        raise RuntimeError(f"Demo order references unknown SKU: {sku}")
                    self._reserve_item(conn, order_id, product["id"], quantity)

                # Completion keeps the deduction already made for each item.
                conn.execute(
                    "UPDATE orders SET status = ? WHERE id = ?",
                    (demo["status"], order_id)
                )
                counts["orders"] += 1
        return counts

    # Part 2 — Hajar: validation and database operations

    @staticmethod
    def _validate_integer(value, field, minimum=1):
        # bool is a subclass of int. True and False are invalid inputs here.
        if type(value) is not int or value < minimum or value > 2**63 - 1:
            raise ValueError(f"{field} must be an integer from {minimum} to 2^63 - 1.")

    def _product_values(self, name, sku, row, col, quantity):
        for field, value in (("name", name), ("sku", sku)):
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field} must be a non-empty string.")
        self._validate_integer(row, "row", 0)
        self._validate_integer(col, "col", 0)
        self._validate_integer(quantity, "quantity", 0)
        return name.strip(), sku.strip(), row, col, quantity

    def add_product(self, name, sku, row, col, quantity):
        """Return the new product ID."""
        values = self._product_values(name, sku, row, col, quantity)
        with self._transaction() as conn:
            cursor = conn.execute("""
                INSERT INTO products (name, sku, "row", "col", quantity)
                VALUES (?, ?, ?, ?, ?)
            """, values)
            return cursor.lastrowid

    def update_product(self, product_id, name, sku, row, col, quantity):
        """Set product details and available stock. Return True on success."""
        self._validate_integer(product_id, "product_id")
        values = self._product_values(name, sku, row, col, quantity)
        with self._transaction() as conn:
            cursor = conn.execute("""
                UPDATE products SET name = ?, sku = ?, "row" = ?, "col" = ?, quantity = ?
                WHERE id = ?
            """, values + (product_id,))
            if cursor.rowcount == 0:
                raise ValueError("Product not found.")
            return True

    def delete_product(self, product_id):
        """Delete an unreferenced product and return True."""
        self._validate_integer(product_id, "product_id")
        with self._transaction() as conn:
            try:
                cursor = conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
            except sqlite3.IntegrityError as error:
                raise ValueError("Cannot delete a product used in an order.") from error
            if cursor.rowcount == 0:
                raise ValueError("Product not found.")
            return True

    def get_products(self):
        """Return products in ID order with (row, col) and available quantity."""
        with closing(self._connect()) as conn:
            rows = conn.execute("""
                SELECT id, name, sku, "row", "col", quantity FROM products ORDER BY id
            """)
            return [dict(row) for row in rows]

    def create_order(self):
        """Return the ID of a new Pending order with a UTC timestamp."""
        with self._transaction() as conn:
            cursor = conn.execute("INSERT INTO orders DEFAULT VALUES")
            return cursor.lastrowid

    @staticmethod
    def _require_pending(conn, order_id):
        order = conn.execute(
            "SELECT status FROM orders WHERE id = ?", (order_id,)
        ).fetchone()
        if order is None:
            raise ValueError("Order not found.")
        if order["status"] != "Pending":
            raise ValueError("Only pending orders can be changed or deleted.")

    def add_order_item(self, order_id, product_id, quantity):
        """Reserve stock and return the new or existing order item ID."""
        with self._transaction() as conn:
            return self._reserve_item(conn, order_id, product_id, quantity)

    def _reserve_item(self, conn, order_id, product_id, quantity):
        """Use the caller's transaction for both normal and demo orders."""
        self._validate_integer(order_id, "order_id")
        self._validate_integer(product_id, "product_id")
        self._validate_integer(quantity, "quantity")
        self._require_pending(conn, order_id)
        product = conn.execute(
            "SELECT quantity FROM products WHERE id = ?", (product_id,)
        ).fetchone()
        if product is None:
            raise ValueError("Product not found.")
        if product["quantity"] < quantity:
            raise ValueError("Insufficient stock.")

        conn.execute("""
            UPDATE products SET quantity = quantity - ? WHERE id = ?
        """, (quantity, product_id))

        item = conn.execute("""
            SELECT id FROM order_items WHERE order_id = ? AND product_id = ?
        """, (order_id, product_id)).fetchone()
        if item is not None:
            conn.execute("""
                UPDATE order_items SET quantity = quantity + ? WHERE id = ?
            """, (quantity, item["id"]))
            return item["id"]

        cursor = conn.execute("""
            INSERT INTO order_items (order_id, product_id, quantity)
            VALUES (?, ?, ?)
        """, (order_id, product_id, quantity))
        return cursor.lastrowid

    def get_order_items(self, order_id):
        """Return joined details. id is the item ID and quantity is requested stock."""
        self._validate_integer(order_id, "order_id")
        with closing(self._connect()) as conn:
            rows = conn.execute("""
                SELECT i.id, i.order_id, i.product_id, p.name, p.sku,
                       p."row", p."col", i.quantity
                FROM order_items AS i
                JOIN products AS p ON p.id = i.product_id
                WHERE i.order_id = ?
                ORDER BY i.id
            """, (order_id,))
            return [dict(row) for row in rows]

    def get_orders(self):
        """Return order IDs, UTC timestamps and statuses in ID order."""
        with closing(self._connect()) as conn:
            rows = conn.execute("SELECT id, order_date, status FROM orders ORDER BY id")
            return [dict(row) for row in rows]

    def delete_order(self, order_id):
        """Restore reserved stock and delete the pending order. Return True."""
        self._validate_integer(order_id, "order_id")
        with self._transaction() as conn:
            self._require_pending(conn, order_id)
            items = conn.execute("""
                SELECT product_id, quantity FROM order_items WHERE order_id = ?
            """, (order_id,))
            for item in items:
                conn.execute("""
                    UPDATE products SET quantity = quantity + ? WHERE id = ?
                """, (item["quantity"], item["product_id"]))
            # ON DELETE CASCADE removes this order's items.
            conn.execute("DELETE FROM orders WHERE id = ?", (order_id,))
            return True

    def create_with_items(self, lines):
        if not isinstance(lines, list) or not lines:
            raise ValueError("Choose at least one product.")
        with self._transaction() as conn:
            order = conn.execute("INSERT INTO orders DEFAULT VALUES").lastrowid
            for line in lines:
                self._reserve_item(conn, order, line["id"], line["quantity"])
            return order

    def set_item(self, order_id, product_id, quantity):
        self._validate_integer(order_id, "order_id")
        self._validate_integer(product_id, "product_id")
        self._validate_integer(quantity, "quantity", 0)
        with self._transaction() as conn:
            self._require_pending(conn, order_id)
            item = conn.execute(
                "SELECT id, quantity FROM order_items WHERE order_id=? AND product_id=?",
                (order_id, product_id)
            ).fetchone()
            old = item["quantity"] if item else 0
            if quantity > old:
                self._reserve_item(conn, order_id, product_id, quantity - old)
            elif quantity < old:
                conn.execute("UPDATE products SET quantity=quantity+? WHERE id=?",
                             (old - quantity, product_id))
                if quantity:
                    conn.execute("UPDATE order_items SET quantity=? WHERE id=?", (quantity, item["id"]))
                else:
                    conn.execute("DELETE FROM order_items WHERE id=?", (item["id"],))

    def complete_order(self, order_id):
        self._validate_integer(order_id, "order_id")
        with self._transaction() as conn:
            self._require_pending(conn, order_id)
            if not conn.execute("SELECT 1 FROM order_items WHERE order_id=?", (order_id,)).fetchone():
                raise ValueError("An empty order cannot be completed.")
            conn.execute("UPDATE orders SET status='Completed' WHERE id=?", (order_id,))
