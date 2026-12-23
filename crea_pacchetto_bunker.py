# -*- coding: utf-8 -*-
"""
Prepara il pacchetto del BUNKER DI PATUS per l'Editor livelli: la stanza unica del 23/12/2026 (una striscia di 2400 px con
ascensore, laboratorio e sala comando) e la discesa dell'ascensore.

    python crea_pacchetto_bunker.py [--gioco CARTELLA] [--uscita CARTELLA] [--dump CARTELLA_GIA_ESPORTATA]

1. lancia il gioco in sola lettura (Godot, APPDATA di prova) con esporta_bunker.tscn, che sta in questa cartella: nel gioco
   non si aggiunge niente;
2. ne fa pacchetti/patus_bunker, con due mappe (menu Livello):
     "Bunker"    si spostano addestratore, capo scienziato e i due limiti dove si ferma l'astronauta; stanza e ascensore sono
                 dipinti insieme, quindi sono bloccati;
     "Discesa"   solo da guardare: il terreno, l'edificio e il pozzo fino alla stanza.
Il pacchetto che c'era non si cancella: va in pacchetti_copie/<nome>_<data>.
"""
import argparse
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kaiman_pacchetti as kp  # noqa: E402
from crea_pacchetti_patus import FIN, GAME_DEFAULT, ONLY_X, OUT_DEFAULT, Builder, _num, level, tex  # noqa: E402

NOME = "patus_bunker"
SCENA = os.path.join(HERE, "esporta_bunker.tscn")
IN_STRIP = "func _bk_strip("          # le righe dei limiti si cercano solo dentro a questa funzione
FISSO = {"x": False, "y": False, "scala": False, "ruota": False, "specchia": False}
LAYERS = [
    {"id": "sfondo", "name": "Stanza e ascensore (dipinti)", "visible": True, "locked": True},
    {"id": "personaggi", "name": "Personaggi", "visible": True, "locked": False},
    {"id": "segnaposto", "name": "Segnaposto", "visible": True, "locked": False},
]


def pavimento(fy, x0, x1):
    def f(g):
        gx0, gy0, k = g["bounds"][0], g["bounds"][1], g["scale"]
        return [{"name": "pavimento", "tag": "pavimento", "closed": False, "smooth": False,
                 "note": "Nel gioco: \"passo\" = %g in assets/fin/bunker/bunker.json, si cammina da x %g a %g." % (fy, x0, x1),
                 "points": [[(x0 - gx0) * k, (fy - gy0) * k], [(x1 - gx0) * k, (fy - gy0) * k]]}]
    return f


def mappa_bunker(dump, pkg):
    sc = kp.Scene(dump, "bunker")
    C, fy = sc.consts, sc.floor_y
    W, x0, x1, ex = (float(sc.meta[k]) for k in ("world_w", "min_x", "max_x", "elev_x"))
    b = Builder(sc, pkg)
    b.group("bun_stanza", "Stanza del bunker", b.take(lambda o: tex(o) == "striscia.jpg" and o["w"] > 2000), "sfondo",
            locked=True, vincoli=FISSO,
            note="Un disegno solo (assets/fin/bunker/striscia.jpg, 2400 x 648 nel gioco): per cambiarlo va ridipinto.")
    b.group("bun_ascensore", "Ascensore", b.take(lambda o: o["tag"] in ("elev", "base_door_spr", "door_box")
                                                 or o["classe"] == "Line2D", many=True), "sfondo", z=1,
            locked=True, collide=False, vincoli=FISSO,
            note="Cabina e cancello stanno nel vano dipinto nella stanza (\"ex\" = %g in bunker.json): non si spostano da soli." % ex)
    for gid, nm, tipo, cn in (("bun_scienziato", "Capo scienziato", "scientist", "BK_SCI_X"),
                              ("bun_addestratore", "Addestratore", "trainer", "BK_TRAINER_X")):
        b.group(gid, nm, b.take(lambda o, tipo=tipo: o.get("kind") == tipo), "personaggi", collide=False, vincoli=ONLY_X,
                gioco=kp.link("%s in finale.gd" % cn, (FIN, "const %s :=" % cn, _num(C[cn]), ["dx"])),
                note="Il tasto E per parlargli si sposta con lui."
                     + (" C'e' solo nella seconda visita al bunker." if tipo == "scientist" else ""))
    resto = [o["i"] for o in sc.meta["oggetti"] if o["i"] not in b.used]
    if resto:
        raise RuntimeError("Pezzi del bunker non riconosciuti: %s" % resto)
    b.build(collisions_extra={"bun_stanza": pavimento(fy, x0, x1)})
    sinistra = kp.link("min_x in _bk_strip (finale.gd)", (FIN, "min_x = 70.0", _num(x0), ["dx"]))
    destra = kp.link("max_x in _bk_strip (finale.gd)", (FIN, "max_x = world_w - 90.0", _num(W - x1), ["-dx"]))
    for k in (sinistra, destra):
        k["modifiche"][0]["funzione"] = IN_STRIP
    mk = [kp.marker("bun_schermo", "inquadratura", "Schermo del gioco all'arrivo", 576, 324, 1152, 648,
                    note="La telecamera segue l'astronauta per tutta la stanza."),
          kp.marker("bun_astronauta", "astronauta (scala)", "Astronauta (per la scala)", ex + 130, fy, h=147 * 0.95 / 0.62,
                    note="Dove si ferma appena uscito dalla cabina: ascensore + 130 px."),
          kp.marker("bun_limite_sinistro", "limite", "Fin qui si cammina a sinistra (min_x)", x0, fy, vincoli=ONLY_X, gioco=sinistra),
          kp.marker("bun_limite_destro", "limite", "Fin qui si cammina a destra (max_x)", x1, fy, vincoli=ONLY_X, gioco=destra)]
    lv = level("Bunker", [-40, -40, W + 40, 688], fy, b.insts, mk, LAYERS,
               "La stanza unica del bunker (finale._bk_strip, bunker_art.gd): a sinistra l'ascensore, poi il laboratorio e la sala "
               "comando. Pavimento a y = %g." % fy)
    return lv, b


def mappa_discesa(dump, pkg):
    sc = kp.Scene(dump, "discesa")
    b = Builder(sc, pkg)
    cab = b.take(lambda o: tex(o) == "cabina.png")
    y = sc.objs[cab[0]]["pos"][1]
    b.group("dis_cabina", "Cabina (a meta' strada)", cab + b.take(lambda o: o["classe"] == "Line2D", many=True), "sfondo",
            z=1, locked=True, collide=False, vincoli=FISSO, note="Nel gioco scende in 9 secondi (BkArt.Ride).")
    b.take(lambda o: not tex(o) and o["classe"] == "Sprite2D")          # la luce della cabina: in un ritaglio non rende
    b.group("dis_davanti", "Edificio, trave e cancello", b.take(lambda o: o["z"] >= 7, many=True), "sfondo", z=8, locked=True,
            collide=False, vincoli=FISSO)
    b.group("dis_terreno", "Terreno, pozzo e stanza", b.take(lambda o: o["z"] == 0, many=True), "sfondo", scale=0.5, locked=True,
            collide=False, vincoli=FISSO, note="assets/fin/bunker/sezione.jpg e striscia.jpg, con il buio in profondita'.")
    b.build()
    sez = next(o for o in sc.meta["oggetti"] if tex(o) == "sezione.jpg")
    ex, cima = float(sc.meta["elev_x"]), min(o["y"] for o in sc.meta["oggetti"] if o["classe"] == "Line2D")
    x0, x1 = min(sez["x"], 0.0), max(sez["x"] + sez["w"], 2400.0)
    mk = [kp.marker("dis_partenza", "inquadratura", "Inquadratura alla partenza", ex, cima - 25, 1152 / 0.8, 648 / 0.8, locked=True),
          kp.marker("dis_arrivo", "inquadratura", "Inquadratura all'arrivo (qui si comincia a giocare)", 576, 324, 1152, 648, locked=True)]
    lv = level("Discesa (solo da guardare)", [x0 - 40, sez["y"] - 40, x1 + 40, sez["y"] + sez["h"] + 40], sc.floor_y, b.insts, mk, [LAYERS[0], LAYERS[2]],
               "La discesa dell'ascensore: l'ultima inquadratura e' la stanza in cui si gioca, senza stacchi. Qui e' tutto "
               "bloccato (cabina ferma a y %.0f): per cambiarla chiedi a Claude." % y)
    return lv, b


def crea(gioco=GAME_DEFAULT, uscita=OUT_DEFAULT, dump=None, godot=kp.GODOT_DEFAULT):
    if not dump:
        dump = os.path.join(tempfile.gettempdir(), "kaiman_esportazione_bunker")
        kp.clean_dir(dump)
        kp.run_godot_export(gioco, dump, "", godot, scena=SCENA)
    pkg = os.path.join(uscita, NOME)
    copia = kp.metti_da_parte(pkg)
    if copia:
        print("  il pacchetto di prima e' in %s" % copia)
    os.makedirs(pkg, exist_ok=True)
    lv1, b1 = mappa_bunker(dump, pkg)
    lv2, b2 = mappa_discesa(dump, pkg)
    kp.preview(b1.preview_items(), os.path.join(pkg, "anteprima.png"))
    fn = kp.write_package(pkg, "Patus - bunker", [lv1, lv2], b1.blocks + b2.blocks, gioco,
                          "La stanza unica del bunker (ascensore, laboratorio, sala comando) e, nel menu Livello, la discesa.",
                          {"ordine": 2, "livello_gioco": "Patus"})
    print("  -> %s (%d oggetti, %d segnaposto)" % (fn, len(b1.insts) + len(b2.insts), len(lv1["markers"]) + len(lv2["markers"])))
    return fn


def main():
    ap = argparse.ArgumentParser(description="Prepara il pacchetto del bunker di Patus per l'Editor livelli")
    ap.add_argument("--gioco", default=GAME_DEFAULT)
    ap.add_argument("--uscita", default=OUT_DEFAULT)
    ap.add_argument("--dump", default=None, help="cartella gia' esportata dal gioco (salta l'avvio di Godot)")
    ap.add_argument("--godot", default=kp.GODOT_DEFAULT)
    a = ap.parse_args()
    crea(a.gioco, a.uscita, a.dump, a.godot)


if __name__ == "__main__":
    main()
