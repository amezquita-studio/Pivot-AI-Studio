# modules/engine/intervals.py: operaciones con rangos [a, b) (segundos o frames)
# Todas las funciones devuelven listas ordenadas y sin solapes.


def merge(ranges, gap=0.0):
    """Une rangos que se solapan o están a menos de `gap`."""
    out = []
    for a, b in sorted((float(a), float(b)) for a, b in ranges if b > a):
        if out and a <= out[-1][1] + gap:
            if b > out[-1][1]:
                out[-1][1] = b
        else:
            out.append([a, b])
    return [(a, b) for a, b in out]


def subtract(ranges, holes):
    """ranges menos holes."""
    holes = merge(holes)
    out = []
    for a, b in merge(ranges):
        cur = a
        for ha, hb in holes:
            if hb <= cur or ha >= b:
                continue
            if ha > cur:
                out.append((cur, ha))
            cur = max(cur, hb)
            if cur >= b:
                break
        if cur < b:
            out.append((cur, b))
    return out


def intersect(x, y):
    x, y = merge(x), merge(y)
    out, i, j = [], 0, 0
    while i < len(x) and j < len(y):
        a = max(x[i][0], y[j][0])
        b = min(x[i][1], y[j][1])
        if b > a:
            out.append((a, b))
        if x[i][1] < y[j][1]:
            i += 1
        else:
            j += 1
    return out


def complement(ranges, start, end):
    """Lo que no está en ranges dentro de [start, end)."""
    return subtract([(start, end)], ranges)


def total(ranges):
    return sum(b - a for a, b in ranges)
