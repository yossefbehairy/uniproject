import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from database import Database
from routing import plan, walkable, DOCK


class Workflow(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Database(Path(folder.name) / 'test.db')
        self.db.init_db()
        self.pid = self.db.add_product('Test', 'T', 1, 1, 8)

    def test_failed_order(self):
        with self.assertRaises(ValueError):
            self.db.create_with_items([dict(id=self.pid, quantity=q) for q in (5, 4)])
        self.assertEqual(self.db.get_orders(), [])
        self.assertEqual(self.db.get_products()[0]['quantity'], 8)

    def test_edit_complete(self):
        order = self.db.create_with_items([dict(id=self.pid, quantity=2)])
        for qty in (6, 0, 5, 3):
            self.db.set_item(order, self.pid, qty)
            self.assertEqual(self.db.get_products()[0]['quantity'], 8-qty)
            if not qty:
                with self.assertRaises(ValueError):
                    self.db.complete_order(order)
        self.db.complete_order(order)
        self.assertEqual(self.db.get_products()[0]['quantity'], 5)
        with self.assertRaises(ValueError):
            self.db.set_item(order, self.pid, 0)

    def test_route(self):
        for n in (3, 15):
            items = [dict(row=i//8, col=i%8) for i in range(n)]
            result = plan(items + items[:1])
            self.assertEqual(len(result['stops']), n)
            self.assertEqual(result['exact'], n == 3)
            path = result['path']
            self.assertEqual(path[0], DOCK)
            self.assertEqual(path[-1], DOCK)
            for (x,y),(a,b) in zip(path,path[1:]):
                self.assertTrue(walkable(a,b))
                self.assertEqual(abs(a-x)+abs(b-y), 1)
            if n == 3:
                self.assertEqual(len(path)-1, 26)
