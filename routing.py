"""Unit-cost aisle grid. Shelf addresses are zero-based, in row/column order."""
from collections import deque
from functools import cache

ROWS, COLS = 5, 8
DOCK = (0, ROWS * 2)


def face(row, col):
    if not (0 <= row < ROWS and 0 <= col < COLS):
        raise ValueError("Shelf outside the map. Use rows A–E and columns 1–8.")
    return (col + 1 + (col >= COLS // 2), row * 2)


def walkable(x, y):
    return (0 <= x <= COLS + 2 and 0 <= y <= ROWS * 2
            and (y % 2 == 0 or x in (0, COLS // 2 + 1, COLS + 2)))


def paths_from(start):
    paths = {start: [start]}
    queue = deque([start])
    while queue:
        x, y = queue.popleft()
        for point in ((x+1, y), (x, y-1), (x-1, y), (x, y+1)):
            if point not in paths and walkable(*point):
                paths[point] = paths[x, y] + [point]
                queue.append(point)
    return paths


def plan(items):
    groups = {}
    for item in items:
        groups.setdefault(face(item["row"], item["col"]), []).append(item)
    points = [DOCK] + sorted(groups)
    paths = [paths_from(p) for p in points]
    dist = [[len(paths[i][p])-1 for p in points] for i in range(len(points))]
    remaining = tuple(range(1, len(points)))

    @cache
    def best(i, left):
        if not left:
            return dist[i][0], ()
        options = []
        for j in left:
            cost, tail = best(j, tuple(k for k in left if k != j))
            options.append((dist[i][j]+cost, (j,) + tail))
        return min(options)

    exact = len(remaining) <= 12
    if exact:
        sequence = best(0, remaining)[1]
        best.cache_clear()
    else:
        sequence = ()
        while remaining:
            j = min(remaining, key=dist[sequence[-1] if sequence else 0].__getitem__)
            sequence += (j,)
            remaining = tuple(k for k in remaining if k != j)
    path, stops, prev = [DOCK], [], 0
    for j in sequence + (0,):
        path.extend(paths[prev][points[j]][1:])
        if j:
            stops.append(dict(point=points[j], items=groups[points[j]]))
        prev = j
    return dict(path=path, stops=stops, exact=exact)
