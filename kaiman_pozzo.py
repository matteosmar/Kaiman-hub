# -*- coding: utf-8 -*-
"""
POZZO DELLA LAVA di Rubida (Space Exploration) nell'Editor livelli KAIMAN  (22/11/2026)

Il percorso del pozzo nel gioco e' un blocco di costanti in scripts/rubida.gd, fra le righe "# >>> POZZO" e
"# <<< POZZO": piattaforme (POZZO), pedana nascosta, cengia di meta', pedana delle rune, uscita, getti di fuoco,
macigni che rotolano e massi che cadono. Qui:
    leggi_gioco(cartella)         legge quel blocco (e le misure del pozzo) dal gioco
    testo_blocco(dati)            il blocco scritto come nel gioco (sempre nello stesso modo: niente differenze finte)
    genera(progetto, consts)      dati del blocco ricavati dagli oggetti dell'editor (chi ha la chiave "pozzo")
    controlla_salti(piattaforme)  salti impossibili con la fisica di Rubida (come originali/tools/pozzo_salti.py)
    blocco_pavimento(...)         immagine + collisioni di un pezzo di pavimento largo quanto si vuole (si ripete il
                                  disegno, non si stira): lo usa il campo "Larghezza" dell'editor
Ogni piattaforma nell'editor ha "pozzo": {"tipo": ..., parametri}. I pericoli sono attaccati alla loro cengia:
    "macigni": {"buco": "sinistra"|"destra", "T": s, "ph": s}   buco nella parete a quel capo, cadono dall'altro capo
    "massi": [{"dx": px dal bordo sinistro, "T": s, "ph": s}]    massi che si staccano dalla roccia di sopra
    "getto": {"lato": "sinistra"|"destra", "lungo": px, "ph": s} fuoco dalla parete, fascia da 55 a 25 px sopra la cengia
    trappola: "pedana" [a, b] e "frammento" (px dal capo destro); meta: "partenza"; molla: "pedana"; uscita: "porta"
    mobile: "dx" (corsa verso destra), "T", "ph"
"""
import json
import os
import re

from PIL import Image, ImageDraw

FILE = "scripts/rubida.gd"
START = "# >>> POZZO"
END = "# <<< POZZO"
ASSETS = "assets/rubida/pozzo/"
NOMI = ["PZ_MID_X", "MID_Y", "MID_LAVA", "POZZO", "TRAP_Y", "TRAP_X", "FRAG12_X", "SPRING_X", "SPRING_Y", "EXIT_DOOR_X",
        "EXIT_Y", "JETS", "ROLLERS", "PZ_ROCKS"]
MISURE = ["PZ_W", "PZ_H", "PZ_FLOOR", "PZ_WALL_L", "PZ_WALL_R", "PZ_SURF_LASTRA", "PZ_SURF_SCURA", "PZ_SURF_PAV",
          "POZZO_K", "SPRING_V"]
RIPETUTI = ("fondo", "pietra", "trappola", "meta", "molla", "uscita")          # pavimento ripetuto: larghezza libera
SCALATI = {"lastra": "lastra.png", "mobile": "lastra.png", "crollo": "lastra_scura.png"}
NOME_TIPO = {"fondo": "Fondo del pozzo", "pietra": "Cengia di pietra", "trappola": "Cengia della trappola",
             "meta": "Cengia di meta' (salvataggio)", "molla": "Pedana delle rune", "uscita": "Cengia dell'uscita",
             "lastra": "Lastra luminosa", "crollo": "Lastra che crolla", "mobile": "Lastra mobile"}
PREDEF = {"trappola": {"pedana": [130.0, 290.0], "frammento": 37.0}, "meta": {"partenza": 120.0},
          "molla": {"pedana": [15.0, 115.0]}, "uscita": {"porta": 90.0}, "mobile": {"dx": 200.0, "T": 4.0, "ph": 0.0}}
LAVA_SOTTO_META = 510.0


# ------------------------------------------------------------------ lettura e scrittura del blocco ---
def _senza_commento(riga):
    out, dentro = [], False
    for ch in riga:
        if ch == '"':
            dentro = not dentro
        if ch == "#" and not dentro:
            break
        out.append(ch)
    return "".join(out)


def leggi_costanti(testo, nomi):
    """valori delle costanti (numeri, testi, liste, dizionari) scritte come 'const NOME := ...' anche su piu' righe"""
    righe = testo.split("\n")
    out = {}
    i = 0
    while i < len(righe):
        m = re.match(r"\s*const\s+(\w+)\s*(?::\s*\w+\s*)?:?=\s*(.*)$", righe[i])
        if m and m.group(1) in nomi:
            val = _senza_commento(m.group(2))
            prof = val.count("[") + val.count("{") - val.count("]") - val.count("}")
            while prof > 0 and i + 1 < len(righe):
                i += 1
                pz = _senza_commento(righe[i])
                val += "\n" + pz
                prof += pz.count("[") + pz.count("{") - pz.count("]") - pz.count("}")
            js = re.sub(r",\s*([\]}])", r"\1", val.strip())
            try:
                out[m.group(1)] = json.loads(js)
            except ValueError:
                pass
        i += 1
    return out


def leggi_gioco(cartella):
    p = os.path.join(cartella, FILE)
    testo = open(p, encoding="utf-8").read()
    if START not in testo or END not in testo:
        raise RuntimeError("Nel gioco non trovo il blocco del pozzo (%s ... %s) in %s" % (START, END, FILE))
    a = testo.index(START)
    b = testo.index(END)
    dati = leggi_costanti(testo[a:b], NOMI)
    mis = leggi_costanti(testo, MISURE)
    return dati, mis, testo


def _n(v):
    v = float(v)
    r = round(v, 2)
    if abs(r - round(r)) < 1e-9:
        return "%.1f" % round(r)
    return ("%.2f" % r).rstrip("0")


def _val(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return _n(v)
    if isinstance(v, str):
        return '"%s"' % v
    if isinstance(v, list):
        return "[" + ", ".join(_val(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join('"%s": %s' % (k, _val(x)) for k, x in v.items()) + "}"
    return str(v)


def testo_blocco(d):
    """il blocco come va scritto nel gioco (dalla riga START alla riga END comprese)"""
    r = [START + " (da qui a \"<<< POZZO\" lo riscrive \"Riporta nel gioco\" dell'Editor livelli KAIMAN, pacchetto",
         "# rubida_pozzo; si puo' cambiare anche a mano: poi rifare il pacchetto con crea_pacchetto_pozzo.py)",
         "const PZ_MID_X := %s          # cengia di meta' (ripartenza)" % _n(d["PZ_MID_X"]),
         "const MID_Y := %s" % _n(d["MID_Y"]),
         "const MID_LAVA := %s          # ripartendo da meta', la lava riparte da qui" % _n(d["MID_LAVA"]),
         "const POZZO := ["]
    for p in d["POZZO"]:
        r.append("\t%s," % _val(p))
    r += ["]",
          "const TRAP_Y := %s             # cengia della trappola" % _n(d["TRAP_Y"]),
          "const TRAP_X := %s     # pedana nascosta (larga: si calpesta camminando)" % _val(d["TRAP_X"]),
          "const FRAG12_X := %s           # frammento 12, in fondo alla cengia della trappola" % _n(d["FRAG12_X"]),
          "const SPRING_X := %s   # pedana delle rune sulla cengia della molla" % _val(d["SPRING_X"]),
          "const SPRING_Y := %s" % _n(d["SPRING_Y"]),
          "const EXIT_DOOR_X := %s" % _n(d["EXIT_DOOR_X"]),
          "const EXIT_Y := %s             # cengia dell'uscita" % _n(d["EXIT_Y"]),
          "const JETS := %s" % _val(d["JETS"]),
          "const ROLLERS := %s" % _val(d["ROLLERS"]),
          "const PZ_ROCKS := %s" % _val(d["PZ_ROCKS"]),
          END]
    return "\n".join(r)


def sostituisci_blocco(testo, nuovo):
    a = testo.index(START)
    b = testo.index(END) + len(END)
    return testo[:a] + nuovo + testo[b:]


def blocco_attuale(testo):
    a = testo.index(START)
    b = testo.index(END) + len(END)
    return testo[a:b]


# ------------------------------------------------------------------ dagli oggetti dell'editor al gioco ---
def piattaforme(progetto, mis):
    """oggetti con la chiave "pozzo" -> piattaforme nel mondo del gioco, dal basso in alto"""
    blocks = {b["id"]: b for b in progetto.get("blocks", [])}
    wl, wr = float(mis.get("PZ_WALL_L", 110.0)), float(mis.get("PZ_WALL_R", 1042.0))
    out, probs = [], []
    for li, L in enumerate(progetto.get("levels", [])):
        for o in L.get("instances", []):
            pz = o.get("pozzo")
            b = blocks.get(o.get("block"))
            if not pz or not b:
                continue
            bw, bh = float(b["size"][0]), float(b["size"][1])
            s = abs(float(o.get("scale_x", 1.0)))
            sup = float(b.get("superficie", 0.0))
            x0 = float(o["x"]) - bw * s / 2.0
            x1 = x0 + bw * s
            y = float(o["y"]) - bh * s / 2.0 + sup * s
            nome = o.get("name", o["id"])
            if abs(float(o.get("rotation", 0.0) or 0.0)) > 0.01:
                probs.append("%s e' ruotato: nel gioco le piattaforme sono dritte (la rotazione non si riporta)" % nome)
            if pz.get("tipo") in RIPETUTI and abs(s - 1.0) > 1e-3:
                probs.append("%s e' ingrandito: per i pezzi di pavimento usa il campo Larghezza (conto la larghezza "
                             "ingrandita, ma il disegno nel gioco non cambia grandezza)" % nome)
            if x0 < wl - 1 or x1 > wr + 1:
                if pz.get("tipo") != "fondo":
                    probs.append("%s esce dalle pareti del pozzo: lo taglio alle pareti" % nome)
            x0, x1 = max(x0, wl), min(x1, wr)
            if x1 - x0 < 30:
                probs.append("%s e' troppo stretto o fuori dal pozzo: non lo metto" % nome)
                continue
            out.append({"x0": round(x0, 1), "x1": round(x1, 1), "y": round(y, 1), "tipo": pz.get("tipo", "pietra"),
                        "pz": pz, "nome": nome})
        break          # il pozzo e' il primo livello del pacchetto
    out.sort(key=lambda p: (-p["y"], p["x0"]))
    return out, probs


def genera(progetto, vecchi, mis):
    """dati del blocco del pozzo dagli oggetti dell'editor; vecchi = dati attuali del gioco (per cio' che manca)"""
    pl, probs = piattaforme(progetto, mis)
    wl, wr = float(mis.get("PZ_WALL_L", 110.0)), float(mis.get("PZ_WALL_R", 1042.0))
    d = {k: vecchi.get(k) for k in NOMI}
    d["POZZO"] = []
    d["JETS"], d["ROLLERS"], d["PZ_ROCKS"] = [], [], []
    soli = {}
    for p in pl:
        t = p["tipo"]
        row = [p["x0"], p["x1"], p["y"], t]
        if t == "mobile":
            ex = dict(PREDEF["mobile"])
            ex.update({k: float(p["pz"][k]) for k in ("dx", "T", "ph") if k in p["pz"]})
            row.append(ex)
        d["POZZO"].append(row)
        if t in ("trappola", "meta", "molla", "uscita"):
            soli.setdefault(t, []).append(p)
        pz = p["pz"]
        g = pz.get("getto")
        if g:
            lungo = float(g.get("lungo", 280.0))
            xa, xb = (wl, wl + lungo) if g.get("lato", "sinistra") == "sinistra" else (wr - lungo, wr)
            d["JETS"].append([xa, xb, p["y"] - 55.0, p["y"] - 25.0, float(g.get("ph", 0.0))])
        m = pz.get("macigni")
        if m:
            hole, edge = (p["x0"], p["x1"]) if m.get("buco", "sinistra") == "sinistra" else (p["x1"], p["x0"])
            d["ROLLERS"].append([p["y"], hole, edge, float(m.get("T", 3.4)), float(m.get("ph", 0.0))])
        for r in pz.get("massi", []) or []:
            x = p["x0"] + float(r.get("dx", 0.0))
            if x < p["x0"] or x > p["x1"]:
                probs.append("%s: un masso cade fuori dalla cengia (accorciata?): lo metto sul bordo" % p["nome"])
                x = min(max(x, p["x0"] + 20.0), p["x1"] - 20.0)
            d["PZ_ROCKS"].append([round(x, 1), p["y"], float(r.get("T", 3.0)), float(r.get("ph", 0.0))])
    for t, nome in (("trappola", "la cengia della trappola"), ("meta", "la cengia di meta'"), ("molla", "la pedana delle rune"),
                    ("uscita", "la cengia dell'uscita")):
        lst = soli.get(t, [])
        if not lst:
            probs.append("Manca %s: tengo i numeri di prima" % nome)
            continue
        if len(lst) > 1:
            probs.append("Ci sono %d copie del tipo '%s': nel gioco ne vale una sola (la piu' bassa)" % (len(lst), t))
        p = lst[0]
        pz = dict(PREDEF.get(t, {}))
        pz.update(p["pz"])
        if t == "trappola":
            a, b = [float(v) for v in pz["pedana"]]
            d["TRAP_Y"] = p["y"]
            d["TRAP_X"] = [round(min(p["x0"] + a, p["x1"] - 40), 1), round(min(p["x0"] + b, p["x1"] - 10), 1)]
            d["FRAG12_X"] = round(p["x1"] - float(pz["frammento"]), 1)
        elif t == "meta":
            d["PZ_MID_X"] = round(min(p["x0"] + float(pz["partenza"]), p["x1"] - 20), 1)
            d["MID_Y"] = p["y"]
            d["MID_LAVA"] = p["y"] + LAVA_SOTTO_META
        elif t == "molla":
            a, b = [float(v) for v in pz["pedana"]]
            d["SPRING_X"] = [round(p["x0"] + a, 1), round(min(p["x0"] + b, p["x1"]), 1)]
            d["SPRING_Y"] = p["y"]
        elif t == "uscita":
            d["EXIT_DOOR_X"] = round(min(p["x0"] + float(pz["porta"]), p["x1"] - 20), 1)
            d["EXIT_Y"] = p["y"]
    return d, pl, probs


def riassunto(d):
    return "%d piattaforme, %d getti, %d cengie di macigni, %d massi" % (len(d["POZZO"]), len(d["JETS"]),
                                                                       len(d["ROLLERS"]), len(d["PZ_ROCKS"]))


def differenze(vecchi, nuovi):
    """righe leggibili di cosa cambia (per la finestra "Riporta nel gioco")"""
    out = []
    va = [tuple(_val(x) for x in p) for p in vecchi.get("POZZO", [])]
    vb = [tuple(_val(x) for x in p) for p in nuovi.get("POZZO", [])]
    tolte = [p for p in va if p not in vb]
    nuove = [p for p in vb if p not in va]
    for p in tolte:
        out.append(("-", "[" + ", ".join(p) + "]"))
    for p in nuove:
        out.append(("+", "[" + ", ".join(p) + "]"))
    for k in NOMI:
        if k == "POZZO":
            continue
        if _val(vecchi.get(k)) != _val(nuovi.get(k)):
            out.append(("-", "%s := %s" % (k, _val(vecchi.get(k)))))
            out.append(("+", "%s := %s" % (k, _val(nuovi.get(k)))))
    return out


# ------------------------------------------------------------------ controllo dei salti (fisica di Rubida) ---
def controlla_salti(pozzo, mis):
    """per ogni piattaforma (dal basso in alto) si arriva dalla precedente? Restituisce le righe dei salti impossibili"""
    K = float(mis.get("POZZO_K", 0.7))
    H = 147.0 * K
    JH = 0.85 * H
    T = 0.5
    G = 2 * JH / T / T
    V = 2 * JH / T
    FALL = 1.3
    RUN = 400.0
    SPRING = float(mis.get("SPRING_V", 690.0))
    HW = 14.0

    def reach(a, b, v0):
        for side in (1, -1):
            x_edge = a[1] - 2 if side == 1 else a[0] + 2
            for back in range(0, 260, 10):
                xs = x_edge - side * back
                if not (a[0] <= xs <= a[1]):
                    continue
                for sp in (RUN, RUN * 0.75, RUN * 0.5, RUN * 0.25, 0.0):
                    x, y, vy, t = xs, a[2], -v0, 0.0
                    dt = 1 / 240
                    while t < 3.0:
                        vy += G * (FALL if vy > 0 else 1.0) * dt
                        x += side * sp * dt
                        py = y
                        y += vy * dt
                        t += dt
                        if vy > 0 and py <= b[2] <= y and b[0] - HW <= x <= b[1] + HW:
                            return True
                        if y > b[2] + 400:
                            break
        return False

    def pos(p):
        if p[3] == "mobile":
            dx = float(p[4].get("dx", 0.0)) if len(p) > 4 else 0.0
            return [p[:4], [p[0] + dx, p[1] + dx, p[2], p[3]], [p[0] + dx / 2, p[1] + dx / 2, p[2], p[3]]]
        return [p[:4]]
    bad = []
    for i in range(1, len(pozzo)):
        a, b = pozzo[i - 1], pozzo[i]
        v0 = SPRING if a[3] == "molla" else V
        ok = any(reach(aa, bb, v0) for aa in pos(a) for bb in pos(b))
        if not ok:
            bad.append("salto impossibile: da %s (y %s) a %s (y %s)" % (a[3], _n(a[2]), b[3], _n(b[2])))
    return bad


# ------------------------------------------------------------------ immagini dei pezzi ---
def _pav(cartella):
    return Image.open(os.path.join(cartella, ASSETS, "pavimento.png")).convert("RGBA")


def immagine_pavimento(cartella, tipo, larghezza, mis):
    """come lo disegna il gioco (_pz_piece): il pavimento si ripete in orizzontale; i piedi stanno a PZ_SURF_PAV px"""
    pav = _pav(cartella)
    sup = float(mis.get("PZ_SURF_PAV", 18.0))
    w = max(8, int(round(larghezza)))
    h = int(round((120.0 if tipo == "fondo" else 56.0) + sup - 6.0))
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for yy in range(0, h, pav.size[1]):
        for xx in range(0, w, pav.size[0]):
            im.alpha_composite(pav, (xx, yy))
    im = im.crop((0, 0, w, h))
    dr = ImageDraw.Draw(im, "RGBA")
    if tipo == "trappola":
        a, b = PREDEF["trappola"]["pedana"]
        b = min(b, w - 10)
        if b > a:
            dr.rectangle([a, sup - 6, b, sup - 1], fill=(140, 153, 158, 90))
    elif tipo == "molla":
        a, b = PREDEF["molla"]["pedana"]
        b = min(b, w)
        dr.rectangle([a, sup - 10, b, sup + 2], fill=(51, 56, 66, 255), outline=(13, 15, 20, 255), width=2)
        for i in range(4):
            x = a + 14 + i * (b - a - 28) / 3.0
            dr.rectangle([x - 6, sup - 7, x + 6, sup - 2], fill=(77, 242, 255, 200))
    elif tipo == "meta":
        dr.rectangle([PREDEF["meta"]["partenza"] - 3, sup - 34, PREDEF["meta"]["partenza"] + 3, sup - 4], fill=(123, 240, 168, 0))
    return im, sup


def collisione_piano(w, sup, tag="piattaforma", x0=0.0, x1=None):
    return {"name": "dove si cammina", "tag": tag, "closed": False, "smooth": False, "type": "linea",
            "note": "piattaforma del pozzo: ci si sale saltando da sotto",
            "points": [[round(x0, 1), round(sup, 1)], [round(w if x1 is None else x1, 1), round(sup, 1)]]}


def scrivi_blocco(cartella_pacchetto, bid, im, forme, extra):
    bdir = os.path.join(cartella_pacchetto, "blocchi")
    os.makedirs(bdir, exist_ok=True)
    fn = bid + ".png"
    im.save(os.path.join(bdir, fn))
    cj = None
    if forme:
        cj = bid + ".collisioni.json"
        data = {"format": "kaiman-collisioni", "version": 2, "image": fn, "image_size": list(im.size),
                "units": "pixel dell'immagine originale, origine in alto a sinistra, x verso destra, y verso il basso",
                "shapes": forme}
        json.dump(data, open(os.path.join(bdir, cj), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    d = {"id": bid, "file": "blocchi/" + fn, "size": list(im.size), "collisions_file": ("blocchi/" + cj) if cj else None}
    d.update(extra)
    return d


def vincoli(tipo):
    if tipo == "fondo":
        return {"x": False, "y": False, "scala": False, "ruota": False, "specchia": False}
    if tipo in RIPETUTI:
        return {"x": True, "y": True, "scala": False, "ruota": False, "specchia": False}
    return {"x": True, "y": True, "scala": True, "ruota": False, "specchia": False}


def nuovo_oggetto(tipo):
    """cosa riceve un pezzo messo dalla libreria"""
    pz = {"tipo": tipo}
    pz.update(PREDEF.get(tipo, {}))
    return {"layer": "piattaforme", "vincoli": vincoli(tipo), "pozzo": pz,
            "gioco": {"descrizione": "%s del pozzo: \"Riporta nel gioco\" riscrive tutto il percorso (POZZO in "
                                     "scripts/rubida.gd)" % NOME_TIPO.get(tipo, tipo), "modifiche": [], "pozzo": True}}


def blocco_pavimento(cartella_pacchetto, cartella_gioco, tipo, larghezza, mis=None):
    """pezzo di pavimento del tipo e della larghezza voluti (se c'e' gia' lo riusa); restituisce la voce del blocco"""
    if mis is None:
        mis = leggi_gioco(cartella_gioco)[1]
    w = int(round(larghezza))
    bid = "%s_%d" % (tipo, w)
    im, sup = immagine_pavimento(cartella_gioco, tipo, w, mis)
    forme = [collisione_piano(im.size[0], sup, "pavimento" if tipo == "fondo" else "piattaforma")]
    extra = {"note": "%s, larga %d px" % (NOME_TIPO.get(tipo, tipo), w), "superficie": sup,
             "larghezza": {"generatore": "kaiman_pozzo", "tipo": tipo, "min": 40, "max": 932,
                           "muri": [float(mis.get("PZ_WALL_L", 110.0)), float(mis.get("PZ_WALL_R", 1042.0))]},
             "nuovo": nuovo_oggetto(tipo)}
    p = os.path.join(cartella_pacchetto, "blocchi", bid + ".png")
    if os.path.exists(p):
        cj = os.path.join(cartella_pacchetto, "blocchi", bid + ".collisioni.json")
        d = {"id": bid, "file": "blocchi/%s.png" % bid, "size": list(Image.open(p).size),
             "collisions_file": ("blocchi/%s.collisioni.json" % bid) if os.path.exists(cj) else None}
        d.update(extra)
        return d
    return scrivi_blocco(cartella_pacchetto, bid, im, forme, extra)


def blocco_lastra(cartella_pacchetto, cartella_gioco, tipo, mis):
    """lastra luminosa / che crolla / mobile: nel gioco il disegno si ingrandisce con la larghezza (scala nell'editor)"""
    im = Image.open(os.path.join(cartella_gioco, ASSETS, SCALATI[tipo])).convert("RGBA")
    sup = float(mis.get("PZ_SURF_SCURA" if tipo == "crollo" else "PZ_SURF_LASTRA", 14.0 if tipo == "crollo" else 31.0))
    if tipo == "mobile":
        # frecce color ambra sotto la lastra: nell'editor si riconosce (nel gioco e' uguale alle altre)
        big = Image.new("RGBA", (im.size[0], im.size[1] + 22), (0, 0, 0, 0))
        big.alpha_composite(im, (0, 0))
        dr = ImageDraw.Draw(big)
        cy = im.size[1] + 10
        cx = big.size[0] / 2
        dr.line([cx - 50, cy, cx + 50, cy], fill=(245, 166, 35, 255), width=4)
        dr.polygon([(cx - 62, cy), (cx - 46, cy - 9), (cx - 46, cy + 9)], fill=(245, 166, 35, 255))
        dr.polygon([(cx + 62, cy), (cx + 46, cy - 9), (cx + 46, cy + 9)], fill=(245, 166, 35, 255))
        im = big
    forme = [collisione_piano(im.size[0], sup, "piattaforma", 4.0, im.size[0] - 4.0)]
    extra = {"note": NOME_TIPO[tipo] + (" (nel gioco si allarga con la scala)" if tipo != "mobile" else
                                        " (le frecce ci sono solo nell'editor; si allarga con la scala)"),
             "superficie": sup, "nuovo": nuovo_oggetto(tipo)}
    return scrivi_blocco(cartella_pacchetto, tipo, im, forme, extra)
