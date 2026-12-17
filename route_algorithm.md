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
