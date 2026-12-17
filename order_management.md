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
