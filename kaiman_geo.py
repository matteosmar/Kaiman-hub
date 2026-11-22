# -*- coding: utf-8 -*-
"""
Geometria comune degli strumenti KAIMAN: contorni dalle immagini, semplificazione, bordi morbidi, distanze.
Punti = liste [x, y] in pixel (y verso il basso).
"""
import math

try:
    import numpy as np
except Exception:          # numpy serve solo per il contorno automatico
    np = None


# ------------------------------------------------------------------ distanze ---
def seg_closest(px_, py_, ax, ay, bx, by):
    """Punto del segmento AB piu' vicino a P: (x, y, t, distanza^2)."""
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px_ - ax) * dx + (py_ - ay) * dy) / L))
    qx, qy = ax + t * dx, ay + t * dy
    return qx, qy, t, (qx - px_) ** 2 + (qy - py_) ** 2


def point_in_poly(x, y, pts):
    inside = False
    n = len(pts)
    j = n - 1
    for i in range(n):
        xi, yi = pts[i]
        xj, yj = pts[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def poly_area(pts):
    a = 0.0
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        a += x0 * y1 - x1 * y0
    return a / 2.0


def bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return [min(xs), min(ys), max(xs), max(ys)]


# ------------------------------------------------------------------ semplificazione ---
def simplify(pts, eps, closed=True):
    """Douglas-Peucker: toglie i punti che si discostano meno di 'eps' pixel dalla linea."""
    if len(pts) < 4 or eps <= 0:
        return [list(p) for p in pts]
    if closed:
        # si spezza il giro nei due punti piu' lontani fra loro, cosi' il risultato non dipende dal punto di partenza
        i0 = 0
        far = max(range(len(pts)), key=lambda i: (pts[i][0] - pts[0][0]) ** 2 + (pts[i][1] - pts[0][1]) ** 2)
        a = _dp(pts[i0:far + 1], eps)
        b = _dp(pts[far:] + [pts[i0]], eps)
        out = a[:-1] + b[:-1]
        return [list(p) for p in out] if len(out) >= 3 else [list(p) for p in pts]
    return [list(p) for p in _dp(pts, eps)]


def _dp(pts, eps):
    if len(pts) < 3:
        return list(pts)
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    e2 = eps * eps
    while stack:
        i, j = stack.pop()
        ax, ay = pts[i]
        bx, by = pts[j]
        best, bi = -1.0, -1
        for k in range(i + 1, j):
            d = seg_closest(pts[k][0], pts[k][1], ax, ay, bx, by)[3]
            if d > best:
                best, bi = d, k
        if best > e2 and bi > 0:
            keep[bi] = True
            stack.append((i, bi))
            stack.append((bi, j))
    return [p for p, k in zip(pts, keep) if k]


def chaikin(pts, closed=True, rounds=1):
    """Arrotonda gli spigoli tagliando ogni angolo (raddoppia i punti)."""
    out = [list(p) for p in pts]
    for _ in range(rounds):
        if len(out) < 3:
            return out
        new = []
        n = len(out)
        rng = range(n) if closed else range(n - 1)
        if not closed:
            new.append(out[0])
        for i in rng:
            a, b = out[i], out[(i + 1) % n]
            new.append([0.75 * a[0] + 0.25 * b[0], 0.75 * a[1] + 0.25 * b[1]])
            new.append([0.25 * a[0] + 0.75 * b[0], 0.25 * a[1] + 0.75 * b[1]])
        if not closed:
            new.append(out[-1])
        out = new
    return out


# ------------------------------------------------------------------ bordi morbidi ---
def catmull(pts, closed=True, step=4.0):
    """Curva morbida che passa per tutti i punti (Catmull-Rom centripeta). 'step' = distanza fra i campioni."""
    n = len(pts)
    if n < 3:
        return [list(p) for p in pts]
    out = []
    segs = n if closed else n - 1
    for i in range(segs):
        p0 = pts[(i - 1) % n] if (closed or i > 0) else pts[0]
        p1 = pts[i]
        p2 = pts[(i + 1) % n]
        p3 = pts[(i + 2) % n] if (closed or i + 2 < n) else pts[-1]
        if is_corner(p1):          # punto spigolo: la curva ne esce dritta
            p0 = p1
        if is_corner(p2):
            p3 = p2
        L = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        m = max(2, min(40, int(L / max(0.5, step))))
        for k in range(m):
            out.append(_cr(p0, p1, p2, p3, k / m))
    if not closed:
        out.append([pts[-1][0], pts[-1][1]])
    return out


def is_corner(p):
    return len(p) > 2 and bool(p[2])


def mark_corners(pts, closed, deg=70.0):
    """segna come spigolo i punti dove il contorno gira di piu' di 'deg' gradi; restituisce quanti"""
    n = len(pts)
    k = 0
    for i in range(n):
        if not closed and (i == 0 or i == n - 1):
            continue
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % n]
        v1 = (b[0] - a[0], b[1] - a[1])
        v2 = (c[0] - b[0], c[1] - b[1])
        l1, l2 = math.hypot(*v1), math.hypot(*v2)
        if l1 < 1e-6 or l2 < 1e-6:
            continue
        cosang = max(-1.0, min(1.0, (v1[0] * v2[0] + v1[1] * v2[1]) / (l1 * l2)))
        if math.degrees(math.acos(cosang)) > deg and not is_corner(b):
            del b[2:]
            b.append(1)
            k += 1
    return k


def shape_load(s):
    """forma letta da un file .collisioni.json (i punti spigolo sono in 'spigoli')"""
    pts = [[float(p[0]), float(p[1])] for p in s.get("points", [])]
    for j in s.get("spigoli", []) or []:
        if 0 <= j < len(pts):
            pts[j].append(1)
    return {"name": str(s.get("name", "forma")), "closed": bool(s.get("closed", s.get("type") == "poligono")),
            "smooth": bool(s.get("smooth", False)), "tag": str(s.get("tag", "solido")), "note": str(s.get("note", "")),
            "points": pts}


def shape_dump(s):
    d = {"name": s["name"], "type": "poligono" if s["closed"] else "linea", "closed": s["closed"],
         "smooth": s.get("smooth", False), "tag": s["tag"], "note": s.get("note", ""),
         "points": [[round(p[0], 1), round(p[1], 1)] for p in s["points"]]}
    if s.get("smooth") and len(s["points"]) >= 3:
        sp = [j for j, p in enumerate(s["points"]) if is_corner(p)]
        if sp:
            d["spigoli"] = sp
        d["curva"] = [[round(p[0], 1), round(p[1], 1)] for p in outline(s, 4.0)]
    return d


def _cr(p0, p1, p2, p3, t):
    def tj(ti, a, b):
        return ti + max(1e-4, math.hypot(b[0] - a[0], b[1] - a[1]) ** 0.5)
    t0 = 0.0
    t1 = tj(t0, p0, p1)
    t2 = tj(t1, p1, p2)
    t3 = tj(t2, p2, p3)
    tt = t1 + (t2 - t1) * t

    def lerp(a, b, ta, tb):
        k = (tt - ta) / (tb - ta)
        return (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
    a1 = lerp(p0, p1, t0, t1)
    a2 = lerp(p1, p2, t1, t2)
    a3 = lerp(p2, p3, t2, t3)
    b1 = lerp(a1, a2, t0, t2)
    b2 = lerp(a2, a3, t1, t3)
    c = lerp(b1, b2, t1, t2)
    return [c[0], c[1]]


def outline(shape, step=4.0):
    """Contorno vero di una forma: i punti, o la curva morbida che ci passa."""
    pts = shape.get("points", [])
    if shape.get("smooth") and len(pts) >= 3:
        return catmull(pts, shape.get("closed", True), step)
    return [[p[0], p[1]] for p in pts]


# ------------------------------------------------------------------ contorno da una maschera ---
def trace(mask):
    """Contorni di una maschera booleana (numpy HxW): lista di giri chiusi di punti agli angoli dei pixel.
    I giri esterni hanno area positiva (senso orario con y in basso), i buchi negativa."""
    if np is None:
        raise RuntimeError("Per il contorno automatico serve numpy (pip install numpy)")
    m = np.pad(mask.astype(bool), 1)
    nxt = {}
    # lati dei pixel pieni che confinano con un vuoto, orientati in senso orario attorno al pieno
    ys, xs = np.nonzero(m[1:-1, 1:-1])
    xs = xs + 1
    ys = ys + 1
    up = ~m[ys - 1, xs]
    rt = ~m[ys, xs + 1]
    dn = ~m[ys + 1, xs]
    lf = ~m[ys, xs - 1]
    edges = []
    for sel, a, b in ((up, (0, 0), (1, 0)), (rt, (1, 0), (1, 1)), (dn, (1, 1), (0, 1)), (lf, (0, 1), (0, 0))):
        X, Y = xs[sel], ys[sel]
        for x, y in zip(X.tolist(), Y.tolist()):
            edges.append(((x + a[0] - 1, y + a[1] - 1), (x + b[0] - 1, y + b[1] - 1)))
    for a, b in edges:
        nxt.setdefault(a, []).append(b)
    loops = []
    while nxt:
        start = next(iter(nxt))
        loop = [start]
        cur = start
        prev_dir = None
        while True:
            outs = nxt.get(cur)
            if not outs:
                break
            if len(outs) > 1 and prev_dir is not None:
                # incrocio in diagonale: si gira a destra per restare sullo stesso pezzo
                def turn(b, cur=cur, pd=prev_dir):
                    d = (b[0] - cur[0], b[1] - cur[1])
                    return -(pd[0] * d[1] - pd[1] * d[0])
                outs.sort(key=turn)
            b = outs.pop(0)
            if not outs:
                del nxt[cur]
            prev_dir = (b[0] - cur[0], b[1] - cur[1])
            cur = b
            if cur == start:
                break
            loop.append(cur)
        if len(loop) >= 4:
            loops.append(_collinear(loop))
    return loops


def _collinear(loop):
    out = []
    n = len(loop)
    for i in range(n):
        a, b, c = loop[i - 1], loop[i], loop[(i + 1) % n]
        if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) != 0:
            out.append([float(b[0]), float(b[1])])
    return out


def alpha_outlines(img, thr=128, eps=2.0, min_area=64, clean=1):
    """Contorni esterni delle parti non trasparenti di un'immagine PIL (gia' semplificati), dal piu' grande."""
    from PIL import ImageFilter
    a = img.getchannel("A") if img.mode == "RGBA" else img.convert("L")
    if clean:
        k = 2 * clean + 1
        a = a.filter(ImageFilter.MinFilter(k)).filter(ImageFilter.MaxFilter(k))
        a = a.filter(ImageFilter.MaxFilter(k)).filter(ImageFilter.MinFilter(k))
    mask = np.array(a) >= thr
    loops = [lp for lp in trace(mask) if poly_area(lp) > min_area]
    loops.sort(key=lambda lp: -abs(poly_area(lp)))
    return [simplify(lp, eps, True) for lp in loops]
