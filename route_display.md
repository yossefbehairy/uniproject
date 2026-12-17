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
