# -*- coding: utf-8 -*-
"""
Costruzione dei PACCHETTI per l'Editor livelli a partire da quello che esporta il gioco
(tests/pacchetto_livello.tscn nel progetto Godot: un'immagine per ogni pezzo del mondo + scena.json).

Un pacchetto e' una cartella con:
    <nome>.livelli.json        livelli, oggetti, segnaposto, collegamenti al codice del gioco
    blocchi/<id>.png           immagine di ogni oggetto
    blocchi/<id>.collisioni.json   le sue collisioni (in pixel dell'immagine: si spostano con l'oggetto)
    anteprima.png              piccola anteprima (per l'elenco dei pacchetti)

Le ricette dei livelli (es. crea_pacchetti_patus.py) dicono quali pezzi formano un oggetto, in che strato va, come si
puo' muovere e quale numero del codice cambia quando lo si sposta ("gioco").
"""
import json
import os
import shutil
import subprocess
import time

import numpy as np
from PIL import Image

import kaiman_geo as geo

FORMAT = "kaiman-livelli"
VERSION = 2
UNITS = ("pixel del mondo del gioco (schermo 1152x648), y verso il basso; x, y di un oggetto = centro della sua "
         "immagine; rotazione in gradi in senso orario")
TRANSFORM = "mondo = (x, y) + R(rotazione) * ((p - dimensione/2) * scala * (-1 se specchiato))"

GODOT_DEFAULT = r"C:\Users\39338\Desktop\QG\Programmi utili\Godot_v4.6.1-stable_win64.exe\Godot_v4.6.1-stable_win64_console.exe"


def run_godot_export(game_dir, out_dir, mode, godot=GODOT_DEFAULT, appdata=None, log=print,
                     scena="res://tests/pacchetto_livello.tscn"):
    """Lancia il gioco in modalita' esportazione (APPDATA su una cartella di prova: i salvataggi veri non si toccano).
    scena: quella che fotografa il livello; puo' stare anche fuori dal gioco (es. esporta_bunker.tscn, qui accanto)."""
    os.makedirs(out_dir, exist_ok=True)
    env = dict(os.environ)
    env["APPDATA"] = appdata or os.path.join(out_dir, "_appdata_prova")
    os.makedirs(env["APPDATA"], exist_ok=True)
    cmd = [godot, "--path", game_dir, "--resolution", "1152x648", scena, "--", out_dir, mode]
    log("Avvio il gioco per l'esportazione (circa un minuto)...")
    p = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    for line in (p.stdout or "").splitlines():
        if line.startswith(("SCENA", "FATTO", "ERRORE")):
            log("  " + line)
    if p.returncode != 0:
        raise RuntimeError("Il gioco non ha finito l'esportazione:\n" + (p.stdout or "")[-2000:] + (p.stderr or "")[-2000:])


# ------------------------------------------------------------------ scena esportata ---
class Scene:
    def __init__(self, dump_dir, name):
        self.dir = os.path.join(dump_dir, name)
        self.meta = json.load(open(os.path.join(self.dir, "scena.json"), encoding="utf-8"))
        self.objs = {o["i"]: o for o in self.meta["oggetti"]}
        self.floor_y = float(self.meta["floor_y"])
        self.consts = self.meta.get("costanti", {})
        self._img = {}

    def image(self, i):
        """immagine del pezzo i, con l'alfa corretto (la SubViewport di Godot la da' premoltiplicata)"""
        if i not in self._img:
            im = Image.open(os.path.join(self.dir, self.objs[i]["file"])).convert("RGBA")
            self._img[i] = unpremultiply(im)
        return self._img[i]

    def find(self, cond):
        return [o["i"] for o in self.meta["oggetti"] if cond(o)]


def unpremultiply(im):
    a = np.asarray(im).astype(np.float32)
    al = a[..., 3:4]
    rgb = np.where(al > 0, np.clip(a[..., :3] * 255.0 / np.maximum(al, 1.0), 0, 255), 0)
    out = np.concatenate([rgb, al], axis=2).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def composite(scene, members, scale=None):
    """Unisce piu' pezzi in un'immagine sola. Restituisce (immagine, [x0, y0, x1, y1] nel mondo, scala dell'immagine)."""
    objs = [scene.objs[i] for i in members]
    x0 = min(o["x"] for o in objs)
    y0 = min(o["y"] for o in objs)
    x1 = max(o["x"] + o["w"] for o in objs)
    y1 = max(o["y"] + o["h"] for o in objs)
    gs = scale if scale is not None else min(o["scala"] for o in objs)
    W, H = max(1, int(round((x1 - x0) * gs))), max(1, int(round((y1 - y0) * gs)))
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for o in sorted(objs, key=lambda o: (o["z"], o["i"])):
        im = scene.image(o["i"])
        tw, th = max(1, int(round(o["w"] * gs))), max(1, int(round(o["h"] * gs)))
        if im.size != (tw, th):
            im = im.resize((tw, th), Image.LANCZOS)
        out.alpha_composite(im, (int(round((o["x"] - x0) * gs)), int(round((o["y"] - y0) * gs))))
    return out, [x0, y0, x0 + W / gs, y0 + H / gs], gs


# ------------------------------------------------------------------ collisioni dalle colonne del gioco ---
def column_rect(c, floor_y):
    """colonna del gioco [x, altezza_base, larghezza, spessore] -> rettangolo nel mondo [x0, y0, x1, y1]"""
    x, h0, w, hh = c
    return [x, floor_y - (h0 + hh), x + w, floor_y - h0]


def assign_columns(scene, groups, cols):
    """A quale oggetto appartiene ogni colonna di collisione: quello che la contiene e che ha la roccia disegnata li'."""
    out = {g["id"]: [] for g in groups}
    loose = []
    for c in cols:
        r = column_rect(c, scene.floor_y)
        cx = (r[0] + r[2]) / 2
        cands = [g for g in groups if g["bounds"][0] - 2 <= cx <= g["bounds"][2] + 2]
        if not cands:
            loose.append(c)
            continue
        if len(cands) > 1:
            def score(g):
                im, (gx0, gy0, _gx1, _gy1), gs = g["img"], g["bounds"], g["scale"]
                ix = int((cx - gx0) * gs)
                best = 0
                for dy in range(2, 30, 3):
                    iy = int((r[1] + dy - gy0) * gs)
                    if 0 <= ix < im.size[0] and 0 <= iy < im.size[1]:
                        best = max(best, im.getpixel((ix, iy))[3])
                return best
            cands.sort(key=score, reverse=True)
        out[cands[0]["id"]].append(c)
    return out, loose


def columns_to_shapes(cols, floor_y, bounds, gs, tag="solido", eps=2.0, name="collisione"):
    """Le colonne (rettangoli) di un oggetto diventano poligoni nelle coordinate della sua immagine."""
    if not cols:
        return []
    rects = [column_rect(c, floor_y) for c in cols]
    X0 = min(min(r[0] for r in rects), bounds[0])
    Y0 = min(min(r[1] for r in rects), bounds[1])
    X1 = max(max(r[2] for r in rects), bounds[2])
    Y1 = max(max(r[3] for r in rects), bounds[3])
    W, H = int(np.ceil((X1 - X0) * gs)) + 2, int(np.ceil((Y1 - Y0) * gs)) + 2
    mask = np.zeros((H, W), bool)
    for r in rects:
        a = int(round((r[0] - X0) * gs)), int(round((r[1] - Y0) * gs))
        b = int(round((r[2] - X0) * gs)), int(round((r[3] - Y0) * gs))
        mask[a[1]:max(a[1] + 1, b[1]), a[0]:max(a[0] + 1, b[0])] = True
    loops = [lp for lp in geo.trace(mask) if geo.poly_area(lp) > 4]
    loops.sort(key=lambda lp: -geo.poly_area(lp))
    shapes = []
    ox, oy = (X0 - bounds[0]) * gs, (Y0 - bounds[1]) * gs
    for k, lp in enumerate(loops):
        pts = geo.simplify(lp, eps * gs, True)
        pts = [[round(p[0] + ox, 1), round(p[1] + oy, 1)] for p in pts]
        shapes.append({"name": name if k == 0 else "%s %d" % (name, k + 1), "tag": tag, "closed": True,
                       "smooth": False, "note": "dal gioco (colonne di collisione)", "points": pts})
    return shapes


# ------------------------------------------------------------------ scrittura del pacchetto ---
def write_block(pkg_dir, bid, img, shapes, note=""):
    bdir = os.path.join(pkg_dir, "blocchi")
    os.makedirs(bdir, exist_ok=True)
    fn = "%s.png" % bid
    img.save(os.path.join(bdir, fn), optimize=False, compress_level=6)
    cj = None
    if shapes:
        cj = "%s.collisioni.json" % bid
        data = {"format": "kaiman-collisioni", "version": 2, "image": fn, "image_size": list(img.size),
                "units": "pixel dell'immagine originale, origine in alto a sinistra, x verso destra, y verso il basso",
                "saved": time.strftime("%Y-%m-%d %H:%M"), "shapes": []}
        for s in shapes:
            d = dict(s)
            d["type"] = "poligono" if s["closed"] else "linea"
            data["shapes"].append(d)
        json.dump(data, open(os.path.join(bdir, cj), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return {"id": bid, "file": "blocchi/" + fn, "size": list(img.size),
            "collisions_file": ("blocchi/" + cj) if cj else None, "note": note}


def instance(iid, bid, name, bounds, gs, z, layer, **kw):
    x0, y0, x1, y1 = bounds
    d = {"id": iid, "block": bid, "name": name, "x": round((x0 + x1) / 2, 2), "y": round((y0 + y1) / 2, 2),
         "scale_x": round(1.0 / gs, 4), "scale_y": round(1.0 / gs, 4), "rotation": 0.0, "flip_h": False,
         "flip_v": False, "z": z, "parallax": 1.0, "collide": True, "locked": False, "hidden": False, "note": "",
         "layer": layer}
    d.update(kw)
    d["orig"] = {k: d[k] for k in ("x", "y", "scale_x", "scale_y", "rotation", "flip_h", "flip_v")}
    return d


def marker(mid, typ, name, x, y, w=0, h=0, layer="segnaposto", **kw):
    d = {"id": mid, "type": typ, "name": name, "x": float(x), "y": float(y), "w": float(w), "h": float(h), "z": 1000,
         "locked": False, "note": "", "layer": layer}
    d.update(kw)
    d["orig"] = {"x": d["x"], "y": d["y"], "w": d["w"], "h": d["h"]}
    return d


def link(desc, *mods, relativo=False):
    """collegamento al codice: mods = (file, riga, pezzo, formule). relativo: i numeri sono misurati dall'oggetto
    che questo segue (conta solo lo spostamento proprio)"""
    d = {"descrizione": desc, "modifiche": [{"file": m[0], "riga": m[1], "pezzo": m[2], "formule": list(m[3])}
                                            for m in mods]}
    if relativo:
        d["relativo"] = True
    return d


def preview(levels_imgs, path, max_w=720):
    """anteprima del primo livello (lista di (immagine, bounds, z))"""
    items = levels_imgs
    if not items:
        return
    X0 = min(b[0] for _, b, _ in items)
    Y0 = min(b[1] for _, b, _ in items)
    X1 = max(b[2] for _, b, _ in items)
    Y1 = max(b[3] for _, b, _ in items)
    k = max_w / (X1 - X0)
    out = Image.new("RGBA", (max_w, max(1, int((Y1 - Y0) * k))), (14, 25, 21, 255))
    for im, b, _z in sorted(items, key=lambda t: t[2]):
        w, h = max(1, int((b[2] - b[0]) * k)), max(1, int((b[3] - b[1]) * k))
        out.alpha_composite(im.resize((w, h), Image.LANCZOS), (int((b[0] - X0) * k), int((b[1] - Y0) * k)))
    out.convert("RGB").save(path, quality=88)


def write_package(pkg_dir, name, levels, blocks, game_dir, description="", extra=None):
    os.makedirs(pkg_dir, exist_ok=True)
    data = {"format": FORMAT, "version": VERSION, "saved": time.strftime("%Y-%m-%d %H:%M"), "units": UNITS,
            "transform": TRANSFORM,
            "pacchetto": {"nome": name, "descrizione": description, "creato": time.strftime("%Y-%m-%d %H:%M"),
                          "gioco": {"cartella": game_dir}},
            "blocks": blocks, "levels": levels}
    if extra:
        data["pacchetto"].update(extra)
    fn = os.path.join(pkg_dir, "%s.livelli.json" % os.path.basename(pkg_dir.rstrip("\\/")))
    json.dump(data, open(fn, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return fn


def metti_da_parte(d):
    """sposta un pacchetto in pacchetti_copie/<nome>_<data> (accanto alla cartella dei pacchetti: l'editor non lo elenca).
    Restituisce la cartella della copia, None se non c'era niente da spostare."""
    d = os.path.abspath(d)
    if not os.path.isdir(d) or not os.listdir(d):
        return None
    base = os.path.join(os.path.dirname(os.path.dirname(d)), "pacchetti_copie")
    os.makedirs(base, exist_ok=True)
    dst = os.path.join(base, "%s_%s" % (os.path.basename(d), time.strftime("%Y%m%d_%H%M%S")))
    shutil.move(d, dst)
    return dst


def clean_dir(d):
    """svuota la cartella (senza toglierla: puo' essere aperta in Esplora risorse)"""
    os.makedirs(d, exist_ok=True)
    for n in os.listdir(d):
        p = os.path.join(d, n)
        if os.path.isdir(p):
            shutil.rmtree(p)
        else:
            os.remove(p)
