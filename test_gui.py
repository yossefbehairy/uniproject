from unittest.mock import patch
from main import PickPath
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from database import Database


class OrderButtons(unittest.TestCase):
    def test_switch_and_copy(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Database(Path(folder.name) / "gui.db")
        self.db.init_db()
        self.pid = self.db.add_product("Test", "TEST", 0, 0, 8)
        first = self.db.create_with_items([dict(id=self.pid, quantity=2)])
        self.db.complete_order(first)
        pending = self.db.create_with_items([dict(id=self.pid, quantity=1)])
        app = PickPath(self.db)
        self.addCleanup(app.destroy)
        app.update()
        self.assertEqual(app.order, pending)
        self.assertTrue(app.tools.winfo_ismapped())
        app.selector.current(1)
        app.selector.event_generate("<<ComboboxSelected>>")
        app.update()
        self.assertFalse(app.tools.winfo_ismapped())
        self.assertTrue(app.repeat.winfo_ismapped())
        app.repeat.invoke()
        app.update()
        self.assertEqual(len(self.db.get_orders()), 2)
        app.grab_current().destroy()
        app.selector.current(0)
        app.selector.event_generate("<<ComboboxSelected>>")
        app.update()
        with patch("main.messagebox.askyesno", return_value=True):
            app.actions["Complete order"].invoke()
        app.update()
        self.assertTrue(app.repeat.winfo_ismapped())
        self.assertEqual(self.db.get_products()[0]["quantity"], 5)
