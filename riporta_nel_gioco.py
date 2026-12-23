# -*- coding: utf-8 -*-
"""
RIPORTA NEL GIOCO: porta nel codice del gioco gli spostamenti fatti nell'Editor livelli.

Ogni oggetto di un pacchetto puo' avere un collegamento "gioco": la riga del codice che lo mette al suo posto e il
pezzo di testo con i numeri (es. riga "const SHIP_X :=", pezzo "1250.0", formule ["dx"]). Qui si calcola di quanto
e' stato spostato / ingrandito / specchiato rispetto a com'era quando e' stato creato il pacchetto ("orig") e si
cambiano quei numeri. Prima di scrivere si fa una copia di sicurezza dei file del gioco nella cartella del pacchetto.

Formule (una per numero del pezzo, in ordine; null = non si tocca):
    dx / -dx            + / - spostamento orizzontale (centro dell'oggetto)
    dy / -dy            + / - spostamento verticale (centro)
    dyb / -dyb          + / - spostamento verticale del bordo di sotto
    s                   moltiplicato per l'ingrandimento
    alto_scoglio        cima di uno scoglio di Patus: (v + 110) * s - 110
    flip                true/false: si inverte se l'oggetto e' stato specchiato
Collegamento "relativo": i numeri sono misurati dall'oggetto che segue ("segue"): conta solo lo spostamento proprio.

Una modifica puo' avere "funzione" ("func _bk_strip("): la riga si cerca solo dentro a quella funzione (23/12/2026).

Livelli che si riscrivono interi (dal 22/11/2026, il pozzo della lava): il pacchetto ha
"pacchetto.gioco.rigenera" = {"generatore": "<modulo>", "file": "<file del gioco>"}. Gli oggetti con la chiave "pozzo"
non si riportano uno per uno: il modulo (kaiman_pozzo.py) riscrive tutto il blocco del livello dagli oggetti dell'editor
(cosi' valgono anche pezzi nuovi, tolti e accorciati) e controlla che ogni salto si possa fare.

Uso da riga di comando:  python riporta_nel_gioco.py <pacchetto.livelli.json> [--applica]
"""
import importlib
import json
import os
import re
import shutil
import sys
import time

TOKEN = re.compile(r"(?<![\w.])(-?\d+(?:\.\d+)?|true|false)(?![\w.])")
USE = {"dx": "x", "-dx": "x", "dy": "y", "-dy": "y", "dyb": "y", "-dyb": "y", "s": "s", "alto_scoglio": "s",
       "flip": "flip"}


_RIGA_CACHE = {}


def _line_ok(riga, line):
    """la riga del codice e' quella cercata? I numeri dentro 'riga' valgono come "un numero qualsiasi" (dopo il primo
    'Riporta nel gioco' i numeri cambiano, la riga resta la stessa)"""
    rx = _RIGA_CACHE.get(riga)
    if rx is None:
        parts, last = [], 0
        for m in TOKEN.finditer(riga):
            parts.append(re.escape(riga[last:m.start()]))
            parts.append(r"(?:-?\d+(?:\.\d+)?|true|false)")
            last = m.end()
        parts.append(re.escape(riga[last:]))
        rx = _RIGA_CACHE[riga] = re.compile("".join(parts))
    return rx.search(line) is not None


def _trova(lines, riga, pezzo, funzione=None):
    """numeri delle righe con quel testo e quel pezzo. funzione ("func _bk_strip("): si guarda solo dentro a quella funzione,
    per le righe che si somigliano in piu' punti del codice (es. "min_x = 70.0")"""
    a, b = 0, len(lines)
    if funzione:
        a = next((k for k, ln in enumerate(lines) if ln.startswith(funzione)), len(lines))
        b = next((k for k in range(a + 1, len(lines)) if lines[k].startswith(("func ", "static func ", "class "))), len(lines))
    return [k for k in range(a, b) if _line_ok(riga, lines[k]) and pezzo in lines[k]]


def _fmt(old, v):
    if "." in old:
        r = round(v, 1)
        if abs(v - r) < 1e-6:
            return "%.1f" % r
        return ("%.2f" % v).rstrip("0")
    return str(int(round(v)))


def deltas(obj, by_id, block_h=0.0):
    """spostamenti dell'oggetto rispetto a com'era nel gioco (orig); per i collegamenti relativi, meno quelli del genitore"""
    o = obj.get("orig") or {}
    dx = obj["x"] - o.get("x", obj["x"])
    dy = obj["y"] - o.get("y", obj["y"])
    sx, osx = abs(obj.get("scale_x", 1.0)), abs(o.get("scale_x", obj.get("scale_x", 1.0)))
    sy, osy = abs(obj.get("scale_y", 1.0)), abs(o.get("scale_y", obj.get("scale_y", 1.0)))
    s = sx / osx if osx else 1.0
    dyb = (obj["y"] + block_h * sy / 2) - (o.get("y", obj["y"]) + block_h * osy / 2)
    flip = bool(obj.get("flip_h", False)) != bool(o.get("flip_h", obj.get("flip_h", False)))
    rot = (obj.get("rotation", 0.0) or 0.0) - (o.get("rotation", obj.get("rotation", 0.0)) or 0.0)
    link = obj.get("gioco") or {}
    if link.get("relativo") and obj.get("segue") in by_id:
        p = by_id[obj["segue"]]
        po = p.get("orig") or {}
        pdx = p["x"] - po.get("x", p["x"])
        pdy = p["y"] - po.get("y", p["y"])
        dx -= pdx
        dy -= pdy
        dyb -= pdy
    # al decimo di pixel: le posizioni nell'editor sono arrotondate, cosi' non nascono numeri come 9659.96
    return {"dx": round(dx, 1), "dy": round(dy, 1), "dyb": round(dyb, 1), "s": round(s, 4), "flip": flip,
            "rot": round(rot, 2), "vert": round(dyb if obj.get("ancora") == "basso" else dy, 1)}


def changed(d):
    return abs(d["dx"]) > 0.05 or abs(d["vert"]) > 0.05 or abs(d["s"] - 1) > 1e-4 or d["flip"] or abs(d["rot"]) > 0.01


def _needs(d):
    need = set()
    if abs(d["dx"]) > 0.05:
        need.add("x")
    if abs(d["vert"]) > 0.05:
        need.add("y")
    if abs(d["s"] - 1) > 1e-4:
        need.add("s")
    if d["flip"]:
        need.add("flip")
    if abs(d["rot"]) > 0.01:
        need.add("rot")
    return need


def _used(link):
    used = set()
    for m in (link or {}).get("modifiche", []):
        for f in m.get("formule", []):
            if f:
                used.add(USE.get(f, ""))
    return used


def _apply_formula(f, tok, d):
    if f is None:
        return tok
    if tok in ("true", "false"):
        if f == "flip" and d["flip"]:
            return "false" if tok == "true" else "true"
        return tok
    v = float(tok)
    if f == "dx":
        v += d["dx"]
    elif f == "-dx":
        v -= d["dx"]
    elif f == "dy":
        v += d["dy"]
    elif f == "-dy":
        v -= d["dy"]
    elif f == "dyb":
        v += d["dyb"]
    elif f == "-dyb":
        v -= d["dyb"]
    elif f == "s":
        v *= d["s"]
    elif f == "alto_scoglio":
        v = (v + 110.0) * d["s"] - 110.0
    else:
        return tok
    return _fmt(tok, v)


def new_piece(piece, formule, d):
    toks = list(TOKEN.finditer(piece))
    out, last = [], 0
    for k, m in enumerate(toks):
        f = formule[k] if k < len(formule) else None
        out.append(piece[last:m.start()])
        out.append(_apply_formula(f, m.group(0), d))
        last = m.end()
    out.append(piece[last:])
    return "".join(out)


def plan(project, game_dir):
    """Elenco delle modifiche: per ogni oggetto cambiato, cosa si scrive nel gioco (o perche' non si puo')."""
    blocks = {b["id"]: b for b in project.get("blocks", [])}
    items = []
    texts = {}

    def text_of(rel):
        if rel not in texts:
            p = os.path.join(game_dir, rel)
            texts[rel] = open(p, encoding="utf-8").read().split("\n") if os.path.exists(p) else None
        return texts[rel]

    rig = ((project.get("pacchetto") or {}).get("gioco") or {}).get("rigenera")
    for li, L in enumerate(project.get("levels", [])):
        objs = L.get("instances", []) + L.get("markers", [])
        by_id = {o["id"]: o for o in objs}
        for o in objs:
            if "orig" not in o:
                continue
            if rig and o.get("pozzo"):
                continue          # si riscrive tutto il blocco (sotto)
            bh = float(blocks.get(o.get("block"), {}).get("size", [0, 0])[1]) if "block" in o else 0.0
            d = deltas(o, by_id, bh)
            if "block" not in o:
                d["s"], d["flip"], d["rot"] = 1.0, False, 0.0
            if not changed(d):
                continue
            it = {"livello": li, "id": o["id"], "nome": o.get("name", o["id"]), "delta": d, "righe": [], "problemi": []}
            link = o.get("gioco")
            what = []
            if abs(d["dx"]) > 0.05:
                what.append("orizzontale %+.0f px" % d["dx"])
            if abs(d["vert"]) > 0.05:
                what.append("verticale %+.0f px" % d["vert"])
            if abs(d["s"] - 1) > 1e-4:
                what.append("grandezza x%.3f" % d["s"])
            if d["flip"]:
                what.append("specchiato")
            if abs(d["rot"]) > 0.01:
                what.append("ruotato %+.1f gradi" % d["rot"])
            it["cosa"] = ", ".join(what)
            if not link:
                if o.get("segue") and not _own_change(o, by_id, bh):
                    continue          # si muove solo con il genitore: nel gioco lo segue da solo
                it["problemi"].append("non collegato al codice: lo sistema Claude")
                items.append(it)
                continue
            used = _used(link)
            need = _needs(d)
            it["assi"] = sorted(need & used)
            for k in sorted(need - used):
                it["problemi"].append({"x": "lo spostamento orizzontale", "y": "lo spostamento verticale",
                                       "s": "la grandezza", "flip": "lo specchio", "rot": "la rotazione"}[k]
                                      + " non si riporta da solo: lo sistema Claude")
            if not (need & used):
                items.append(it)
                continue
            for m in link.get("modifiche", []):
                lines = text_of(m["file"])
                row = {"file": m["file"], "riga_cerca": m["riga"], "pezzo": m["pezzo"], "formule": m.get("formule", []),
                       "funzione": m.get("funzione")}
                if lines is None:
                    row["errore"] = "file non trovato"
                else:
                    hits = _trova(lines, m["riga"], m["pezzo"], m.get("funzione"))
                    if not hits:
                        row["errore"] = "riga non trovata (il codice e' cambiato?)"
                    else:
                        k = hits[0]
                        np_ = new_piece(m["pezzo"], m.get("formule", []), d)
                        row.update({"n": k + 1, "prima": lines[k].strip(), "nuovo_pezzo": np_,
                                    "dopo": lines[k].replace(m["pezzo"], np_, 1).strip()})
                        if lines[k].count(m["pezzo"]) > 1:
                            row["avviso"] = "il pezzo compare piu' volte nella riga: cambio il primo"
                it["righe"].append(row)
            items.append(it)
    if rig:
        items += _plan_rigenera(project, game_dir, rig)
    return items


def _plan_rigenera(project, game_dir, rig):
    """livello che si riscrive intero: confronta il blocco che uscirebbe dagli oggetti con quello che c'e' nel gioco"""
    mod = importlib.import_module(rig.get("generatore", "kaiman_pozzo"))
    try:
        vecchi, mis, testo = mod.leggi_gioco(game_dir)
    except Exception as ex:
        return [{"livello": 0, "id": "_rigenera_", "nome": "Percorso del livello", "cosa": "", "righe": [],
                 "problemi": ["non riesco a leggere il blocco nel gioco: %s" % ex], "rigenera": True}]
    nuovi, _pl, probs = mod.genera(project, vecchi, mis)
    nuovo = mod.testo_blocco(nuovi)
    attuale = mod.blocco_attuale(testo)
    if nuovo == attuale:
        return []
    diff = mod.differenze(vecchi, nuovi)
    salti = mod.controlla_salti(nuovi["POZZO"], mis)
    n = testo[:testo.index(mod.START)].count("\n") + 1
    meno = [r for seg, r in diff if seg == "-"]
    piu = [r for seg, r in diff if seg == "+"]
    it = {"livello": 0, "id": "_rigenera_", "nome": "Percorso del pozzo (riscritto tutto)", "cosa": mod.riassunto(nuovi),
          "righe": [{"file": rig.get("file", mod.FILE), "blocco": True, "generatore": rig.get("generatore", "kaiman_pozzo"),
                     "n": n, "riga_cerca": mod.START, "pezzo": "\n     - ".join(meno) or "(niente da togliere)",
                     "nuovo_pezzo": "\n     + ".join(piu) or "(niente di nuovo)", "testo": nuovo,
                     "prima": "blocco del pozzo: " + mod.riassunto(vecchi), "dopo": "blocco del pozzo: " + mod.riassunto(nuovi)}],
          "problemi": list(probs), "rigenera": True,
          "avvisi": ["ATTENZIONE, " + b + ": prova a riavvicinare le piattaforme" for b in salti]}
    return [it]


def _own_change(o, by_id, bh):
    """lo spostamento e' suo, o si e' solo mosso insieme all'oggetto che segue?"""
    p = by_id.get(o.get("segue"))
    if not p:
        return True
    a = deltas(o, by_id, bh)
    po = p.get("orig") or {}
    oo = o.get("orig") or {}
    mx = (o["x"] - oo.get("x", o["x"])) - (p["x"] - po.get("x", p["x"]))
    my = (o["y"] - oo.get("y", o["y"])) - (p["y"] - po.get("y", p["y"]))
    return abs(mx) > 0.5 or abs(my) > 0.5 or abs(a["s"] - 1) > 1e-4 or a["flip"]


AXIS_KEYS = {"x": ("x",), "y": ("y",), "s": ("scale_x", "scale_y"), "flip": ("flip_h", "flip_v"), "rot": ("rotation",)}


def _settle(project, items):
    """Dopo aver scritto nel gioco: la posizione 'di partenza' (orig) diventa quella attuale, ma SOLO per le parti
    (asse per asse) che adesso il gioco ha davvero; chi si e' solo mosso con un altro lo segue (nel gioco va da solo).
    Cosi' la volta dopo non si riporta due volte la stessa cosa."""
    done = []
    for li, L in enumerate(project.get("levels", [])):
        objs = L.get("instances", []) + L.get("markers", [])
        by_id = {o["id"]: o for o in objs}
        its = {it["id"]: it for it in items if it["livello"] == li}
        applied = {}

        def depth(o, seen=()):
            p = by_id.get(o.get("segue"))
            return 0 if (p is None or o["id"] in seen) else 1 + depth(p, seen + (o["id"],))
        for o in sorted(objs, key=depth):
            if "orig" not in o:
                continue
            it = its.get(o["id"])
            ax = set()
            if it is not None:
                if it["righe"] and all(r.get("fatto") for r in it["righe"]):
                    ax = set(it.get("assi", []))
            elif o.get("segue") in applied:
                ax = applied[o["segue"]] & {"x", "y"}
            if "s" in ax and o.get("ancora") == "basso":
                ax.add("y")          # ingrandito tenendo ferma la base: anche il centro e' a posto
            applied[o["id"]] = ax
            for a in ax:
                for k in AXIS_KEYS[a]:
                    if k in o:
                        o["orig"][k] = o[k]
            if it is not None and ax and not it["problemi"]:
                done.append(o["id"])
    return done


def apply(project, items, game_dir, pkg_dir):
    """Scrive le modifiche nel gioco (copia di sicurezza prima). Aggiorna nel progetto pezzi e 'orig' degli oggetti
    riportati del tutto. Restituisce (righe cambiate, cartella della copia, oggetti riportati)."""
    todo = [(it, r) for it in items for r in it["righe"] if "errore" not in r]
    if not todo:
        return 0, None, []
    stamp = time.strftime("%Y%m%d_%H%M%S")
    bdir = os.path.join(pkg_dir, "copie_del_gioco", stamp)
    files = sorted({r["file"] for _, r in todo})
    texts = {}
    for f in files:
        src = os.path.join(game_dir, f)
        dst = os.path.join(bdir, f)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        with open(src, encoding="utf-8", newline="") as fh:
            texts[f] = fh.read()
    n = 0
    for it, r in todo:
        t = texts[r["file"]]
        if r.get("blocco"):
            mod = importlib.import_module(r.get("generatore", "kaiman_pozzo"))
            texts[r["file"]] = mod.sostituisci_blocco(t, r["testo"])
            r["fatto"] = True
            n += 1
            continue
        lines = t.split("\n")
        hits = _trova(lines, r["riga_cerca"], r["pezzo"], r.get("funzione"))
        if not hits:
            r["errore"] = "riga non trovata al momento di scrivere"
            continue
        k = hits[0]
        r["prima"] = lines[k].strip()
        lines[k] = lines[k].replace(r["pezzo"], r["nuovo_pezzo"], 1)
        r["dopo"] = lines[k].strip()
        r["n"] = k + 1
        texts[r["file"]] = "\n".join(lines)
        r["fatto"] = True
        n += 1
    for f, t in texts.items():
        with open(os.path.join(game_dir, f), "w", encoding="utf-8", newline="") as fh:
            fh.write(t)
    # nel progetto: i pezzi nuovi diventano quelli da cercare la prossima volta
    for li, L in enumerate(project.get("levels", [])):
        objs = {o["id"]: o for o in L.get("instances", []) + L.get("markers", [])}
        for it in items:
            if it["livello"] != li or not it["righe"]:
                continue
            o = objs.get(it["id"])
            if o is None:
                continue
            for r, m in zip(it["righe"], (o.get("gioco") or {}).get("modifiche", [])):
                if r.get("fatto"):
                    m["pezzo"] = r["nuovo_pezzo"]
    done_ids = _settle(project, items)
    # livello riscritto intero: adesso il gioco ha tutti gli oggetti del blocco cosi' come sono nell'editor
    for it in items:
        if it.get("rigenera") and it["righe"] and all(r.get("fatto") for r in it["righe"]):
            for o in project.get("levels", [])[it["livello"]].get("instances", []):
                if o.get("pozzo"):
                    o["orig"] = {k: o[k] for k in ("x", "y", "scale_x", "scale_y", "rotation", "flip_h", "flip_v", "block") if k in o}
                    done_ids.append(o["id"])
    log = os.path.join(pkg_dir, "riportato_nel_gioco.txt")
    with open(log, "a", encoding="utf-8") as fh:
        fh.write("\n=== %s  (copia di sicurezza: copie_del_gioco/%s)\n" % (time.strftime("%Y-%m-%d %H:%M"), stamp))
        for it, r in todo:
            if r.get("fatto"):
                fh.write("%s  [%s]  %s:%s\n    prima: %s\n    dopo:  %s\n" % (it["nome"], it["cosa"], r["file"], r.get("n", "?"),
                                                                           r["prima"], r["dopo"]))
    return n, bdir, done_ids


def report_text(items, pkg_name=""):
    out = ["MODIFICHE DA RIPORTARE NEL GIOCO%s" % ((" - " + pkg_name) if pkg_name else ""), ""]
    for it in items:
        out.append("- %s: %s" % (it["nome"], it["cosa"]))
        for r in it["righe"]:
            if "errore" in r:
                out.append("    %s: %s (cercavo \"%s\" con \"%s\")" % (r["file"], r["errore"], r["riga_cerca"], r["pezzo"]))
            else:
                out.append("    %s:%d" % (r["file"], r["n"]))
                out.append("      prima: %s" % r["prima"])
                out.append("      dopo:  %s" % r["dopo"])
        for p in it["problemi"] + it.get("avvisi", []):
            out.append("    ! " + p)
    return "\n".join(out) + "\n"


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return
    p = sys.argv[1]
    proj = json.load(open(p, encoding="utf-8"))
    game = (proj.get("pacchetto") or {}).get("gioco", {}).get("cartella", "")
    items = plan(proj, game)
    print(report_text(items, (proj.get("pacchetto") or {}).get("nome", "")))
    if "--applica" in sys.argv:
        n, bdir, _ = apply(proj, items, game, os.path.dirname(os.path.abspath(p)))
        json.dump(proj, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("Righe cambiate: %d. Copia di sicurezza: %s" % (n, bdir))


if __name__ == "__main__":
    main()
