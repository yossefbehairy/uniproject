"""PickPath desktop application. Run with python main.py."""
import sqlite3
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from pathlib import Path

from database import Database
from routing import ROWS, COLS, DOCK, face, plan

BLUE, INK, BG = "#2358d4", "#152944", "#f0f4fa"
SHELVES = [f"{chr(65+r)}{c+1}" for r in range(ROWS) for c in range(COLS)]


def shelf(p):
    return f"{chr(65+p['row'])}{p['col']+1}"


def button(parent, label, command, primary=False):
    b = ttk.Button(parent, text=label, command=command, style="Blue.TButton" if primary else "TButton")
    b.pack(side="left", padx=3)
    return b


def bar(parent):
    frame = ttk.Frame(parent)
    frame.pack(fill="x", pady=10)
    return frame


def table(parent, columns, height=8):
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True)
    tree = ttk.Treeview(frame, columns=list(columns), show="headings", selectmode="browse", height=height)
    for name, width in columns.items():
        tree.heading(name, text=name)
        tree.column(name, width=width, minwidth=30)
    scroll = ttk.Scrollbar(frame, command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    tree.pack(fill="both", expand=True)
    return tree


def selected(tree):
    if not tree.selection():
        raise ValueError("Select a row first.")
    return int(tree.selection()[0])


def popup(parent, title):
    win = tk.Toplevel(parent, background=BG, padx=18, pady=12)
    win.title(title)
    win.transient(parent)
    win.geometry(f"+{parent.winfo_rootx()+80}+{parent.winfo_rooty()+60}")
    win.bind("<Escape>", lambda e: win.destroy())
    win.grab_set()
    return win


class PickPath(tk.Tk):
    def __init__(self, db):
        super().__init__()
        self.db, self.order = db, None
        self.title("PickPath  |  Warehouse")
        self.geometry("1120x700")
        self.minsize(930, 570)
        self.configure(bg=BG)
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", font=("Segoe UI", 10), background=BG, foreground=INK)
        style.configure("TButton", background="white", padding=(9, 7))
        style.configure("Blue.TButton", background=BLUE, foreground="white")
        style.map("Blue.TButton", background=[("disabled", "#8494ad"), ("active", "#1944a8")])
        style.configure("Treeview", rowheight=31, background="white", fieldbackground="white")
        style.configure("Treeview.Heading", padding=6, font=("Segoe UI", 10, "bold"))
        style.map("Treeview", background=[("selected", BLUE)])
        style.configure("TNotebook.Tab", padding=(18, 8))
        style.map("TNotebook.Tab", background=[("selected", BLUE)], foreground=[("selected", "white")])
        tk.Label(self, text="PickPath    /    Warehouse 01", bg=INK, fg="white",
                 font=("Segoe UI", 16, "bold"), anchor="w", padx=22, pady=12).pack(fill="x")
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=18, pady=14)
        route, stock = (ttk.Frame(self.tabs, padding=12) for _ in range(2))
        self.tabs.add(route, text="Orders & routes")
        self.tabs.add(stock, text="Inventory")
        top = bar(route)
        self.selector = ttk.Combobox(top, state="readonly", width=43)
        self.selector.pack(side="left", padx=5)
        self.selector.bind("<<ComboboxSelected>>", self.select_order)
        button(top, "+ New order", self.new_order, True)
        self.summary = ttk.Label(top, font=("Segoe UI", 11, "bold"))
        self.summary.pack(side="right")
        self.canvas = tk.Canvas(route, bg="white", highlightthickness=0, width=450, height=360)
        self.canvas.pack(side="left", fill="both", expand=True, padx=(0, 12))
        panel = ttk.Frame(route)
        panel.pack(side="right", fill="y")
        self.method = ttk.Label(panel, padding=8)
        self.method.pack()
        self.hint = ttk.Label(panel, wraplength=320, justify="center", padding=6)
        self.hint.pack(side="bottom")
        self.repeat = ttk.Button(panel, text="Copy to new order", style="Blue.TButton",
                                 command=lambda: self.new_order(copy=True))
        self.tools = ttk.Frame(panel)
        self.actions = {}
        for pair in [[("Add item", self.add_item), ("Edit quantity", self.edit_item)],
                     [("Complete order", lambda: self.finish(True)), ("Cancel order", lambda: self.finish(False))]]:
            row = ttk.Frame(self.tools)
            row.pack(side="bottom", pady=4)
            for label, fn in pair:
                self.actions[label] = button(row, label, fn, label=="Complete order")
        self.pick = table(panel, {"Stop": 48, "Shelf": 55, "Product": 174, "Qty": 48})
        self.pick.bind("<Double-1>", lambda e: self.edit_item() if self.pending and self.pick.identify_row(e.y) else None)
        controls = bar(stock)
        button(controls, "+ Add product", lambda: self.product(None), True)
        button(controls, "Edit product", lambda: self.product(selected(self.inventory)))
        button(controls, "Delete product", self.delete_product)
        self.inventory = table(stock, {"SKU": 140, "Product": 310, "Shelf": 90, "Available": 100})
        self.inventory.bind("<Double-1>", lambda e: self.product(selected(self.inventory)) if self.inventory.identify_row(e.y) else None)
        ttk.Label(controls, text="Select a product to edit or delete it.").pack(side="left", padx=12)
        self.refresh()
        self.canvas.bind("<Configure>", self.draw)

    def select_order(self, event):
        index = self.selector.current()
        if index >= 0:
            self.refresh(self.orders[index]["id"])
        self.pick.focus_set()

    def report_callback_exception(self, kind, error, tb):
        if not isinstance(error, (ValueError, sqlite3.Error)):
            super().report_callback_exception(kind, error, tb)
        messagebox.showerror("PickPath", str(error), parent=self.grab_current() or self)

    def refresh(self, order=None):
        self.products = {p["id"]: p for p in self.db.get_products()}
        self.inventory.delete(*self.inventory.get_children())
        for i, p in self.products.items():
            self.inventory.insert("", "end", iid=i, values=(p["sku"], p["name"], shelf(p), p["quantity"]))
        self.orders = self.db.get_orders()[::-1]
        self.selector["values"] = [f"#{o['id']:04}   {o['status']}   ·   {o['order_date']} UTC" for o in self.orders]
        current = next((o for o in self.orders if o["id"] == (order or self.order)), None)
        if not current and self.orders:
            current = next((o for o in self.orders if o["status"]=="Pending"), self.orders[0])
        self.order = current["id"] if current else None
        if current:
            self.selector.current(self.orders.index(current))
        else:
            self.selector.set("No orders yet")
        items = self.db.get_order_items(self.order) if current else []
        self.route = plan(items)
        self.pick.delete(*self.pick.get_children())
        for n, stop in enumerate(self.route["stops"], 1):
            for p in stop["items"]:
                self.pick.insert("", "end", iid=p["product_id"], values=(n, shelf(p), p["name"], p["quantity"]))
        self.summary["text"] = f"{len(self.route['stops'])} stops    ·    {sum(p['quantity'] for p in items)} units    ·    {len(self.route['path'])-1} steps"
        self.method["text"] = "Shortest round trip" if self.route["exact"] else "Nearest stop first"
        self.pending = bool(current and current["status"] == "Pending")
        self.tools.pack_forget()
        self.repeat.pack_forget()
        if self.pending:
            self.tools.pack(side="bottom", before=self.pick.master)
            if items:
                self.pick.selection_set(self.pick.get_children()[0])
            for label in ("Edit quantity", "Complete order"):
                self.actions[label]["state"] = "normal" if items else "disabled"
            self.hint["text"] = "Select a row to edit its quantity." if items else "Add an item to complete this order."
        elif current:
            self.hint["text"] = "Completed order · Read only. Copy it to edit quantities and place a new order."
            self.repeat.pack(side="bottom", before=self.pick.master, pady=5)
        else:
            self.hint["text"] = "Choose + New order to start picking."
        self.draw()

    def draw(self, event=None):
        c = self.canvas
        c.delete("all")
        dx, dy = (c.winfo_width()-80)/(COLS+2), (c.winfo_height()-82)/(ROWS*2)
        def xy(point):
            return 40+point[0]*dx, 33+point[1]*dy
        targets = {s["point"] for s in self.route["stops"]}
        for i, label in enumerate(SHELVES):
            point = face(*divmod(i, COLS))
            x, y = xy(point)
            y += dy
            active = point in targets
            c.create_rectangle(x-dx*.45, y-dy*.45, x+dx*.45, y+dy*.45,
                               fill="#dceaff" if active else BG, outline=BLUE if active else "#cdd9e9")
            c.create_text(x, y, text=label, fill=BLUE if active else "#526782")
        if self.route["stops"]:
            c.create_line(*[xy(p) for p in self.route["path"]], fill=BLUE, width=4)
        for n, stop in enumerate(self.route["stops"], 1):
            x, y = xy(stop["point"])
            c.create_oval(x-13, y-13, x+13, y+13, fill=BLUE, outline="white")
            c.create_text(x, y, text=n, fill="white")
        x, y = xy(DOCK)
        c.create_oval(x-10, y-10, x+10, y+10, fill="#00866a", outline="white")
        c.create_text(x, y+23, text="DOCK", fill="#00755c")

    def product(self, pid):
        p = self.products[pid] if pid else dict(name="", sku="", row=0, col=0, quantity=0)
        win = popup(self, "Edit product" if pid else "Add product")
        fields = []
        for name, value in zip(("Name", "SKU", "Shelf", "Available stock"),
                               (p["name"], p["sku"], shelf(p), p["quantity"])):
            ttk.Label(win, text=name).pack(anchor="w", pady=4)
            field = ttk.Combobox(win, values=SHELVES, state="readonly") if name=="Shelf" else ttk.Entry(win, width=36)
            field.pack(fill="x")
            if name=="Shelf":
                field.set(value)
            else:
                field.insert(0, value)
            fields.append(field)

        def save():
            name, sku, location, quantity = [f.get() for f in fields]
            args = (name, sku, *divmod(SHELVES.index(location), COLS), int(quantity))
            if pid:
                self.db.update_product(pid, *args)
            else:
                self.db.add_product(*args)
            win.destroy()
            self.refresh()
        button(bar(win), "Save product", save, True)

    def delete_product(self):
        pid = selected(self.inventory)
        if messagebox.askyesno("Inventory", f"Delete {self.products[pid]['name']}?", parent=self):
            self.db.delete_product(pid)
            self.refresh()

    def new_order(self, copy=False):
        initial = {p["product_id"]: p["quantity"] for p in self.db.get_order_items(self.order)} if copy else {}
        win = popup(self, "Copy to new order" if copy else "New order")
        ttk.Label(win, text="Select a row and set the quantity. Zero removes it.").pack(pady=8)
        tree = table(win, {"Product": 200, "SKU": 105, "Available": 90, "Order qty": 95})
        for i, p in self.products.items():
            if p["quantity"] or i in initial:
                tree.insert("", "end", iid=i, values=(p["name"], p["sku"], p["quantity"], initial.get(i, 0)))
        if not tree.get_children():
            win.destroy()
            raise ValueError("Add stock in Inventory first.")

        tree.selection_set(tree.get_children()[0])
        def change(event=None):
            if event and not tree.identify_row(event.y):
                return
            pid = selected(tree)
            p = self.products[pid]
            q = simpledialog.askinteger("Quantity", p["name"], parent=win, minvalue=0,
                                        maxvalue=p["quantity"], initialvalue=int(tree.set(pid, "Order qty")) or 1)
            if q is not None:
                tree.set(pid, "Order qty", q)
            win.grab_set()

        def save():
            lines = [dict(id=int(i), quantity=q) for i in tree.get_children()
                     if (q := int(tree.set(i, "Order qty")))]
            if not lines:
                raise ValueError("Use Set quantity to enter at least one unit before creating the order.")
            for line in lines:
                p = self.products[line["id"]]
                if line["quantity"] > p["quantity"]:
                    raise ValueError(f"Only {p['quantity']} units available for {p['name']}. Reduce the quantity.")
            oid = self.db.create_with_items(lines)
            win.destroy()
            self.refresh(oid)
        tree.bind("<Double-1>", change)
        row = bar(win)
        button(row, "Set quantity", change)
        button(row, "Create order", save, True)

    def add_item(self):
        ids = [i for i,p in self.products.items() if p["quantity"] and not self.pick.exists(i)]
        if not ids:
            raise ValueError("No other products in stock.")
        win = popup(self, "Add item")
        choices = [f"{self.products[i]['name']} · {self.products[i]['sku']} ({self.products[i]['quantity']} left)" for i in ids]
        product = ttk.Combobox(win, values=choices, state="readonly", width=43)
        product.pack(pady=8)
        product.current(0)
        ttk.Label(win, text="Units").pack(anchor="w")
        qty = ttk.Entry(win)
        qty.insert(0, "1")
        qty.pack(fill="x")

        def save():
            units = int(qty.get())
            if units < 1:
                raise ValueError("Enter at least one unit.")
            self.db.set_item(self.order, ids[product.current()], units)
            win.destroy()
            self.refresh()
        button(bar(win), "Add to order", save, True)

    def edit_item(self):
        pid = selected(self.pick)
        old = int(self.pick.set(pid, "Qty"))
        qty = simpledialog.askinteger("Edit quantity", "Units (zero removes this item)", parent=self,
                                      initialvalue=old, minvalue=0, maxvalue=old+self.products[pid]["quantity"])
        if qty is not None:
            self.db.set_item(self.order, pid, qty)
            self.refresh()

    def finish(self, complete):
        question = "Complete this order?" if complete else "Delete this order and restore stock?"
        if messagebox.askyesno("PickPath", question, parent=self):
            if complete:
                self.db.complete_order(self.order)
            else:
                self.db.delete_order(self.order)
            self.refresh()


if __name__ == "__main__":
    db = Database()
    if Path(db.db_path).exists():
        db.init_db()
    else:
        db.seed_demo_data()
    PickPath(db).mainloop()
