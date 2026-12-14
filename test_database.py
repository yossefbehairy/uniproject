"""Run with python -m unittest -v from the directory containing database.py."""

import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import database
from database import Database


class TestDatabase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.db"
        self.db = Database(self.path)
        self.db.init_db()

    # Schema and connection settings

    def test_database_paths(self):
        # Only inspect the default path. All connections use temporary files.
        expected = Path(database.__file__).resolve().with_name("pickpath.db")
        self.assertEqual(Database().db_path, expected)
        self.assertTrue(self.path.is_file())
        self.assertEqual(self.db.db_path, self.path)

    def test_exact_schema_and_repeatable_initialization(self):
        expected = {
            "products": ["id", "name", "sku", "row", "col", "quantity"],
            "orders": ["id", "order_date", "status"],
            "order_items": ["id", "order_id", "product_id", "quantity"],
        }
        self.assertEqual(self.db.get_products(), [])
        self.assertEqual(self.db.get_orders(), [])
        product = self.db.add_product("Pen", "P1", 2, 5, 10)
        order = self.db.create_order()
        self.db.add_order_item(order, product, 3)
        self.db.init_db()
        with closing(self.db._connect()) as conn:
            # AUTOINCREMENT adds the internal sqlite_sequence table.
            tables = conn.execute("""
                SELECT name FROM sqlite_master
                WHERE type = 'table' AND name != 'sqlite_sequence'
            """)
            self.assertEqual({row["name"] for row in tables}, set(expected))
            for table, columns in expected.items():
                info = conn.execute("SELECT name, pk FROM pragma_table_info(?)", (table,))
                fields = info.fetchall()
                self.assertEqual([field["name"] for field in fields], columns)
                self.assertEqual([f["name"] for f in fields if f["pk"]], ["id"])
        self.assertEqual(self.db.get_products()[0]["quantity"], 7)
        self.assertEqual(self.db.get_order_items(order)[0]["quantity"], 3)

    def test_autoincrement_does_not_reuse_deleted_ids(self):
        product = self.db.add_product("Pen", "P1", 0, 1, 2)
        order = self.db.create_order()
        item = self.db.add_order_item(order, product, 1)
        self.db.delete_order(order)
        self.db.delete_product(product)

        new_product = self.db.add_product("Pen", "P1", 0, 1, 2)
        new_order = self.db.create_order()
        new_item = self.db.add_order_item(new_order, new_product, 1)
        self.assertGreater(new_product, product)
        self.assertGreater(new_order, order)
        self.assertGreater(new_item, item)

    def test_connection_settings_and_both_foreign_keys(self):
        product = self.db.add_product("Pen", "P1", 0, 1, 10)
        order = self.db.create_order()
        for ids in [(order + 1, product), (order, product + 1)]:
            with self.subTest(ids=ids), closing(self.db._connect()) as conn:
                self.assertIs(conn.row_factory, sqlite3.Row)
                self.assertEqual(conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)
                with self.assertRaisesRegex(sqlite3.IntegrityError, "FOREIGN KEY"):
                    conn.execute("""
                        INSERT INTO order_items (order_id, product_id, quantity)
                        VALUES (?, ?, 1)
                    """, ids)

    def test_product_constraints_in_sqlite(self):
        # Bypass Python validation to check what the schema enforces itself.
        with closing(self.db._connect()) as conn:
            for index, field in enumerate(("name", "sku", "row", "col", "quantity")):
                bad_values = (None, "", "  ") if index < 2 else (None, -1, 1.5, "abc")
                for bad in bad_values:
                    values = ["Probe", "P1", 1, 2, 3]
                    values[index] = bad
                    with self.subTest(field=field, value=bad):
                        with self.assertRaises(sqlite3.IntegrityError):
                            conn.execute("""
                                INSERT INTO products (name, sku, "row", "col", quantity)
                                VALUES (?, ?, ?, ?, ?)
                            """, values)

    def test_order_date_and_status_constraints(self):
        date = "2026-12-14 12:00:00"
        invalid = [(None, "Pending"), (date, None), (date, "pending"),
                   (date, "completed"), (date, "Cancelled")]
        with closing(self.db._connect()) as conn:
            for values in invalid:
                with self.subTest(values=values), self.assertRaises(sqlite3.IntegrityError):
                    conn.execute("INSERT INTO orders (order_date, status) VALUES (?, ?)", values)

    def test_order_item_constraints_in_sqlite(self):
        product = self.db.add_product("Pen", "P1", 0, 1, 10)
        order = self.db.create_order()
        with closing(self.db._connect()) as conn:
            insert = "INSERT INTO order_items (order_id, product_id, quantity) VALUES (?, ?, ?)"
            invalid = [(order, product, q) for q in (-1, 0, 1.5, "many", None)]
            invalid.extend([(None, product, 1), (order, None, 1)])
            for values in invalid:
                with self.subTest(values=values), self.assertRaises(sqlite3.IntegrityError):
                    conn.execute(insert, values)
            conn.execute(insert, (order, product, 1))
            with self.assertRaisesRegex(sqlite3.IntegrityError, "UNIQUE"):
                conn.execute(insert, (order, product, 2))

    # Demo products, orders and rollback

    def test_seed_fresh_file_and_repeat_without_new_reservations(self):
        db = Database(self.path.with_name("fresh.db"))
        before = datetime.now(timezone.utc).replace(microsecond=0)
        self.assertEqual(db.seed_demo_data(), {"products": 5, "orders": 2})
        orders = db.get_orders()
        self.assertEqual([o["status"] for o in orders], ["Completed", "Pending"])
        completed, pending = orders
        created = datetime.fromisoformat(pending["order_date"]).replace(tzinfo=timezone.utc)
        self.assertLessEqual(before, created)
        self.assertLessEqual(created, datetime.now(timezone.utc))
        self.assertEqual(completed["order_date"],
                         (created - timedelta(days=2)).strftime("%Y-%m-%d %H:%M:%S"))
        products = db.get_products()
        self.assertEqual({p["sku"]: p["quantity"] for p in products}, {
            "KB-001": 14, "MS-002": 24, "CB-003": 38, "NB-004": 28, "WB-005": 12,
        })
        lines = [db.get_order_items(o["id"]) for o in orders]
        self.assertEqual([(i["sku"], i["quantity"]) for i in lines[0]], [("CB-003", 2)])
        self.assertEqual([(i["sku"], i["quantity"]) for i in lines[1]],
                         [("KB-001", 1), ("MS-002", 1), ("NB-004", 2)])
        self.assertEqual(db.seed_demo_data(), {"products": 0, "orders": 0})
        self.assertEqual(db.get_products(), products)
        self.assertEqual(db.get_orders(), orders)
        self.assertEqual([db.get_order_items(o["id"]) for o in orders], lines)

    def test_demo_cancellation_only_restores_pending_quantities(self):
        self.db.seed_demo_data()
        completed, pending = self.db.get_orders()
        with self.assertRaisesRegex(ValueError, "pending"):
            self.db.delete_order(completed["id"])
        self.db.delete_order(pending["id"])
        self.assertEqual(self.db.seed_demo_data(), {"products": 0, "orders": 0})
        self.assertEqual({p["sku"]: p["quantity"] for p in self.db.get_products()}, {
            "KB-001": 15, "MS-002": 25, "CB-003": 38, "NB-004": 30, "WB-005": 12,
        })

    def test_seed_keeps_existing_products_and_skips_orders_when_any_exist(self):
        product = self.db.add_product("Existing", "CUSTOM", 0, 1, 5)
        self.db.add_product("Own keyboard", "KB-001", 2, 4, 0)
        order = self.db.create_order()
        self.db.add_order_item(order, product, 1)
        before = self.db.get_products()
        self.assertEqual(self.db.seed_demo_data(), {"products": 4, "orders": 0})
        self.assertEqual(self.db.get_products()[:2], before)
        self.assertEqual(len(self.db.get_orders()), 1)
        self.assertEqual(self.db.get_order_items(order)[0]["quantity"], 1)

    def test_shortage_in_last_demo_line_rolls_back_the_whole_seed(self):
        self.db.add_product("Local cable", "CB-003", 0, 1, 3)
        self.db.add_product("Local notebook", "NB-004", 1, 2, 1)
        before = self.db.get_products()
        with self.assertRaisesRegex(ValueError, "Insufficient stock"):
            self.db.seed_demo_data()
        self.assertEqual(self.db.get_products(), before)
        self.assertEqual(self.db.get_orders(), [])
        with closing(self.db._connect()) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM order_items").fetchone()[0], 0)

    def test_unknown_demo_sku_rolls_back_seed(self):
        broken = {"days_ago": 0, "status": "Pending", "items": [("MISSING", 1)]}
        with patch("database.DEMO_ORDERS", [broken]):
            with self.assertRaisesRegex(RuntimeError, "MISSING"):
                self.db.seed_demo_data()
        self.assertEqual(self.db.get_products(), [])
        self.assertEqual(self.db.get_orders(), [])

    # Product and order operations

    def test_add_and_get_exact_product_dictionary(self):
        product = self.db.add_product("  Sam's Pen ", " P-1 ", 0, 8, 0)
        self.assertIs(type(product), int)
        self.assertEqual(self.db.get_products(), [{
            "id": product, "name": "Sam's Pen", "sku": "P-1",
            "row": 0, "col": 8, "quantity": 0,
        }])

    def test_update_and_delete_product(self):
        product = self.db.add_product("Pen", "P1", 1, 2, 10)
        self.assertIs(self.db.update_product(product, "Book", "B1", 5, 0, 2), True)
        self.assertEqual(self.db.get_products(), [{
            "id": product, "name": "Book", "sku": "B1",
            "row": 5, "col": 0, "quantity": 2,
        }])
        self.assertIs(self.db.delete_product(product), True)
        self.assertEqual(self.db.get_products(), [])

    def test_duplicate_sku_on_insert_and_update(self):
        self.db.add_product("Pen", "P1", 2, 1, 10)
        other = self.db.add_product("Book", "B1", 2, 4, 6)
        before = self.db.get_products()
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.add_product("Another", " P1 ", 0, 0, 1)
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.update_product(other, "Another", "P1", 0, 0, 1)
        self.assertEqual(self.db.get_products(), before)

    def test_invalid_product_inputs_on_insert_and_update(self):
        product = self.db.add_product("Pen", "P1", 2, 1, 10)
        before = self.db.get_products()
        invalid = [
            (" ", "X", 1, 2, 1), (None, "X", 1, 2, 1),
            ("Pen", "\t", 1, 2, 1), ("Pen", 1, 1, 2, 1),
            ("Pen", "X", -1, 2, 1), ("Pen", "X", 1, -2, 1),
            ("Pen", "X", 1.2, 2, 1), ("Pen", "X", 1, False, 1),
            ("Pen", "X", 1, 2, -1), ("Pen", "X", 1, 2, "1"),
            ("Pen", "X", 1, 2, True), ("Pen", "X", 1, 2, 2**63),
        ]
        for values in invalid:
            with self.subTest(values=values):
                with self.assertRaises(ValueError):
                    self.db.add_product(*values)
                with self.assertRaises(ValueError):
                    self.db.update_product(product, *values)
        self.assertEqual(self.db.get_products(), before)

    def test_invalid_ids(self):
        for bad in (0, -1, True, 1.0, "1", None, 2**63):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ValueError, "product_id"):
                    self.db.delete_product(bad)
                with self.assertRaisesRegex(ValueError, "order_id"):
                    self.db.get_order_items(bad)
                with self.assertRaisesRegex(ValueError, "product_id"):
                    self.db.add_order_item(1, bad, 1)
                with self.assertRaisesRegex(ValueError, "order_id"):
                    self.db.delete_order(bad)

    def test_missing_records(self):
        product = self.db.add_product("Pen", "P1", 0, 1, 10)
        order = self.db.create_order()
        with self.assertRaisesRegex(ValueError, "Product not found"):
            self.db.update_product(product + 1, "Pen", "P2", 0, 2, 1)
        with self.assertRaisesRegex(ValueError, "Product not found"):
            self.db.delete_product(product + 1)
        with self.assertRaisesRegex(ValueError, "Product not found"):
            self.db.add_order_item(order, product + 1, 1)
        with self.assertRaisesRegex(ValueError, "Order not found"):
            self.db.add_order_item(order + 1, product, 1)
        with self.assertRaisesRegex(ValueError, "Order not found"):
            self.db.delete_order(order + 1)
        self.assertEqual(self.db.get_products()[0]["quantity"], 10)
        self.assertEqual(self.db.get_order_items(order + 1), [])

    def test_create_and_get_orders(self):
        before = datetime.now(timezone.utc).replace(microsecond=0)
        first = self.db.create_order()
        second = self.db.create_order()
        self.assertIs(type(first), int)
        self.assertNotEqual(first, second)
        orders = self.db.get_orders()
        self.assertEqual([order["id"] for order in orders], [first, second])
        for order in orders:
            self.assertIsInstance(order, dict)
            self.assertEqual(set(order), {"id", "order_date", "status"})
            self.assertEqual(order["status"], "Pending")
            created = datetime.strptime(order["order_date"], "%Y-%m-%d %H:%M:%S")
            created = created.replace(tzinfo=timezone.utc)
            self.assertLessEqual(before, created)
            self.assertLessEqual(created, datetime.now(timezone.utc))
        self.assertEqual(self.db.get_order_items(first), [])

    def test_order_item_join_and_combined_quantity(self):
        self.db.add_product("Other", "X", 0, 1, 1)
        product = self.db.add_product("Pen", "P1", 2, 5, 10)
        order = self.db.create_order()
        item = self.db.add_order_item(order, product, 2)
        self.assertIs(type(item), int)
        self.assertEqual(self.db.add_order_item(order, product, 1), item)
        self.assertEqual(self.db.get_order_items(order), [{
            "id": item, "order_id": order, "product_id": product,
            "name": "Pen", "sku": "P1", "row": 2, "col": 5, "quantity": 3,
        }])
        self.assertEqual(self.db.get_products()[1]["quantity"], 7)

    def test_invalid_order_quantities(self):
        product = self.db.add_product("Pen", "P1", 2, 5, 10)
        order = self.db.create_order()
        for bad in (0, -1, True, 1.5, "2", None, 2**63):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "quantity"):
                self.db.add_order_item(order, product, bad)
        self.assertEqual(self.db.get_products()[0]["quantity"], 10)
        self.assertEqual(self.db.get_order_items(order), [])

    def test_insufficient_stock_and_exact_last_unit(self):
        product = self.db.add_product("Pen", "P1", 2, 5, 3)
        order = self.db.create_order()
        with self.assertRaisesRegex(ValueError, "Insufficient stock"):
            self.db.add_order_item(order, product, 4)
        self.assertEqual(self.db.get_order_items(order), [])
        self.db.add_order_item(order, product, 3)
        with self.assertRaisesRegex(ValueError, "Insufficient stock"):
            self.db.add_order_item(order, product, 1)
        self.assertEqual(self.db.get_products()[0]["quantity"], 0)
        self.assertEqual(self.db.get_order_items(order)[0]["quantity"], 3)

    def test_delete_pending_order_restores_only_its_stock(self):
        pen = self.db.add_product("Pen", "P1", 2, 5, 10)
        book = self.db.add_product("Book", "B1", 1, 2, 8)
        first = self.db.create_order()
        second = self.db.create_order()
        self.db.add_order_item(first, pen, 2)
        self.db.add_order_item(first, pen, 1)
        self.db.add_order_item(first, book, 5)
        self.db.add_order_item(second, pen, 4)
        self.assertIs(self.db.delete_order(first), True)
        self.assertEqual(self.db.get_order_items(first), [])
        self.assertEqual(self.db.get_order_items(second)[0]["quantity"], 4)
        self.assertEqual([o["id"] for o in self.db.get_orders()], [second])
        with self.assertRaises(ValueError):
            self.db.delete_order(first)
        self.assertEqual([p["quantity"] for p in self.db.get_products()], [6, 8])
        with closing(self.db._connect()) as conn:
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_referenced_product_cannot_be_deleted(self):
        product = self.db.add_product("Pen", "P1", 2, 5, 10)
        order = self.db.create_order()
        self.db.add_order_item(order, product, 2)
        with self.assertRaisesRegex(ValueError, "used in an order"):
            self.db.delete_product(product)
        self.assertEqual(self.db.get_order_items(order)[0]["product_id"], product)
        self.db.delete_order(order)
        self.assertIs(self.db.delete_product(product), True)

    def test_completed_order_cannot_be_changed_or_deleted(self):
        product = self.db.add_product("Pen", "P1", 2, 5, 10)
        order = self.db.create_order()
        self.db.add_order_item(order, product, 2)
        # The requested API has no completion method. Set up this state directly.
        with closing(self.db._connect()) as conn, conn:
            conn.execute("UPDATE orders SET status = 'Completed' WHERE id = ?", (order,))
        with self.assertRaisesRegex(ValueError, "pending"):
            self.db.delete_order(order)
        with self.assertRaisesRegex(ValueError, "pending"):
            self.db.add_order_item(order, product, 1)
        with self.assertRaisesRegex(ValueError, "used in an order"):
            self.db.delete_product(product)
        self.assertEqual(self.db.get_orders()[0]["status"], "Completed")
        self.assertEqual(self.db.get_order_items(order)[0]["quantity"], 2)
        self.assertEqual(self.db.get_products()[0]["quantity"], 8)

    def test_failed_item_insert_rolls_back_stock_decrease(self):
        product = self.db.add_product("Pen", "P1", 2, 5, 10)
        order = self.db.create_order()
        # Force a real SQLite failure after the stock update has succeeded.
        with closing(self.db._connect()) as conn, conn:
            conn.execute("""
                CREATE TRIGGER fail_insert BEFORE INSERT ON order_items
                WHEN (SELECT quantity FROM products WHERE id = NEW.product_id) = 7
                BEGIN
                    SELECT RAISE(ABORT, 'item insert failed');
                END
            """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "item insert failed"):
            self.db.add_order_item(order, product, 3)
        self.assertEqual(self.db.get_products()[0]["quantity"], 10)
        self.assertEqual(self.db.get_order_items(order), [])

    def test_failed_order_delete_rolls_back_stock_restoration(self):
        product = self.db.add_product("Pen", "P1", 2, 5, 10)
        order = self.db.create_order()
        self.db.add_order_item(order, product, 3)
        with closing(self.db._connect()) as conn, conn:
            conn.execute("""
                CREATE TRIGGER fail_delete BEFORE DELETE ON orders
                WHEN (SELECT quantity FROM products) = 10
                BEGIN
                    SELECT RAISE(ABORT, 'order delete failed');
                END
            """)
        with self.assertRaisesRegex(sqlite3.IntegrityError, "order delete failed"):
            self.db.delete_order(order)
        self.assertEqual(self.db.get_products()[0]["quantity"], 7)
        self.assertEqual(self.db.get_orders()[0]["id"], order)
        self.assertEqual(self.db.get_order_items(order)[0]["quantity"], 3)

    def test_data_persists_after_reopening(self):
        product = self.db.add_product("Pen", "P1", 2, 5, 10)
        order = self.db.create_order()
        self.db.add_order_item(order, product, 3)
        reopened = Database(self.path)
        self.assertEqual(reopened.get_products(), self.db.get_products())
        self.assertEqual(reopened.get_orders(), self.db.get_orders())
        self.assertEqual(reopened.get_order_items(order), self.db.get_order_items(order))
        self.assertEqual(reopened.get_products()[0]["quantity"], 7)
        self.assertEqual(reopened.get_order_items(order)[0]["quantity"], 3)


if __name__ == "__main__":
    unittest.main()
