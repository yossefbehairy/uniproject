import json
import sqlite3
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from database import Database
from routing import plan, face, ROWS, COLS


class Handler(BaseHTTPRequestHandler):
    def reply(self, value, status=200):
        html = isinstance(value, bytes)
        data = value if html else json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", ("text/html" if html else "application/json") + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/":
            self.reply(Path(__file__).with_name("index.html").read_bytes())
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/api" or self.headers.get("Content-Type") != "application/json":
            return self.send_error(400)
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
            return self.send_error(403)
        db = self.server.db
        try:
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 100000:
                raise ValueError("Invalid request size.")
            data = json.loads(self.rfile.read(size))
            action = data["action"]
            oid = data.get("order")
            if action == "product":
                face(data["row"], data["col"])
                args = [data[k] for k in ("name", "sku", "row", "col", "quantity")]
                if data.get("id"):
                    db.update_product(data["id"], *args)
                else:
                    db.add_product(*args)
            elif action == "remove":
                db.delete_product(data["id"])
            elif action == "create":
                oid = db.create_with_items(data["lines"])
            elif action == "cancel":
                db.delete_order(oid)
                oid = None
            elif action == "complete":
                db.complete_order(oid)
            elif action == "item":
                db.set_item(oid, data["id"], data["quantity"])
            elif action != "read":
                raise ValueError("Unknown action.")
            orders = db.get_orders()[::-1]
            if not any(o["id"] == oid for o in orders):
                oid = next((o["id"] for o in orders if o["status"] == "Pending"),
                           orders[0]["id"] if orders else None)
            items = db.get_order_items(oid) if oid else []
            try:
                route = plan(items)
            except ValueError as exc:
                route = dict(path=[], stops=[], error=str(exc))
            self.reply(dict(products=db.get_products(), orders=orders, order=oid,
                            items=items, route=route, rows=ROWS, cols=COLS))
        except sqlite3.IntegrityError:
            self.reply(dict(error="Check the SKU is unique and quantities are valid."), 400)
        except (KeyError, TypeError, ValueError, OverflowError, sqlite3.Error) as exc:
            self.reply(dict(error=str(exc)), 400)


def server(db, port=8765):
    http = HTTPServer(("127.0.0.1", port), Handler)
    http.db = db
    return http


if __name__ == "__main__":
    db = Database()
    if Path(db.db_path).exists():
        db.init_db()
    else:
        db.seed_demo_data()
    print("PickPath http://127.0.0.1:8765/", flush=True)
    server(db).serve_forever()
