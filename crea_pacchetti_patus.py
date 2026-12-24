# -*- coding: utf-8 -*-
"""
Prepara i pacchetti di PATUS per l'Editor livelli, presi dal gioco vero.

    python crea_pacchetti_patus.py [--gioco CARTELLA_DEL_GIOCO] [--uscita CARTELLA] [--dump CARTELLA_GIA_ESPORTATA]
                                   [--solo superficie]          (non rifa' anche il bunker)

1. lancia il gioco (Godot, con APPDATA su una cartella di prova) con esporta_superficie.tscn (qui accanto: nel gioco non si
   aggiunge niente), che costruisce la superficie con la bassa marea e salva i pezzi del mondo;
2. unisce i pezzi in oggetti (scogli, grotte, palme, cancello...), ricava le collisioni dalle colonne del gioco e
   annota per ogni oggetto quale numero del codice cambia quando lo si sposta (per "Riporta nel gioco").

Pacchetti creati (in Strumenti_KAIMAN\\pacchetti):
    patus_superficie   il mare con scogli, grotte, geyser e la spiaggia oltre il cancello (base, pista, scrigno). Ricetta
                       rifatta il 24/12/2026: base dell'Unione, palme A e B, piante, citofoni, cancello a tre lastre
    patus_bunker       la stanza unica del bunker e la discesa: dal 23/12/2026 lo fa crea_pacchetto_bunker.py, chiamato da
                       qui alla fine (si puo' lanciare anche da solo; sostituisce patus_ascensore e le due stanze di prima)
"""
import argparse
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kaiman_pacchetti as kp  # noqa: E402
from PIL import Image  # noqa: E402

GAME_DEFAULT = r"C:\Users\39338\Desktop\QG\Giochi\Space Exploration\Space_Exploration_v14_9"
OUT_DEFAULT = os.path.join(HERE, "pacchetti")
FIN = "scripts/finale.gd"
SEC = "scripts/patus_secret.gd"
SCENA = os.path.join(HERE, "esporta_superficie.tscn").replace("\\", "/")


def tex(o):
    return o.get("texture", "").split("/")[-1]


def cx(o):
    return o["x"] + o["w"] / 2


class Builder:
    """Raccoglie gli oggetti di un livello: ogni oggetto = uno o piu' pezzi esportati dal gioco."""

    def __init__(self, scene, pkg_dir):
        self.sc = scene
        self.pkg = pkg_dir
        self.used = set()
        self.groups = []
        self.blocks = []
        self.insts = []
        self.markers = []
        self.clip_y = None

    def take(self, cond, many=False):
        ids = [i for i in self.sc.find(cond) if i not in self.used]
        if not ids:
            return []
        if not many:
            ids = ids[:1]
        self.used.update(ids)
        return ids

    def nearest(self, cond, x):
        ids = [i for i in self.sc.find(cond) if i not in self.used]
        if not ids:
            return []
        i = min(ids, key=lambda i: abs(cx(self.sc.objs[i]) - x))
        self.used.add(i)
        return [i]

    def group(self, gid, name, members, layer, collide_cols=False, tag="solido", z=None, scale=None, crop_bottom=None,
              **inst_kw):
        if not members:
            print("  (manca nel gioco: %s)" % name)
            return None
        img, bounds, gs = kp.composite(self.sc, members, scale)
        if self.clip_y is not None and bounds[3] > self.clip_y > bounds[1]:
            # sotto il fondo del livello non si vede niente (es. la sabbia oltre il cancello, alta 700 px)
            h = int(round((self.clip_y - bounds[1]) * gs))
            img = img.crop((0, 0, img.size[0], max(1, h)))
            bounds = [bounds[0], bounds[1], bounds[2], bounds[1] + img.size[1] / gs]
        if crop_bottom:
            h = int(crop_bottom * gs)
            if img.size[1] > h:
                img = img.crop((0, img.size[1] - h, img.size[0], img.size[1]))
                bounds = [bounds[0], bounds[3] - h / gs, bounds[2], bounds[3]]
        zz = z if z is not None else min(self.sc.objs[i]["z"] for i in members)
        g = {"id": gid, "name": name, "members": members, "img": img, "bounds": bounds, "scale": gs, "layer": layer,
             "collide_cols": collide_cols, "tag": tag, "z": zz, "order": min(members), "kw": inst_kw}
        self.groups.append(g)
        return g

    def build(self, collisions_extra=None):
        """scrive blocchi e istanze; assegna le colonne di collisione agli oggetti che le hanno"""
        cand = [g for g in self.groups if g["collide_cols"]]
        cols = self.sc.meta.get("solids", [])
        by, loose = kp.assign_columns(self.sc, cand, cols)
        if loose:
            print("  %d colonne di collisione senza oggetto (restano nel blocco 'collisioni_extra')" % len(loose))
        rank = {g["id"]: k for k, g in enumerate(sorted(self.groups, key=lambda g: (g["z"], g["order"])))}
        for g in self.groups:
            shapes = []
            if g["collide_cols"]:
                shapes = kp.columns_to_shapes(by.get(g["id"], []), self.sc.floor_y, g["bounds"], g["scale"], g["tag"],
                                              name=g["name"].lower())
            if collisions_extra and g["id"] in collisions_extra:
                shapes += collisions_extra[g["id"]](g)
            self.blocks.append(kp.write_block(self.pkg, g["id"], g["img"], shapes))
            kw = dict(g["kw"])
            self.insts.append(kp.instance(g["id"], g["id"], g["name"], g["bounds"], g["scale"], rank[g["id"]],
                                          g["layer"], **kw))
        return loose

    def preview_items(self):
        return [(g["img"], g["bounds"], (g["z"], g["order"])) for g in self.groups if g["layer"] != "acqua"]


def level(name, bounds, floor_y, insts, markers, layers, note=""):
    return {"name": name, "bounds": [round(v, 1) for v in bounds], "size": [round(bounds[2] - bounds[0]), round(bounds[3] - bounds[1])],
            "background": "#0b1411", "note": note, "floor_y": floor_y, "layers": layers, "instances": insts,
            "markers": markers}


LAYERS_SEA = [
    {"id": "sfondo", "name": "Sfondo (cielo e fondale)", "visible": True, "locked": True},
    {"id": "scenario", "name": "Scenario (palme, rive, cancelli)", "visible": True, "locked": False},
    {"id": "scogli", "name": "Scogli e grotte", "visible": True, "locked": False},
    {"id": "oggetti", "name": "Oggetti", "visible": True, "locked": False},
    {"id": "personaggi", "name": "Personaggi", "visible": True, "locked": False},
    {"id": "acqua", "name": "Acqua (bassa marea)", "visible": True, "locked": True},
    {"id": "segnaposto", "name": "Segnaposto", "visible": True, "locked": False},
]
ONLY_X = {"x": True, "y": False, "scala": False, "ruota": False, "specchia": False}
X_SCALE = {"x": True, "y": False, "scala": True, "ruota": False, "specchia": True}
FREE = {"x": True, "y": True, "scala": True, "ruota": True, "specchia": True}


# ====================================================================== superficie
def cielo_steso(sc, game, x0, x1, y0=-1760.0):
    """Il cielo dipinto (finale.SkyView) segue la telecamera ed e' largo poco piu' di uno schermo: per l'editor lo si stende su
    tutto il livello, una copia dritta e una specchiata, con il blu che si scurisce in alto come SKY_SHADER. Aggiunge un pezzo alla
    scena esportata e ne restituisce il numero."""
    s = 0.5
    im = Image.open(os.path.join(game, "assets", "fin", "patus_cielo.jpg")).convert("RGB")
    im = im.resize((int(im.size[0] * 0.5 * s), int(im.size[1] * 0.5 * s)), Image.LANCZOS)
    w, h = im.size
    bottom = 520.0
    W, H = int((x1 - x0) * s), int((bottom - y0) * s)
    top, high = (34, 116, 172), (13, 77, 148)          # top_col e high_col di SkyView
    col = Image.new("RGB", (1, H))
    for y in range(H):
        su = (H - h - y) / s
        k = min(max(su / 1500.0, 0.0), 1.0)
        col.putpixel((0, y), tuple(int(round(a + (b - a) * k)) for a, b in zip(top, high)))
    out = col.resize((W, H))
    fade = Image.new("L", (1, h))
    for y in range(h):
        t = min(max(y / h / 0.07, 0.0), 1.0)
        fade.putpixel((0, y), int(255 * t * t * (3 - 2 * t)))
    fade = fade.resize((w, h))
    x, flip = 0, False
    while x < W:
        out.paste(im.transpose(Image.FLIP_LEFT_RIGHT) if flip else im, (x, H - h), fade)
        x, flip = x + w, not flip
    i = max(sc.objs) + 1000
    o = {"i": i, "file": "", "scala": s, "classe": "CieloSteso", "nome_nodo": "", "tag": "", "z": -1, "x": x0, "y": y0, "w": W / s,
         "h": H / s, "pos": [x0, y0]}
    sc.objs[i] = o
    sc.meta["oggetti"].append(o)
    sc._img[i] = out.convert("RGBA")
    return i


def build_surface(dump, out, game):
    sc = kp.Scene(dump, "superficie")
    C = sc.consts
    fy = sc.floor_y
    pkg = os.path.join(out, "patus_superficie")
    copia = kp.metti_da_parte(pkg)
    if copia:
        print("  il pacchetto di prima e' in %s" % copia)
    os.makedirs(pkg, exist_ok=True)
    b = Builder(sc, pkg)
    b.clip_y = fy + 170
    W = float(C["WALL_X"])

    # ---- sfondo (bloccato): cielo con le nuvole e la costa lontana; fondale; acqua
    x_fine = max(o["x"] + o["w"] for o in sc.meta["oggetti"])
    cielo_steso(sc, game, -300.0, x_fine)
    b.take(lambda o: o["classe"] == "SkyView", many=True)          # quelli del gioco (seguono la telecamera): al loro posto quello steso
    b.group("cielo", "Cielo e mare lontano", b.take(lambda o: o["classe"] == "CieloSteso" or tex(o) == "beach_world.jpg", many=True),
            "sfondo", scale=0.5, locked=True, collide=False, vincoli=FREE,
            note="Nel gioco il cielo segue la telecamera: qui e' steso su tutto il livello solo per lo sfondo.")
    b.group("fondale", "Fondale", b.take(lambda o: o["z"] == 2 and (o["classe"] in ("SeabedView", "SeaweedView") or
                                                                    (o["classe"] == "ColorRect" and o["w"] > 5000)), many=True),
            "sfondo", scale=0.5, locked=True, collide=False, vincoli=FREE)
    b.group("piante", "Piante del fondale", b.take(lambda o: o["classe"] == "PlantBed"), "sfondo", scale=0.5, locked=True,
            collide=False, vincoli=FREE,
            note="Chiuse con la bassa marea, si aprono quando l'acqua le copre. Stanno in PLANT_GROUPS (finale.gd): per spostarle "
                 "chiedi a Claude.")
    b.group("acqua", "Acqua (bassa marea)", b.take(lambda o: o["tag"] == "sea"), "acqua", scale=0.5, locked=True,
            collide=False, vincoli=FREE,
            note="Livello dell'acqua con la bassa marea (W_LOW = %s px sopra il fondale). Con l'alta marea arriva a %s px."
                 % (C.get("W_LOW"), C.get("W_HIGH")))

    # ---- scogliere lontane (solo disegno)
    b.group("scogliera_lontana_1", "Scogliera lontana 1", b.nearest(lambda o: tex(o) == "rock_b.png", 120), "scenario",
            collide=False, vincoli=X_SCALE, ancora="basso",
            gioco=kp.link("_spr(\"rock_b.png\", 120.0, ...) in _beach", (FIN, '_spr("rock_b.png", 120.0', '120.0, floor_y + 150.0, 350.0, true', ["dx", "dyb", "s", "flip"])))
    b.group("scogliera_lontana_2", "Scogliera lontana 2", b.nearest(lambda o: tex(o) == "rock_a.png", 250), "scenario",
            collide=False, vincoli=X_SCALE, ancora="basso",
            gioco=kp.link("_spr(\"rock_a.png\", 250.0, ...) in _beach", (FIN, '_spr("rock_a.png", 250.0', '250.0, floor_y + 160.0, 400.0, false', ["dx", "dyb", "s", "flip"])))

    # ---- scogli pieni e grotte (ROCKS)
    rocks = C["ROCKS"]
    # (24/12/2026) quattro: lo scoglio basso dopo la grotta lunga non c'e' piu'
    names = {0: "Scoglio 1", 1: "Grotta lunga", 2: "Scoglio 2", 3: "Grotta piccola"}
    ids = {0: "scoglio_1", 1: "grotta_lunga", 2: "scoglio_2", 3: "grotta_media"}
    for k, r in enumerate(rocks):
        piece = "[%s, %s, %s, %s]" % tuple(_num(v) for v in r)
        if float(r[3]) > 0:
            t = "cave_long_v" if (r[1] - r[0]) > 1000 else "cave_mid_v"
            b.group(ids[k], names[k], b.take(lambda o, t=t: tex(o).startswith(t)), "scogli", collide_cols=True, vincoli=ONLY_X,
                    gioco=kp.link("ROCKS[%d] in finale.gd (grotta: x0, x1)" % k,
                                  (FIN, "const ROCKS :=", piece, ["dx", "dx", None, None])),
                    note="Grotta: le collisioni vengono da scripts/cave_data.gd e si spostano con lei.")
        else:
            b.group(ids[k], names[k], b.nearest(lambda o: tex(o) in ("rock_a.png", "rock_b.png"), (r[0] + r[1]) / 2),
                    "scogli", collide_cols=True, vincoli=X_SCALE, ancora="basso",
                    gioco=kp.link("ROCKS[%d] in finale.gd (scoglio: centro e cima)" % k,
                                  (FIN, "const ROCKS :=", piece, ["dx", "dx", "alto_scoglio", None])),
                    note="Scoglio pieno: nel gioco la base e' sotto il fondale, la grandezza dipende dalla cima. "
                         "Le collisioni il gioco le ricava dal disegno.")
    lx0, lx1 = float(C["LEDGE_X0"]), float(C["LEDGE_X1"])
    b.group("spiaggia_gabbiano", "Spiaggia delle mante", b.take(lambda o: o["classe"] == "LedgeView"), "scogli",
            collide_cols=True, vincoli=ONLY_X,
            gioco=kp.link("LEDGE_X0 e LEDGE_X1 in finale.gd", (FIN, "const LEDGE_X0 :=", _num(lx0), ["dx"]),
                          (FIN, "const LEDGE_X1 :=", _num(lx1), ["dx"])))
    b.group("riva", "Riva (salita di sabbia)", b.take(lambda o: o["classe"] in ("Polygon2D", "Line2D") and 8000 < o["x"] < W and o["w"] > 500, many=True),
            "scogli", collide_cols=True, vincoli={"x": False, "y": False, "scala": False, "ruota": False, "specchia": False},
            note="La salita e' scritta in _beach_h (finale.gd): per spostarla chiedi a Claude.")

    # ---- palme
    sh = float(C["SHIFT2"])
    palma = lambda o: tex(o) in ("palma_a.png", "palma_b.png")  # noqa: E731
    b.group("palma_riva", "Palma della riva", b.nearest(lambda o: palma(o) and o["z"] == 4, 9340 + sh), "scenario",
            collide=False, vincoli=X_SCALE, ancora="basso",
            gioco=kp.link("_palm(9340.0 + SHIFT2, ...) in _build_shore", (FIN, "_palm(9340.0 + SHIFT2", "9340.0 + SHIFT2, floor_y + 6.0 - BEACH_H, 330.0, false", ["dx", None, "s", "flip"])))
    palms = [[480.0, 300.0, False], [900.0, 270.0, True], [1500.0, 310.0, False], [1850.0, 260.0, True], [2760.0, 290.0, False],
             [5640.0, 280.0, True], [6230.0, 250.0, False], [8000.0, 300.0, True], [8740.0, 280.0, False], [9160.0, 300.0, True]]
    for k, (x, h, fl) in enumerate(palms):
        piece = "[%s, %s, %s]" % (_num(x), _num(h), "true" if fl else "false")
        b.group("palma_%d" % (k + 1), "Palma %d" % (k + 1), b.nearest(lambda o: palma(o) and o["z"] == 1, x),
                "scenario", collide=False, vincoli=X_SCALE, ancora="basso",
                gioco=kp.link("palma %d dell'elenco in _build_shore" % (k + 1), (FIN, "for pp in [[480.0", piece, ["dx", "s", "flip"])),
                note="La base la mette il gioco: sul fondale, o sulla sabbia se sta sulla spiaggia delle mante. Con l'alta marea si chiude.")
    tpx = float(C["TALL_PALM_X"])
    b.group("palma_altissima", "Palma altissima", b.take(lambda o: tex(o) == "palma_alta.png"), "scenario", collide=False,
            vincoli=ONLY_X, gioco=kp.link("TALL_PALM_X in finale.gd", (FIN, "const TALL_PALM_X :=", _num(tpx), ["dx"])))

    # ---- oggetti nel mare
    b.group("navicella", "Navicella ammarata", b.take(lambda o: o["tag"] == "sea_ship"), "oggetti", collide=False, vincoli=ONLY_X,
            gioco=kp.link("SHIP_X e la posizione del disegno in _beach", (FIN, "const SHIP_X :=", _num(C["SHIP_X"]), ["dx"]),
                          (FIN, "sea_ship.position = Vector2(1250", "1250, floor_y - 122.0", ["dx", None])))
    for gid, nm, tg, cn in (("salvagente", "Salvagente", "buoy_item", "BUOY_X"), ("pane", "Pane", "bread_item", "BREAD_X")):
        b.group(gid, nm, b.take(lambda o, tg=tg: o["tag"] == tg), "oggetti", collide=False, vincoli=ONLY_X,
                gioco=kp.link("%s in finale.gd" % cn, (FIN, "const %s :=" % cn, _num(C[cn]), ["dx"])),
                note="Galleggia: l'altezza la decide la marea.")
    parts = {p[0]: p for p in C["PARTS"]}
    pv = b.sc.find(lambda o: o["classe"] == "PartView")
    for pid, nm, follow in (("pz_giroscopio", "Pezzo: giroscopio", None), ("pz_antenna", "Pezzo: antenna", "grotta_lunga"),
                            ("pz_scheda", "Pezzo: scheda di navigazione", "grotta_lunga")):
        x = float(parts[pid][1])
        kw = {"segue": follow} if follow else {}
        b.group(pid, nm, b.nearest(lambda o: o["classe"] == "PartView", x), "oggetti", collide=False, vincoli=ONLY_X,
                gioco=kp.link("PARTS (%s) in finale.gd" % pid, (FIN, '["%s", %s' % (pid, _num(x)), _num(x), ["dx"])), **kw)
    ppx = float(C["PALM_PART_X"])
    b.group("pz_sensore", "Pezzo: sensore (fra le fronde)", b.nearest(lambda o: o["classe"] == "PartView", ppx), "oggetti",
            collide=False, vincoli=ONLY_X, segue="geyser_1",
            gioco=kp.link("PALM_PART_X in finale.gd", (FIN, "const PALM_PART_X :=", _num(ppx), ["dx"])),
            note="Ci si arriva sulla lastra del primo geyser: deve restare sopra di lui.")
    b.group("sasso", "Sasso normale", b.take(lambda o: o["tag"] == "rock"), "oggetti", collide=False, vincoli=ONLY_X,
            segue="grotta_media", gioco=kp.link("PEBBLE_X in finale.gd", (FIN, "const PEBBLE_X :=", _num(C["PEBBLE_X"]), ["dx"])),
            note="Sta sul tetto della grotta media: l'altezza la prende dal tetto.")
    geys = C["GEYSERS"]
    for k in range(len(geys)):
        x = float(geys[k])
        b.group("geyser_%d" % (k + 1), "Geyser %d%s" % (k + 1, " (con la lastra)" if k == int(C.get("PLATE_GEY", 0)) else ""),
                b.take(lambda o, k=k: o["tag"] == "geysers[%d]" % k), "oggetti", collide=False, vincoli=ONLY_X, crop_bottom=60,
                gioco=kp.link("GEYSERS[%d] in finale.gd" % k, (FIN, "const GEYSERS :=", "%s + SHIFT2" % _num(x - sh), ["dx"])))
    g = b.group("lastra", "Lastra di ferro", b.take(lambda o: o["tag"] == "plate"), "oggetti", collide=False, vincoli=ONLY_X,
                segue="geyser_1", note="Parte dal primo geyser: si sposta con lui.")
    if g:   # nell'esportazione la lastra poteva essere in volo: la si rimette ferma sul geyser
        h = g["bounds"][3] - g["bounds"][1]
        g["bounds"] = [g["bounds"][0], fy - h, g["bounds"][2], fy]
    b.group("botola", "Botola (missione segreta)", b.take(lambda o: o["tag"] == "trap_node"), "oggetti", collide=False,
            vincoli=ONLY_X, segue="grotta_lunga",
            gioco=kp.link("TRAP_X in patus_secret.gd", (SEC, "const TRAP_X :=", _num(C["TRAP_X"]), ["dx"])))
    frs = sorted(b.sc.find(lambda o: o["classe"] == "Node2D" and not o["tag"] and o["w"] < 120 and o["h"] < 120), key=lambda i: sc.objs[i]["x"])
    if len(frs) >= 2:
        b.used.update(frs[:2])
        b.group("frammento_4", "Frammento 4 (tetto della grotta lunga)", [frs[0]], "oggetti", collide=False, vincoli=ONLY_X,
                segue="grotta_lunga", gioco=kp.link("fx4 in _beach", (FIN, "var fx4 :=", "4150.0", ["dx"])))
        b.group("frammento_6", "Frammento 6 (fronde della palma)", [frs[1]], "oggetti", collide=False, vincoli=ONLY_X,
                segue="pz_sensore", gioco=kp.link("fx6 in _beach", (FIN, "var fx6 :=", "PALM_PART_X - 70.0", ["-dx"]), relativo=True))

    # ---- cancello e tutto quello che sta oltre (nel gioco dipende da WALL_X)
    b.group("campanello_fuori", "Citofono (fuori)", b.take(lambda o: tex(o) == "citofono_fuori.png"), "oggetti", collide=False,
            vincoli=ONLY_X, gioco=kp.link("BELL_X in finale.gd", (FIN, "const BELL_X :=", "%s + SHIFT2" % _num(float(C["BELL_X"]) - sh), ["dx"])),
            note="Appeso al muro del cancello: se sposti il cancello sposta anche lui.")
    b.group("cancello", "Cancello delle guardie (tre lastre)",
            b.take(lambda o: o["nome_nodo"] in ("GateWall", "GatePost") or o["tag"] == "cancello", many=True),
            "scenario", collide=False, vincoli=ONLY_X, z=3,
            gioco=kp.link("WALL_X in finale.gd", (FIN, "const WALL_X :=", "%s + SHIFT2" % _num(W - sh), ["dx"])),
            note="Spostando il cancello, nel gioco si sposta anche tutto quello che c'e' dopo (isola, guardie, ingresso della "
                 "base, pista, scrigno, secondo cancello). Il mare finisce comunque a SEA_END.")
    b.group("campanello_dentro", "Citofono (dentro)", b.take(lambda o: tex(o) == "citofono_dentro.png"), "oggetti", collide=False,
            vincoli=ONLY_X, segue="cancello",
            gioco=kp.link("BELL2_X in finale.gd", (FIN, "const BELL2_X :=", "%s + SHIFT2" % _num(float(C["BELL2_X"]) - sh), ["dx"])))
    b.group("spiaggia_cancello", "Isola fra i cancelli", b.take(lambda o: tex(o) == "base_isola.png", many=True), "scenario",
            collide=False, vincoli=ONLY_X, segue="cancello", note="Disegnata da _base_island (finale.gd) a partire da WALL_X.")
    b.group("secondo_cancello", "Secondo cancello (tre lastre)",
            b.take(lambda o: o["x"] > W + 1000 and (o["classe"] == "Cancello" or tex(o).startswith("base_gate_post")), many=True),
            "scenario", collide=False, vincoli=ONLY_X, segue="cancello", z=3,
            note="Nel gioco e' a WALL_X + PAD_EXT (sempre chiuso).")
    gd = sorted(b.sc.find(lambda o: o["classe"] == "TalkerScript"), key=lambda i: sc.objs[i]["x"])
    for k, i in enumerate(gd):
        b.used.add(i)
        b.group("guardia_%d" % (k + 1), "Guardia %d" % (k + 1), [i], "personaggi", collide=False, vincoli=ONLY_X, segue="cancello",
                note="Nel gioco sta a WALL_X + %d." % (285 + 60 * k))
    ex = W + 990.0
    b.group("ascensore", "Ingresso della base (ascensore)",
            b.take(lambda o: tex(o) == "base_ingresso.png" or o["tag"] in ("elev", "door_box") or
                   (o["classe"] == "Node2D" and abs(cx(o) - ex) < 40 and o["w"] > 120), many=True), "oggetti", collide=False, vincoli=ONLY_X,
            segue="cancello", gioco=kp.link("ascensore in _shore_pad (gx + 990)", (FIN, "_make_elevator(gx + 990.0", "gx + 990.0", ["dx"]), relativo=True))
    b.group("pista", "Pista d'atterraggio", b.take(lambda o: tex(o) == "base_pista.png"),
            "oggetti", collide=False, vincoli=ONLY_X, segue="cancello",
            gioco=kp.link("pista in _shore_pad (gx + 1380)", (FIN, "_rect(Rect2(gx + 1380.0", "gx + 1380.0", ["dx"]),
                          (FIN, "_rect(Rect2(gx + 1392.0", "gx + 1392.0", ["dx"]), relativo=True))
    for gid, nm, tx, cn in (("faro", "Faro della pista", "base_faro.png", "BASE_FARO_DX"), ("radar", "Radar della base", "base_radar.png", "BASE_RADAR_DX")):
        b.group(gid, nm, b.take(lambda o, tx=tx: tex(o) == tx), "scenario", collide=False, vincoli=ONLY_X, segue="cancello",
                gioco=kp.link("%s in finale.gd (dal cancello)" % cn, (FIN, "const %s :=" % cn, _num(C[cn]), ["dx"]), relativo=True))
    b.group("scrigno", "Scrigno sepolto", b.take(lambda o: o["tag"] == "mound"), "oggetti", collide=False, vincoli=ONLY_X,
            segue="cancello", gioco=kp.link("CHEST_X in patus_secret.gd", (SEC, "const CHEST_X :=", _num(C["CHEST_X"]), ["dx"]), relativo=True))
    if len(frs) >= 3:
        b.used.add(frs[2])
        b.group("frammento_7", "Frammento 7 (vicino allo scrigno)", [frs[2]], "oggetti", collide=False, vincoli=ONLY_X, segue="scrigno",
                gioco=kp.link("FRAG7_DX in patus_secret.gd", (SEC, "const FRAG7_DX :=", _num(C["FRAG7_DX"]), ["-dx"]), relativo=True))

    rest = [o for o in sc.meta["oggetti"] if o["i"] not in b.used]
    if rest:
        print("  pezzi non assegnati: %s" % ", ".join("%d %s %s" % (o["i"], o["classe"], tex(o)) for o in rest))
        b.group("altri_pezzi", "Altri pezzi", [o["i"] for o in rest], "scenario", collide=False, vincoli=FREE)

    loose = b.build()
    # ---- segnaposto
    mk = b.markers
    mk.append(kp.marker("partenza", "partenza", "Partenza (andata)", 1150.0, fy, gioco=kp.link("partenza in _beach", (FIN, "var sx := MID_X if mid", "1150.0", ["dx"]))))
    mk.append(kp.marker("checkpoint_meta", "punto di salvataggio", "Checkpoint a meta' (MID_X)", float(C["MID_X"]), fy - float(C["LEDGE_H"]),
                        segue="spiaggia_gabbiano", gioco=kp.link("MID_X in finale.gd", (FIN, "const MID_X :=", _num(C["MID_X"]), ["dx"]))))
    mk.append(kp.marker("bordo_sinistro", "limite", "Bordo sinistro (min_x)", 340.0, fy, gioco=kp.link("min_x in _beach", (FIN, "min_x = 340.0", "340.0", ["dx"]))))
    mk.append(kp.marker("limite_pesce", "limite", "Fin qui arriva il pesce (FISH_X)", float(C["FISH_X"]), fy,
                        gioco=kp.link("FISH_X in finale.gd", (FIN, "const FISH_X :=", _num(C["FISH_X"]), ["dx"]))))
    mk.append(kp.marker("fine_mare", "limite", "Fine del mare (SEA_END)", float(C["SEA_END"]), fy,
                        gioco=kp.link("SEA_END in finale.gd", (FIN, "const SEA_END :=", "%s + SHIFT2" % _num(float(C["SEA_END"]) - sh), ["dx"]))))
    mk.append(kp.marker("fine_cammino", "limite", "Fin qui si cammina (secondo cancello)", float(sc.meta["max_x"]), fy, segue="cancello"))
    mk.append(kp.marker("astronauta", "astronauta (scala)", "Astronauta (per la scala)", 1180.0, fy, h=float(C.get("HERO_H", 147.0)),
                        note="Grandezza dell'astronauta su Patus, per confronto."))
    mk.append(kp.marker("schermo", "inquadratura", "Inquadratura del gioco", 576.0 + 400, 324.0, w=1152, h=648,
                        note="Quanto si vede nel gioco (1152 x 648)."))
    allb = [g["bounds"] for g in b.groups if g["id"] not in ("cielo",)]
    bounds = [min(-300.0, min(v[0] for v in allb)), -1760.0, max(float(sc.meta["world_w"]) + 200, max(v[2] for v in allb)) + 50, fy + 170]
    note = ("Mare di Patus (andata) come lo costruisce _beach in finale.gd, con la bassa marea. Il fondale e' a y = %d. "
            "Gli oggetti con il collegamento al gioco si riportano nel codice con 'Riporta nel gioco'." % fy)
    lv = level("Superficie", bounds, fy, b.insts, mk, LAYERS_SEA, note)
    kp.preview(b.preview_items(), os.path.join(pkg, "anteprima.png"))
    fn = kp.write_package(pkg, "Patus - superficie", [lv], b.blocks, game,
                          "Il mare di Patus con scogli, grotte, geyser e la spiaggia oltre il cancello (base, pista, scrigno).",
                          {"ordine": 1, "livello_gioco": "Patus"})
    print("  -> %s (%d oggetti, %d segnaposto)" % (fn, len(b.insts), len(mk)))
    return loose


def _num(v):
    v = float(v)
    return "%.1f" % v if abs(v - round(v, 1)) < 1e-9 else repr(v)


def main():
    ap = argparse.ArgumentParser(description="Prepara i pacchetti di Patus per l'Editor livelli")
    ap.add_argument("--gioco", default=GAME_DEFAULT)
    ap.add_argument("--uscita", default=OUT_DEFAULT)
    ap.add_argument("--dump", default=None, help="cartella gia' esportata dal gioco (salta l'avvio di Godot)")
    ap.add_argument("--godot", default=kp.GODOT_DEFAULT)
    ap.add_argument("--solo", choices=["superficie"], default=None, help="rifa' solo la superficie, non il bunker")
    a = ap.parse_args()
    dump = a.dump
    if not dump:
        dump = os.path.join(tempfile.gettempdir(), "kaiman_esportazione_patus")
        kp.clean_dir(dump)
        kp.run_godot_export(a.gioco, dump, "", a.godot, scena=SCENA)
    os.makedirs(a.uscita, exist_ok=True)
    print("Superficie...")
    build_surface(dump, a.uscita, a.gioco)
    if a.solo:
        print("Fatto: %s" % a.uscita)
        return
    print("Bunker...")
    import crea_pacchetto_bunker          # qui e non in cima: quel file usa le funzioni di questo
    crea_pacchetto_bunker.crea(a.gioco, a.uscita, godot=a.godot)
    print("Fatto: %s" % a.uscita)


if __name__ == "__main__":
    main()
