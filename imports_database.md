# PickPath - برنامج بسيط لإدارة المخزن وتجميع الطلبات
import tkinter as tk
from tkinter import ttk, messagebox
import sqlite3
from pathlib import Path
# ١. بنحفظ البيانات جنب البرنامج عشان نلاقيها لما نفتحه تاني
file = Path(__file__).with_name("student.db")
first_run = not file.exists()
db = sqlite3.connect(file)
db.execute("PRAGMA foreign_keys = ON")
db.executescript("""
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, sku TEXT UNIQUE,
    shelf TEXT NOT NULL, stock INTEGER CHECK(stock >= 0)
);
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT, status TEXT DEFAULT 'Pending',
    created TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS order_items (
    order_id INTEGER REFERENCES orders(id) ON DELETE CASCADE,
    product_id INTEGER REFERENCES products(id), quantity INTEGER CHECK(quantity > 0),
    PRIMARY KEY(order_id, product_id)
);
""")
# بيانات للتجربة أول مرة بس، والكميات المتاحة بعد حجز الطلب
if first_run:
    db.execute("INSERT INTO products VALUES (1, 'Keyboard', 'KB1', 'B2', 14)")
    db.execute("INSERT INTO products VALUES (2, 'Mouse', 'MS2', 'C6', 24)")
    db.execute("INSERT INTO products VALUES (3, 'Notebook', 'NB3', 'E3', 28)")
    db.execute("INSERT INTO orders DEFAULT VALUES")
    db.executemany("INSERT INTO order_items VALUES (1, ?, ?)", [(1, 1), (2, 1), (3, 2)])
    db.commit()
# ٢. كل رف له مكان في الممر قدامه. بنسيب ٣ ممرات رأسية عند ٠ و٥ و١٠
dock = (0, 10)
shelves = {}
for row in range(5):
    for col in range(1, 9):
        name = "ABCDE"[row] + str(col)
        x = col if col <= 4 else col + 1
        shelves[name] = (x, row * 2)
# ٣. البحث بالعرض بيزور الأماكن القريبة الأول، فبنلاقي أقصر طريق لكل نقطة
def bfs(start):
    queue = [start]
    paths = {start: [start]}
    while queue:
        x, y = queue.pop(0)
        for a, b in [(x+1, y), (x-1, y), (x, y+1), (x, y-1)]:
            inside = 0 <= a <= 10 and 0 <= b <= 10
            aisle = b % 2 == 0 or a in (0, 5, 10)
