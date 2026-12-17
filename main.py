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
            if inside and aisle and (a, b) not in paths:
                paths[a, b] = paths[x, y] + [(a, b)]
                queue.append((a, b))
    return paths
# بنختار أقرب رف لسه مازرناهوش، وفي الآخر بنرجع لنقطة البداية
def plan(items):
    remaining = []
    for name, shelf, quantity in items:
        if shelf not in remaining:
            remaining.append(shelf)
    route = [dock]
    stops = []
    while remaining:
        paths = bfs(route[-1])
        nearest = remaining[0]
        for shelf in remaining:
            if len(paths[shelves[shelf]]) < len(paths[shelves[nearest]]):
                nearest = shelf
        route.extend(paths[shelves[nearest]][1:])  # أول نقطة موجودة بالفعل
        stops.append(nearest)
        remaining.remove(nearest)
    route.extend(bfs(route[-1])[dock][1:])
    return route, stops
# ٤. بنحوّل إحداثيات المخزن لمكان على الشاشة ونرسم الرفوف والمسار
def screen(point):
    x, y = point
    return 36 + x * 52, 28 + y * 38

def draw(items):
    route, stops = plan(items)
    canvas.delete("all")
    for shelf in shelves:
        x, y = screen(shelves[shelf])
        color = "#c9e2ff" if shelf in stops else "#e6edf5"
        canvas.create_rectangle(x-23, y+21, x+23, y+55, fill=color, outline="#bdd0e5")
        canvas.create_text(x, y+38, text=shelf)
    for i in range(1, len(route)):
        canvas.create_line(screen(route[i-1]), screen(route[i]), fill="royalblue", width=4)
    canvas.create_text(36, 430, text="DOCK", fill="green")
    picks.delete(0, tk.END)
    for i, shelf in enumerate(stops, start=1):
        x, y = screen(shelves[shelf])
        canvas.create_oval(x-13, y-13, x+13, y+13, fill="royalblue", outline="white")
        canvas.create_text(x, y, text=i, fill="white")
        for name, location, quantity in items:
            if location == shelf:
                picks.insert(tk.END, f" {i}.  {shelf}   {name}  × {quantity}")
    summary.config(text=f"{len(stops)} stops    •    {len(route)-1} steps")
# ٥. بعد أي تعديل بنقرأ البيانات من جديد ونحدّث الشاشة
def refresh():
    global products, orders
    products = db.execute("SELECT * FROM products ORDER BY id").fetchall()
    orders = db.execute("SELECT id, status, created FROM orders ORDER BY id DESC").fetchall()
    inventory.delete(*inventory.get_children())
    choices = []
    for pid, name, sku, shelf, stock in products:
        inventory.insert("", "end", iid=pid, values=(name, sku, shelf, stock))
        choices.append(f"{name} | {sku} | {stock} left")
    product_box["values"] = choices
    product_box.set("")
    order_box["values"] = [f"#{i}   {status}   {date}" for i, status, date in orders]
    order_box.set("")
    for index, order in enumerate(orders):
        if order[0] == current:
            order_box.current(index)
    show_order()

def show_order(event=None):
    global current
    index = order_box.current()
    current = orders[index][0] if index >= 0 else None
    pending = current is not None and orders[index][1] == "Pending"
    items = db.execute("""SELECT name, shelf, quantity FROM order_items
        JOIN products ON product_id = products.id WHERE order_id = ?""", (current,)).fetchall()
    for button in actions:
        button.config(state="normal" if pending else "disabled")
    if not items:
        complete.config(state="disabled")
    draw(items)
# ٦. بنضيف طلب فاضي وبعدين نحدد المنتجات والكميات
def new_order():
    global current
    current = db.execute("INSERT INTO orders DEFAULT VALUES").lastrowid
    db.commit()
    refresh()
# لو غيرنا الكمية من ٢ إلى ٥ بنخصم ٣ بس. الصفر بيشيل الصنف ويرجع رصيده
def set_quantity():
    index = product_box.current()
    if index < 0 or not units.get().isdecimal() or len(units.get()) > 9:
        return messagebox.showerror("Order", "Choose a product and enter a whole number.")
    pid = products[index][0]
    stock = db.execute("SELECT stock FROM products WHERE id=?", (pid,)).fetchone()[0]
    quantity = int(units.get())
    key = (current, pid)
    row = db.execute("SELECT quantity FROM order_items WHERE order_id=? AND product_id=?", key).fetchone()
    old = row[0] if row else 0
    if quantity > stock + old:
        return messagebox.showerror("Stock", f"Maximum quantity is {stock + old}.")
    with db:  # العمليتين ينجحوا مع بعض أو يتلغوا مع بعض
        db.execute("UPDATE products SET stock=? WHERE id=?", (stock + old - quantity, pid))
        db.execute("DELETE FROM order_items WHERE order_id=? AND product_id=?", key)
        if quantity > 0:
            db.execute("INSERT INTO order_items VALUES (?, ?, ?)", (current, pid, quantity))
    refresh()
# عند الإتمام الكمية محجوزة بالفعل، وعند الإلغاء بنرجعها للمخزن
def finish():
    if messagebox.askyesno("Order", "Complete this order?"):
        db.execute("UPDATE orders SET status='Completed' WHERE id=?", (current,))
        db.commit()
        refresh()

def cancel():
    global current
    if not messagebox.askyesno("Order", "Cancel and return stock?"):
        return
    with db:
        rows = db.execute("SELECT product_id, quantity FROM order_items WHERE order_id=?", (current,))
        for pid, quantity in rows:
            db.execute("UPDATE products SET stock=stock+? WHERE id=?", (quantity, pid))
        db.execute("DELETE FROM orders WHERE id=?", (current,))
    current = db.execute("SELECT MAX(id) FROM orders").fetchone()[0]
    refresh()
# ٧. اختيار منتج من الجدول بيملى الخانات عشان نعدله
def select_product(event):
    if inventory.selection():
        for field, value in zip(fields, inventory.item(inventory.selection()[0], "values")):
            field.set(value)

def save_product():
    name, sku, shelf, stock = [field.get().strip() for field in fields]
    if not name or not sku or shelf not in shelves or not stock.isdecimal() or len(stock) > 9:
        return messagebox.showerror("Inventory", "Enter name, SKU, shelf A1–E8 and available stock.")
    existing = db.execute("SELECT id FROM products WHERE sku=?", (sku,)).fetchone()
    if existing:
        if not messagebox.askyesno("Inventory", f"Update existing product {sku}?"): return
        db.execute("UPDATE products SET name=?, shelf=?, stock=? WHERE sku=?", (name, shelf, int(stock), sku))
    else:
        db.execute("INSERT INTO products(name,sku,shelf,stock) VALUES(?,?,?,?)", (name, sku, shelf, int(stock)))
    db.commit()
    refresh()

def delete_product():
    if not inventory.selection(): return messagebox.showinfo("Inventory", "Select a product first.")
    if messagebox.askyesno("Inventory", "Delete selected product?"):
        try:
            with db:
                db.execute("DELETE FROM products WHERE id=?", inventory.selection())
            refresh()
        except sqlite3.IntegrityError:
            messagebox.showerror("Inventory", "This product belongs to an order.")
# ٨. هنا بنعمل نافذة البرنامج وتبويب للطلبات وتبويب للمخزن
root = tk.Tk()
root.title("PickPath | Student edition")
tabs = ttk.Notebook(root)
tabs.pack(padx=12, pady=12)
page = ttk.Frame(tabs, padding=12)
stock_page = ttk.Frame(tabs, padding=12)
tabs.add(page, text="Orders & routes")
tabs.add(stock_page, text="Inventory")
canvas = tk.Canvas(page, width=590, height=455, bg="white")
canvas.pack(side="left", padx=10)
order_box = ttk.Combobox(page, state="readonly", width=42)
order_box.pack()
order_box.bind("<<ComboboxSelected>>", show_order)
ttk.Button(page, text="+ New order", command=new_order).pack(fill="x", pady=5)
summary = ttk.Label(page, font=("Segoe UI", 12, "bold"))
summary.pack()
picks = tk.Listbox(page, height=8, font=("Segoe UI", 11))
picks.pack(fill="x", pady=5)
product_box = ttk.Combobox(page, state="readonly")
product_box.pack(fill="x")
ttk.Label(page, text="Total units for this product (0 removes it)").pack()
units = ttk.Entry(page)
units.pack(fill="x")
units.insert(0, "1")
save = ttk.Button(page, text="Set quantity", command=set_quantity)
complete = ttk.Button(page, text="Complete order", command=finish)
remove = ttk.Button(page, text="Cancel order", command=cancel)
actions = [save, complete, remove]
for button in actions:
    button.pack(fill="x", pady=3)
# كل منتج له كود مميز. نفس الكود يعدّل المنتج وكود جديد يضيف منتج
columns = ["Name", "SKU", "Shelf", "Available"]
inventory = ttk.Treeview(stock_page, columns=columns, show="headings")
inventory.pack(fill="x")
inventory.bind("<<TreeviewSelect>>", select_product)
fields = []
for column in columns:
    inventory.heading(column, text=column)
    field = tk.StringVar()
    fields.append(field)
    ttk.Label(stock_page, text=column).pack()
    ttk.Entry(stock_page, textvariable=field).pack()
ttk.Button(stock_page, text="Save by SKU", command=save_product).pack(side="left")
ttk.Button(stock_page, text="Delete selected", command=delete_product).pack(side="right")
# بنعرض أحدث طلب ونستنى ضغطات المستخدم
current = db.execute("SELECT MAX(id) FROM orders").fetchone()[0]
refresh()
root.mainloop()
db.close()
