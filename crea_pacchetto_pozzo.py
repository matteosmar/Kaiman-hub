# -*- coding: utf-8 -*-
"""
Crea il pacchetto dell'Editor livelli per il POZZO DELLA LAVA di Rubida (Space Exploration), leggendo il blocco
"# >>> POZZO ... # <<< POZZO" di scripts/rubida.gd e le immagini di assets/rubida/pozzo/ (22/11/2026).

    python crea_pacchetto_pozzo.py [cartella del gioco]

ATTENZIONE: rifa' da capo pacchetti/rubida_pozzo (le modifiche non ancora riportate nel gioco si perdono).
Nel pacchetto:
  - muro di fondo e pareti (bloccati), piattaforme (strato "Piattaforme"), la porta dell'uscita (segue la sua cengia);
  - segnaposto bloccati che mostrano i pericoli (getti, macigni, massi, corsa della lastra mobile): seguono la loro cengia;
  - nella libreria anche pezzi di pavimento corti pronti (60-280 px) e lastre: si mettono nel livello con doppio clic;
  - "Riporta nel gioco" riscrive tutto il blocco del pozzo (kaiman_pozzo.py): spostamenti, pezzi nuovi, tolti, larghezze.
"""
import os
import sys

from PIL import Image

import kaiman_pacchetti as kp
import kaiman_pozzo as kz

HERE = os.path.dirname(os.path.abspath(__file__))
GAME_DEFAULT = r"C:\Users\39338\Desktop\QG\Giochi\Space Exploration\Space_Exploration_v14_9"
NOME = "rubida_pozzo"
LIBRERIA_PIETRA = [60, 100, 140, 200, 280]          # pezzi di pavimento corti pronti nella libreria
LAYERS = [{"id": "sfondo", "name": "Muro e pareti", "visible": True, "locked": True},
          {"id": "decorazioni", "name": "Porta", "visible": True, "locked": False},
          {"id": "piattaforme", "name": "Piattaforme", "visible": True, "locked": False},
          {"id": "segnaposto", "name": "Pericoli e segnaposto", "visible": True, "locked": False}]
FISSO = {"x": False, "y": False, "scala": False, "ruota": False, "specchia": False}


def tile(im, w, h, mod=None):
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for y in range(0, h, im.size[1]):
        for x in range(0, w, im.size[0]):
            out.alpha_composite(im, (x, y))
    if mod:
        r, g, b, a = out.split()
        r = r.point(lambda v: int(v * mod[0]))
        g = g.point(lambda v: int(v * mod[1]))
        b = b.point(lambda v: int(v * mod[2]))
        out = Image.merge("RGBA", (r, g, b, a))
    return out


def inst(iid, bid, name, x, y, s, z, layer, **kw):
    d = {"id": iid, "block": bid, "name": name, "x": round(x, 3), "y": round(y, 3), "scale_x": round(s, 6),
         "scale_y": round(s, 6), "rotation": 0.0, "flip_h": False, "flip_v": False, "z": z, "parallax": 1.0,
         "collide": True, "locked": False, "hidden": False, "note": "", "layer": layer}
    d.update(kw)
    d["orig"] = {k: d[k] for k in ("x", "y", "scale_x", "scale_y", "rotation", "flip_h", "flip_v")}
    return d


def zona(mid, name, x0, y0, x1, y1, segue, typ="nemico", note=""):
    return {"id": mid, "type": typ, "name": name, "x": round((x0 + x1) / 2, 1), "y": round((y0 + y1) / 2, 1),
            "w": round(abs(x1 - x0), 1), "h": round(abs(y1 - y0), 1), "z": 1000, "locked": True, "hidden": False,
            "note": note or "Solo per vedere il pericolo: si muove con la sua cengia e nel gioco lo ricalcola "
                            "\"Riporta nel gioco\". Per cambiarne tempi o posizione chiedi a Claude.",
            "layer": "segnaposto", "segue": segue}


def main():
    game = sys.argv[1] if len(sys.argv) > 1 else GAME_DEFAULT
    dati, mis, _ = kz.leggi_gioco(game)
    out = os.path.join(HERE, "pacchetti", NOME)
    kp.clean_dir(out)
    A = os.path.join(game, kz.ASSETS)
    W, H = int(mis.get("PZ_W", 1152)), int(mis.get("PZ_H", 2200))
    wl, wr = float(mis.get("PZ_WALL_L", 110)), float(mis.get("PZ_WALL_R", 1042))
    blocks, by_id, insts, markers, prev = [], {}, [], [], []

    def add_block(b):
        if b["id"] not in by_id:
            by_id[b["id"]] = b
            blocks.append(b)
        return by_id[b["id"]]

    # muro di fondo e pareti (come _lava_room: fondo.png ripetuto e scurito, colonne ai lati)
    muro = tile(Image.open(A + "fondo.png").convert("RGBA"), W, H, (0.75, 0.8, 0.85))
    b = add_block(kz.scrivi_blocco(out, "muro_di_fondo", muro, [], {"note": "Muro di fondo del pozzo (fondo.png ripetuto)"}))
    insts.append(inst("muro_di_fondo", b["id"], "Muro di fondo", W / 2, H / 2, 1.0, -20, "sfondo", locked=True,
                      vincoli=FISSO, collide=False))
    pw = int(W - wr)
    par = tile(Image.open(A + "colonna.png").convert("RGBA"), pw, H)
    forma = {"name": "parete", "tag": "parete", "closed": True, "smooth": False, "type": "poligono", "note": "parete del pozzo",
             "points": [[0, 0], [pw, 0], [pw, H], [0, H]]}
    b = add_block(kz.scrivi_blocco(out, "parete", par, [forma], {"note": "Parete del pozzo (colonna.png ripetuta)"}))
    insts.append(inst("parete_sinistra", "parete", "Parete sinistra", wl - pw / 2, H / 2, 1.0, -10, "sfondo", locked=True, vincoli=FISSO))
    insts.append(inst("parete_destra", "parete", "Parete destra", wr + pw / 2, H / 2, 1.0, -10, "sfondo", locked=True, vincoli=FISSO))
    prev += [(muro, [0, 0, W, H], -20), (par, [wl - pw, 0, wl, H], -10), (par, [wr, 0, wr + pw, H], -10)]

    # piattaforme
    usati_j, usati_r, usati_m = set(), set(), set()
    uscita_id = None
    for i, p in enumerate(dati["POZZO"]):
        x0, x1, y, t = float(p[0]), float(p[1]), float(p[2]), p[3]
        pz = {"tipo": t}
        if t in kz.RIPETUTI:
            width = W if t == "fondo" else x1 - x0
            b = add_block(kz.blocco_pavimento(out, game, t, width, mis))
            sup = float(b["superficie"])
            bw, bh = b["size"]
            cx = W / 2 if t == "fondo" else x0 + bw / 2
            cy = y - sup + bh / 2
            s = 1.0
        else:
            b = add_block(kz.blocco_lastra(out, game, t, mis))
            sup = float(b["superficie"])
            bw, bh = b["size"]
            s = (x1 - x0) / bw
            cx = (x0 + x1) / 2
            cy = y - sup * s + bh * s / 2
        if t == "trappola":
            pz["pedana"] = [dati["TRAP_X"][0] - x0, dati["TRAP_X"][1] - x0]
            pz["frammento"] = x1 - dati["FRAG12_X"]
        elif t == "meta":
            pz["partenza"] = dati["PZ_MID_X"] - x0
        elif t == "molla":
            pz["pedana"] = [dati["SPRING_X"][0] - x0, dati["SPRING_X"][1] - x0]
        elif t == "uscita":
            pz["porta"] = dati["EXIT_DOOR_X"] - x0
        elif t == "mobile":
            pz.update(p[4] if len(p) > 4 else kz.PREDEF["mobile"])
        iid = "p%02d_%s" % (i, t)
        for k, j in enumerate(dati["JETS"]):
            if k not in usati_j and abs(float(j[3]) - (y - 25.0)) < 1.0 and float(j[0]) < x1 and float(j[1]) > x0:
                lato = "sinistra" if float(j[0]) <= wl + 1 else "destra"
                pz["getto"] = {"lato": lato, "lungo": float(j[1]) - float(j[0]), "ph": float(j[4])}
                usati_j.add(k)
                markers.append(zona("getto_%d" % k, "Getto di fuoco", float(j[0]), float(j[2]) - 5, float(j[1]), float(j[3]) + 5, iid))
        for k, r in enumerate(dati["ROLLERS"]):
            if k not in usati_r and abs(float(r[0]) - y) < 1.0 and float(r[1]) in (x0, x1):
                pz["macigni"] = {"buco": "sinistra" if float(r[1]) == x0 else "destra", "T": float(r[3]), "ph": float(r[4])}
                usati_r.add(k)
                markers.append(zona("macigni_%d" % k, "Macigni che rotolano (ogni %g s)" % float(r[3]), x0, y - 62, x1, y, iid))
        for k, r in enumerate(dati["PZ_ROCKS"]):
            if k not in usati_m and abs(float(r[1]) - y) < 1.0 and x0 <= float(r[0]) <= x1:
                pz.setdefault("massi", []).append({"dx": float(r[0]) - x0, "T": float(r[2]), "ph": float(r[3])})
                usati_m.add(k)
                markers.append(zona("masso_%d" % k, "Masso %d (ogni %g s)" % (k + 1, float(r[2])), float(r[0]) - 32, y - 280, float(r[0]) + 32, y, iid))
        if t == "mobile":
            markers.append(zona("corsa_%d" % i, "Corsa della lastra mobile", x0, y - 6, x1 + float(pz["dx"]), y + 14, iid, "zona"))
        if t == "meta":
            markers.append(zona("salvataggio", "Ripartenza dopo la cengia di meta'", dati["PZ_MID_X"] - 4, y - 100, dati["PZ_MID_X"] + 4, y,
                                iid, "punto di salvataggio"))
        name = "%02d  %s" % (i, kz.NOME_TIPO.get(t, t))
        it = inst(iid, b["id"], name, cx, cy, s, i, "piattaforme", vincoli=kz.vincoli(t), pozzo=pz,
                  gioco=kz.nuovo_oggetto(t)["gioco"], note="")
        it["orig"]["block"] = b["id"]          # "Torna com'era" rimette anche la larghezza
        if t == "fondo":
            it["locked"] = True
        insts.append(it)
        if t == "uscita":
            uscita_id = iid
        im = Image.open(os.path.join(out, b["file"])).convert("RGBA")
        prev.append((im, [cx - bw * s / 2, cy - bh * s / 2, cx + bw * s / 2, cy + bh * s / 2], i))
    persi = (len(dati["JETS"]) - len(usati_j), len(dati["ROLLERS"]) - len(usati_r), len(dati["PZ_ROCKS"]) - len(usati_m))
    if any(persi):
        raise RuntimeError("Pericoli non attaccati a nessuna cengia (getti, macigni, massi): %s" % (persi,))

    # porta dell'uscita (segue la sua cengia; nel gioco la mette EXIT_DOOR_X)
    porta = Image.open(A + "porta.png").convert("RGBA")
    b = add_block(kz.scrivi_blocco(out, "porta", porta, [], {"note": "Arco dell'uscita (porta.png)"}))
    ks = 0.55
    px0, py0 = dati["EXIT_DOOR_X"] - 60.0, dati["EXIT_Y"] - porta.size[1] * ks
    insts.append(inst("porta", "porta", "Porta dell'uscita", px0 + porta.size[0] * ks / 2, py0 + porta.size[1] * ks / 2, ks, -1,
                      "decorazioni", locked=True, vincoli=FISSO, collide=False, segue=uscita_id,
                      note="Segue la cengia dell'uscita: nel gioco sta a EXIT_DOOR_X."))
    prev.append((porta, [px0, py0, px0 + porta.size[0] * ks, py0 + porta.size[1] * ks], -1))
    markers.append(zona("partenza", "Partenza (dal fondo)", 226, float(mis.get("PZ_FLOOR", 2100)) - 100, 234,
                        float(mis.get("PZ_FLOOR", 2100)), "p00_fondo", "partenza", "Dove si parte entrando nel pozzo (x 230)."))

    # libreria: pezzi di pavimento corti e lastre (anche se nel livello non ci sono)
    for w in LIBRERIA_PIETRA:
        add_block(kz.blocco_pavimento(out, game, "pietra", w, mis))
    for t in ("lastra", "crollo", "mobile"):
        add_block(kz.blocco_lastra(out, game, t, mis))

    level = {"name": "Pozzo della lava", "bounds": [0, 0, W, H], "size": [W, H], "background": "#0b1411",
             "note": "Pozzo della lava di Rubida (rubida._lava_room). Si sale dal fondo all'uscita in alto a sinistra. "
                     "Piattaforme: si spostano; le lastre si allargano con la Scala, i pezzi di pavimento con la Larghezza. "
                     "Pezzi nuovi dalla libreria (doppio clic). \"Riporta nel gioco\" riscrive tutto il percorso e controlla i salti.",
             "floor_y": float(mis.get("PZ_FLOOR", 2100)), "layers": LAYERS, "instances": insts, "markers": markers}
    fn = kp.write_package(out, "Rubida - pozzo della lava", [level], blocks, game,
                          "Il pozzo della lava (salita con la lava che sale): piattaforme, pericoli, pezzi di pavimento corti.",
                          extra={"ordine": 10, "livello_gioco": "Rubida",
                                 "gioco": {"cartella": game, "rigenera": {"generatore": "kaiman_pozzo", "file": kz.FILE}}})
    kp.preview(prev, os.path.join(out, "anteprima.png"), 360)
    # controllo: dal pacchetto si deve riottenere esattamente il blocco del gioco
    import json
    proj = json.load(open(fn, encoding="utf-8"))
    nuovi, _pl, probs = kz.genera(proj, dati, mis)
    uguale = kz.testo_blocco(nuovi) == kz.testo_blocco(dati)
    print("Pacchetto: %s\n%d oggetti, %d segnaposto, %d immagini; dal pacchetto si riottiene il gioco: %s%s" %
          (fn, len(insts), len(markers), len(blocks), "SI" if uguale else "NO",
           ("\n  " + "\n  ".join(probs)) if probs else ""))
    if not uguale:
        for seg, r in kz.differenze(dati, nuovi):
            print("   ", seg, r)
        sys.exit(1)


if __name__ == "__main__":
    main()
