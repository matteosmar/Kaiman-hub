# -*- coding: utf-8 -*-
"""
EDITOR DEI LIVELLI - Space Exploration (KAIMAN)

Costruisci i livelli a mano con dei blocchi (immagini): li metti nel mondo, li sposti, scali, ruoti, specchi e metti uno
davanti all'altro. Ogni blocco puo' avere le sue collisioni, disegnate con l'editor delle collisioni (pulsante "Collisioni").
Aggiungi anche dei marcatori (partenza, uscita, personaggi, oggetti, zone, inquadratura del gioco...).
"Esporta pacchetto per Claude" crea uno zip con tutto: immagini, collisioni, posizioni, anteprime e un riassunto.

Avvio:   python editor_livelli.py [progetto.livelli.json]      (oppure doppio clic su "Editor livelli.bat")
Serve:   Python 3 con Pillow (pip install pillow) e, nella stessa cartella, editor_collisioni.py

COMANDI
  clic su un blocco della libreria ... il blocco segue il mouse: clic nel mondo per metterlo (MAIUSC: ne metti altri)
  clic su un oggetto .................. lo seleziona (MAIUSC + clic: aggiunge alla selezione), trascina per spostare
  trascina sul vuoto .................. selezione a rettangolo        tasto destro / centrale: sposta la vista
  rotellina ........................... zoom        CTRL + rotellina: scala la selezione
  frecce .............................. sposta di 1 px (MAIUSC: 10 px)      Q / E: ruota di 1 grado (MAIUSC: 15)
  X / Y ............................... specchia in orizzontale / verticale
  PAG SU / PAG GIU' ................... porta avanti / indietro          CANC: elimina la selezione
  CTRL+C CTRL+V CTRL+D ................ copia, incolla, duplica       CTRL+Z / CTRL+Y: annulla / ripeti
  CTRL+S salva    G griglia    A aggancio ai bordi    K collisioni visibili    0 tutto il livello    H aiuto
"""
import sys, os, io, json, copy, math, time, shutil, zipfile, re

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, simpledialog, colorchooser
except ImportError:
    print("Manca tkinter: reinstalla Python da python.org (con l'opzione tcl/tk).")
    sys.exit(1)
try:
    from PIL import Image, ImageTk, ImageDraw
except ImportError:
    try:
        r = tk.Tk(); r.withdraw()
        messagebox.showerror("Editor livelli", "Manca Pillow.\nApri il prompt dei comandi e scrivi:\n\npip install pillow")
    except Exception:
        print("Manca Pillow: pip install pillow")
    sys.exit(1)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
try:
    import editor_collisioni as EC
except Exception:
    EC = None

FORMAT = "kaiman-livelli"
VERSION = 1
GAME_W, GAME_H = 1152, 648
MARKER_TYPES = ["partenza", "uscita", "personaggio", "oggetto", "nemico", "trigger", "zona", "punto di salvataggio",
                "inquadratura", "astronauta (scala)", "altro"]
MARKER_COL = {"partenza": "#34c759", "uscita": "#ff9f0a", "personaggio": "#0a84ff", "oggetto": "#ffd60a",
              "nemico": "#ff3b30", "trigger": "#bf5af2", "zona": "#64d2ff", "punto di salvataggio": "#30d158",
              "inquadratura": "#ffffff", "astronauta (scala)": "#ff375f", "altro": "#c7c7cc"}
TAG_COL = {"solido": "#ff3b30", "pavimento": "#ffd60a", "piattaforma": "#34c759", "parete": "#ff9f0a",
           "soffitto": "#bf5af2", "acqua": "#0a84ff", "pericolo": "#ff2d55", "zona": "#64d2ff"}
HELP = __doc__.split("COMANDI")[1].strip("\n").rstrip()


def now():
    return time.strftime("%Y-%m-%d %H:%M")


def safe_name(s):
    s = re.sub(r"[^A-Za-z0-9_\-]+", "_", s).strip("_")
    return s or "x"


# ---------------------------------------------------------------------- trasformazioni
def inst_matrix(inst, size):
    """punto dell'immagine (px, py) -> punto del mondo"""
    w, h = size
    sx = inst["scale_x"] * (-1 if inst["flip_h"] else 1)
    sy = inst["scale_y"] * (-1 if inst["flip_v"] else 1)
    a = math.radians(inst["rotation"])
    c, s = math.cos(a), math.sin(a)
    cx, cy = inst["x"], inst["y"]

    def f(px, py):
        qx, qy = (px - w / 2) * sx, (py - h / 2) * sy
        return cx + qx * c - qy * s, cy + qx * s + qy * c
    return f


def inst_inverse(inst, size):
    """punto del mondo -> punto dell'immagine"""
    w, h = size
    sx = inst["scale_x"] * (-1 if inst["flip_h"] else 1)
    sy = inst["scale_y"] * (-1 if inst["flip_v"] else 1)
    a = math.radians(inst["rotation"])
    c, s = math.cos(a), math.sin(a)

    def f(x, y):
        dx, dy = x - inst["x"], y - inst["y"]
        qx, qy = dx * c + dy * s, -dx * s + dy * c
        return qx / sx + w / 2, qy / sy + h / 2
    return f


def inst_corners(inst, size):
    f = inst_matrix(inst, size)
    w, h = size
    return [f(0, 0), f(w, 0), f(w, h), f(0, h)]


def bbox(pts):
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return [min(xs), min(ys), max(xs), max(ys)]


class Block:
    """immagine della libreria con le sue collisioni"""
    def __init__(self, bid, path):
        self.id = bid
        self.path = path
        self.img = Image.open(path).convert("RGBA")
        self.size = self.img.size
        self.alpha = self.img.getchannel("A")
        self.shapes = []
        self.thumb = None
        self.load_collisions()

    def coll_path(self):
        return os.path.splitext(self.path)[0] + ".collisioni.json"

    def load_collisions(self):
        self.shapes = []
        p = self.coll_path()
        if os.path.exists(p):
            try:
                d = json.load(open(p, encoding="utf-8"))
                for s in d.get("shapes", []):
                    self.shapes.append({"name": s.get("name", "forma"), "tag": s.get("tag", "solido"),
                                        "closed": bool(s.get("closed", s.get("type") == "poligono")),
                                        "note": s.get("note", ""), "points": [tuple(p) for p in s.get("points", [])]})
            except Exception:
                pass

    def make_thumb(self, n=44):
        t = self.img.copy()
        t.thumbnail((n, n))
        bg = Image.new("RGBA", (n, n), (60, 64, 74, 255))
        bg.alpha_composite(t, ((n - t.size[0]) // 2, (n - t.size[1]) // 2))
        self.thumb = ImageTk.PhotoImage(bg)
        return self.thumb


class LevelEditor:
    def __init__(self, root, project=None):
        self.root = root
        self.proj_path = None
        self.blocks = {}          # id -> Block
        self.block_order = []
        self.levels = []
        self.cur = 0
        self.sel = []             # id delle istanze / marcatori selezionati
        self.zoom = 0.5
        self.ox, self.oy = -100.0, -100.0
        self.undo, self.redo = [], []
        self.dirty = False
        self.mode = None          # ("place", block_id)
        self.drag = None
        self.clip = []
        self.grid_on = True
        self.grid = 16
        self.snap_on = True
        self.coll_on = True
        self.help_on = False
        self.mouse = (0, 0)
        self._cache = {}
        self._imgs = []
        self._build_ui()
        if project and os.path.exists(project):
            self.open_project(project)
        else:
            self.new_project(ask=False)

    # ================================================================== interfaccia
    def _build_ui(self):
        r = self.root
        r.geometry("1500x860")
        r.minsize(1100, 620)
        r.protocol("WM_DELETE_WINDOW", self.on_close)
        st = ttk.Style()
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure("Treeview", rowheight=48)
        st.configure("Obj.Treeview", rowheight=20)

        top = ttk.Frame(r, padding=(6, 4))
        top.pack(side="top", fill="x")
        for t, f in (("Nuovo progetto", self.new_project), ("Apri progetto", self.ask_open), ("Salva (CTRL+S)", self.save),
                     ("Esporta pacchetto per Claude", self.export)):
            ttk.Button(top, text=t, command=f).pack(side="left", padx=2)
        ttk.Separator(top, orient="vertical").pack(side="left", fill="y", padx=8)
        ttk.Label(top, text="Livello:").pack(side="left")
        self.level_cb = ttk.Combobox(top, state="readonly", width=26)
        self.level_cb.pack(side="left", padx=4)
        self.level_cb.bind("<<ComboboxSelected>>", self.on_level_pick)
        for t, f in (("Nuovo", self.new_level), ("Duplica", self.dup_level), ("Proprieta'", self.level_props),
                     ("Elimina", self.del_level)):
            ttk.Button(top, text=t, command=f).pack(side="left", padx=2)

        top2 = ttk.Frame(r, padding=(6, 0, 6, 4))
        top2.pack(side="top", fill="x")
        ttk.Label(top2, text="Vista:").pack(side="left", padx=(0, 6))
        body = ttk.Frame(r)
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body, width=240, padding=6)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        right = ttk.Frame(body, width=330, padding=6)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)
        self.cv = tk.Canvas(body, bg="#1b1e24", highlightthickness=0)
        self.cv.pack(side="left", fill="both", expand=True)

        # libreria
        ttk.Label(left, text="BLOCCHI", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.lib = ttk.Treeview(left, show="tree", selectmode="browse")
        self.lib.pack(fill="both", expand=True, pady=(2, 4))
        self.lib.bind("<<TreeviewSelect>>", self.on_lib_pick)
        self.lib.bind("<Double-Button-1>", lambda e: self.edit_collisions())
        row = ttk.Frame(left); row.pack(fill="x")
        ttk.Button(row, text="Aggiungi immagini", command=self.add_blocks).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="Rimuovi", command=self.remove_block).pack(side="left", padx=(4, 0))
        row = ttk.Frame(left); row.pack(fill="x", pady=(4, 0))
        ttk.Button(row, text="Collisioni del blocco...", command=self.edit_collisions).pack(side="left", expand=True, fill="x")
        ttk.Label(left, text="Un clic: il blocco segue il mouse,\nclic nel mondo per metterlo.\nDoppio clic: le sue collisioni.",
                  foreground="#555", font=("Segoe UI", 8)).pack(anchor="w", pady=(4, 0))

        # destra: oggetti del livello + proprieta'
        ttk.Label(right, text="OGGETTI DEL LIVELLO", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.objs = ttk.Treeview(right, columns=("z",), show="tree headings", height=8, style="Obj.Treeview")
        self.objs.heading("#0", text="nome")
        self.objs.heading("z", text="z")
        self.objs.column("#0", width=230)
        self.objs.column("z", width=40, anchor="e")
        self.objs.pack(fill="x", pady=(2, 4))
        self.objs.bind("<<TreeviewSelect>>", self.on_obj_pick)
        row = ttk.Frame(right); row.pack(fill="x")
        ttk.Button(row, text="+ Marcatore", command=self.add_marker).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="+ Inquadratura", command=lambda: self.add_marker("inquadratura")).pack(side="left", expand=True, fill="x", padx=(4, 0))
        ttk.Button(row, text="+ Astronauta", command=lambda: self.add_marker("astronauta (scala)")).pack(side="left", expand=True, fill="x", padx=(4, 0))

        row = ttk.Frame(right); row.pack(fill="x", pady=(4, 0))
        ttk.Button(row, text="Porta avanti", command=lambda: self.z_step(1)).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="Porta dietro", command=lambda: self.z_step(-1)).pack(side="left", expand=True, fill="x", padx=(4, 0))
        ttk.Button(row, text="Elimina", command=self.delete_sel).pack(side="left", expand=True, fill="x", padx=(4, 0))
        ttk.Label(right, text="SELEZIONE", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(8, 0))
        self.pf = ttk.Frame(right)
        self.pf.pack(fill="x")
        self.props = {}
        fields = [("nome", "Nome"), ("x", "X (centro)"), ("y", "Y (centro)"), ("scale_x", "Scala X"), ("scale_y", "Scala Y"),
                  ("rotation", "Rotazione (gradi)"), ("z", "Z (davanti +)"), ("parallax", "Parallasse"), ("w", "Larghezza"),
                  ("h", "Altezza"), ("type", "Tipo marcatore")]
        for i, (k, lab) in enumerate(fields):
            ttk.Label(self.pf, text=lab).grid(row=i, column=0, sticky="w", pady=1)
            if k == "type":
                e = ttk.Combobox(self.pf, values=MARKER_TYPES, width=18)
                e.bind("<<ComboboxSelected>>", lambda ev, k=k: self.apply_prop(k))
            else:
                e = ttk.Entry(self.pf, width=20)
            e.grid(row=i, column=1, sticky="ew", pady=1)
            e.bind("<Return>", lambda ev, k=k: self.apply_prop(k))
            e.bind("<FocusOut>", lambda ev, k=k: self.apply_prop(k))
            self.props[k] = e
        self.pf.columnconfigure(1, weight=1)
        self.flag_vars = {}
        row = ttk.Frame(right); row.pack(fill="x", pady=(4, 0))
        for i, (k, lab) in enumerate((("flip_h", "Specchia X"), ("flip_v", "Specchia Y"), ("collide", "Usa le collisioni"),
                                      ("locked", "Bloccato (non si prende col mouse)"))):
            v = tk.BooleanVar()
            ttk.Checkbutton(row, text=lab, variable=v, command=lambda k=k: self.apply_flag(k)).grid(row=i // 2 if i < 2 else i - 1, column=i % 2 if i < 2 else 0, columnspan=1 if i < 2 else 2, sticky="w")
            self.flag_vars[k] = v
        ttk.Label(right, text="Nota per Claude:").pack(anchor="w", pady=(6, 0))
        self.note = tk.Text(right, height=3, wrap="word", font=("Segoe UI", 9))
        self.note.pack(fill="x")
        self.note.bind("<KeyRelease>", self.on_note)

        # vista (nella barra in alto, cosi' il pannello di destra sta anche sugli schermi bassi)
        self.grid_var = tk.BooleanVar(value=True)
        self.snap_var = tk.BooleanVar(value=True)
        self.coll_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(top2, text="Griglia (G)", variable=self.grid_var, command=self.on_view_flags).pack(side="left")
        self.grid_e = ttk.Entry(top2, width=4)
        self.grid_e.insert(0, str(self.grid))
        self.grid_e.pack(side="left", padx=(2, 6))
        self.grid_e.bind("<Return>", lambda e: self.on_view_flags())
        self.grid_e.bind("<FocusOut>", lambda e: self.on_view_flags())
        ttk.Checkbutton(top2, text="Aggancio (A)", variable=self.snap_var, command=self.on_view_flags).pack(side="left")
        ttk.Checkbutton(top2, text="Collisioni (K)", variable=self.coll_var, command=self.on_view_flags).pack(side="left", padx=(6, 0))
        ttk.Button(top2, text="Tutto (0)", command=self.fit).pack(side="left", padx=(8, 2))
        ttk.Button(top2, text="Aiuto (H)", command=self.toggle_help).pack(side="left", padx=2)

        self.status = ttk.Label(r, text="", anchor="w", padding=(8, 3))
        self.status.pack(side="bottom", fill="x")

        c = self.cv
        c.bind("<Configure>", lambda e: self.render())
        c.bind("<Motion>", self.on_motion)
        c.bind("<ButtonPress-1>", self.on_left)
        c.bind("<B1-Motion>", self.on_drag)
        c.bind("<ButtonRelease-1>", self.on_release)
        for b in ("2", "3"):
            c.bind("<ButtonPress-%s>" % b, self.on_pan_start)
            c.bind("<B%s-Motion>" % b, self.on_drag)
            c.bind("<ButtonRelease-%s>" % b, self.on_release)
        c.bind("<MouseWheel>", lambda e: self.on_wheel(e, 1 if e.delta > 0 else -1))
        c.bind("<Button-4>", lambda e: self.on_wheel(e, 1))
        c.bind("<Button-5>", lambda e: self.on_wheel(e, -1))
        keys = {"Left": lambda e: self.nudge(-1, 0, e), "Right": lambda e: self.nudge(1, 0, e),
                "Up": lambda e: self.nudge(0, -1, e), "Down": lambda e: self.nudge(0, 1, e),
                "q": lambda e: self.rotate(-1, e), "e": lambda e: self.rotate(1, e),
                "Q": lambda e: self.rotate(-15, e), "E": lambda e: self.rotate(15, e),
                "x": lambda e: self.flip("flip_h"), "X": lambda e: self.flip("flip_h"),
                "y": lambda e: self.flip("flip_v"), "Y": lambda e: self.flip("flip_v"),
                "Prior": lambda e: self.z_step(1), "Next": lambda e: self.z_step(-1),
                "Delete": lambda e: self.delete_sel(), "BackSpace": lambda e: self.delete_sel(),
                "g": lambda e: self._toggle("grid"), "G": lambda e: self._toggle("grid"),
                "a": lambda e: self._toggle("snap"), "A": lambda e: self._toggle("snap"),
                "k": lambda e: self._toggle("coll"), "K": lambda e: self._toggle("coll"),
                "h": lambda e: self.toggle_help(), "H": lambda e: self.toggle_help(),
                "0": lambda e: self.fit(), "Escape": lambda e: self.cancel_mode()}
        for k, f in keys.items():
            r.bind("<KeyPress-%s>" % k, lambda e, f=f: None if self._typing(e) else (f(e), "break")[1])
        for k, f in (("c", self.copy), ("v", self.paste), ("d", self.duplicate), ("z", self.do_undo), ("y", self.do_redo),
                     ("s", self.save)):
            r.bind("<Control-%s>" % k, lambda e, f=f: None if self._typing(e) else (f(), "break")[1])
            r.bind("<Control-%s>" % k.upper(), lambda e, f=f: None if self._typing(e) else (f(), "break")[1])

    def _typing(self, e):
        return isinstance(e.widget, (tk.Text, tk.Entry, ttk.Entry, ttk.Combobox))

    # ================================================================== progetto
    def level(self):
        return self.levels[self.cur]

    def new_level_data(self, name):
        return {"name": name, "size": [4000, 1200], "background": "#7fc8f8", "note": "", "instances": [], "markers": []}

    def new_project(self, ask=True):
        if ask and not self.confirm_discard():
            return
        self.proj_path = None
        self.blocks, self.block_order = {}, []
        self.levels = [self.new_level_data("livello 1")]
        self.cur = 0
        self.sel = []
        self.undo, self.redo = [], []
        self.dirty = False
        self.refresh_all()
        self.root.after(80, self.fit)
        if ask:
            self.flash("Progetto nuovo: salvalo in una cartella vuota, le immagini verranno copiate li' dentro (blocchi/)")

    def proj_dir(self):
        return os.path.dirname(self.proj_path) if self.proj_path else None

    def ask_open(self):
        if not self.confirm_discard():
            return
        p = filedialog.askopenfilename(title="Apri progetto", filetypes=[("Progetto livelli", "*.livelli.json *.json")])
        if p:
            self.open_project(p)

    def open_project(self, p):
        try:
            d = json.load(open(p, encoding="utf-8"))
            assert d.get("format") == FORMAT
        except Exception as ex:
            messagebox.showerror("Editor livelli", "Non e' un progetto dei livelli:\n%s" % ex)
            return
        self.proj_path = os.path.abspath(p)
        base = self.proj_dir()
        self.blocks, self.block_order = {}, []
        missing = []
        for b in d.get("blocks", []):
            fp = os.path.join(base, b["file"])
            if not os.path.exists(fp):
                missing.append(b["file"])
                continue
            try:
                self.blocks[b["id"]] = Block(b["id"], fp)
                self.block_order.append(b["id"])
            except Exception:
                missing.append(b["file"])
        self.levels = []
        for lv in d.get("levels", []):
            L = self.new_level_data(lv.get("name", "livello"))
            L.update({k: lv[k] for k in ("size", "background", "note") if k in lv})
            for it in lv.get("instances", []):
                if it.get("block") in self.blocks:
                    L["instances"].append(self.norm_inst(it))
            for m in lv.get("markers", []):
                L["markers"].append(self.norm_marker(m))
            self.levels.append(L)
        if not self.levels:
            self.levels = [self.new_level_data("livello 1")]
        self.cur = 0
        self.sel = []
        self.undo, self.redo = [], []
        self.dirty = False
        self._cache = {}
        self.refresh_all()
        self.root.after(80, self.fit)
        if missing:
            messagebox.showwarning("Editor livelli", "Immagini mancanti (gli oggetti che le usano sono stati tolti):\n" + "\n".join(missing))

    def norm_inst(self, it):
        d = {"id": it["id"], "block": it["block"], "x": float(it.get("x", 0)), "y": float(it.get("y", 0)),
             "scale_x": float(it.get("scale_x", 1)), "scale_y": float(it.get("scale_y", 1)),
             "rotation": float(it.get("rotation", 0)), "flip_h": bool(it.get("flip_h", False)),
             "flip_v": bool(it.get("flip_v", False)), "z": int(it.get("z", 0)), "parallax": float(it.get("parallax", 1)),
             "collide": bool(it.get("collide", True)), "locked": bool(it.get("locked", False)), "note": it.get("note", "")}
        return d

    def norm_marker(self, m):
        return {"id": m["id"], "type": m.get("type", "altro"), "name": m.get("name", m["id"]), "x": float(m.get("x", 0)),
                "y": float(m.get("y", 0)), "w": float(m.get("w", 0)), "h": float(m.get("h", 0)), "z": int(m.get("z", 1000)),
                "locked": bool(m.get("locked", False)), "note": m.get("note", "")}

    def project_data(self, for_export=False):
        base = self.proj_dir() or HERE
        blocks = []
        for bid in self.block_order:
            b = self.blocks[bid]
            rel = os.path.relpath(b.path, base).replace("\\", "/")
            cp = b.coll_path()
            blocks.append({"id": bid, "file": rel, "size": list(b.size),
                           "collisions_file": os.path.relpath(cp, base).replace("\\", "/") if os.path.exists(cp) else None,
                           "collisions": [{"name": s["name"], "tag": s["tag"], "closed": s["closed"], "note": s["note"],
                                           "points": [[round(p[0], 1), round(p[1], 1)] for p in s["points"]]} for s in b.shapes]})
        levels = []
        for L in self.levels:
            insts = []
            for it in sorted(L["instances"], key=lambda i: i["z"]):
                b = self.blocks[it["block"]]
                d = dict(it)
                d["bbox"] = [round(v, 1) for v in bbox(inst_corners(it, b.size))]
                if for_export:
                    f = inst_matrix(it, b.size)
                    d["collisions_world"] = [{"name": s["name"], "tag": s["tag"], "closed": s["closed"], "note": s["note"],
                                              "points": [[round(q[0], 1), round(q[1], 1)] for q in (f(*p) for p in s["points"])]}
                                             for s in b.shapes] if it["collide"] else []
                insts.append(d)
            levels.append({"name": L["name"], "size": L["size"], "background": L["background"], "note": L["note"],
                           "instances": insts, "markers": [dict(m) for m in L["markers"]]})
        return {"format": FORMAT, "version": VERSION, "saved": now(),
                "units": "pixel del mondo (come nel gioco: schermo %dx%d), origine in alto a sinistra, y verso il basso; "
                         "x, y di un oggetto = centro dell'immagine; rotazione in gradi in senso orario" % (GAME_W, GAME_H),
                "transform": "mondo = (x, y) + R(rotazione) * ((p - dimensione/2) * scala * (-1 se specchiato))",
                "blocks": blocks, "levels": levels}

    def save(self):
        if not self.proj_path:
            p = filedialog.asksaveasfilename(title="Salva il progetto (meglio in una cartella vuota)",
                                             defaultextension=".livelli.json", initialfile="progetto.livelli.json",
                                             filetypes=[("Progetto livelli", "*.livelli.json")])
            if not p:
                return False
            self.proj_path = os.path.abspath(p)
            self.adopt_blocks()
        try:
            with open(self.proj_path, "w", encoding="utf-8") as f:
                json.dump(self.project_data(), f, ensure_ascii=False, indent=1)
        except Exception as ex:
            messagebox.showerror("Editor livelli", "Salvataggio non riuscito:\n%s" % ex)
            return False
        self.dirty = False
        self.update_title()
        self.flash("Salvato: %s" % self.proj_path)
        return True

    def blocks_dir(self):
        d = os.path.join(self.proj_dir(), "blocchi")
        os.makedirs(d, exist_ok=True)
        return d

    def adopt_blocks(self):
        """copia nella cartella blocchi/ del progetto le immagini (e le loro collisioni) che stanno fuori"""
        if not self.proj_path:
            return
        bd = self.blocks_dir()
        for bid in self.block_order:
            b = self.blocks[bid]
            if os.path.dirname(os.path.abspath(b.path)) == os.path.abspath(bd):
                continue
            dst = os.path.join(bd, os.path.basename(b.path))
            k = 2
            while os.path.exists(dst) and os.path.abspath(dst) != os.path.abspath(b.path):
                stem, ext = os.path.splitext(os.path.basename(b.path))
                dst = os.path.join(bd, "%s_%d%s" % (stem, k, ext)); k += 1
            shutil.copy2(b.path, dst)
            if os.path.exists(b.coll_path()):
                ncp = os.path.splitext(dst)[0] + ".collisioni.json"
                d = json.load(open(b.coll_path(), encoding="utf-8"))
                d["image"] = os.path.basename(dst)
                json.dump(d, open(ncp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            b.path = dst

    def confirm_discard(self):
        if not self.dirty:
            return True
        a = messagebox.askyesnocancel("Editor livelli", "Ci sono modifiche non salvate. Salvo prima?")
        if a is None:
            return False
        if a:
            return self.save()
        return True

    def on_close(self):
        if self.confirm_discard():
            self.root.destroy()

    def update_title(self):
        n = os.path.basename(self.proj_path) if self.proj_path else "progetto nuovo"
        self.root.title("%s%s - Editor livelli" % ("* " if self.dirty else "", n))

    def flash(self, msg):
        self._flash = (msg, time.time() + 4)
        self.update_status()

    # ================================================================== annulla
    def snapshot(self):
        self.undo.append((copy.deepcopy(self.levels), self.cur, list(self.sel)))
        if len(self.undo) > 150:
            self.undo.pop(0)
        self.redo = []
        self.dirty = True
        self.update_title()

    def do_undo(self):
        if self.undo:
            self.redo.append((copy.deepcopy(self.levels), self.cur, list(self.sel)))
            self.levels, self.cur, self.sel = self.undo.pop()
            self.dirty = True
            self.refresh_all()

    def do_redo(self):
        if self.redo:
            self.undo.append((copy.deepcopy(self.levels), self.cur, list(self.sel)))
            self.levels, self.cur, self.sel = self.redo.pop()
            self.dirty = True
            self.refresh_all()

    # ================================================================== blocchi
    def add_blocks(self):
        ps = filedialog.askopenfilenames(title="Immagini dei blocchi",
                                         filetypes=[("Immagini", "*.png *.jpg *.jpeg *.webp *.bmp"), ("Tutti i file", "*.*")])
        added = 0
        for p in ps:
            stem = safe_name(os.path.splitext(os.path.basename(p))[0]).lower()
            bid = stem
            k = 2
            while bid in self.blocks:
                bid = "%s_%d" % (stem, k); k += 1
            try:
                self.blocks[bid] = Block(bid, os.path.abspath(p))
            except Exception as ex:
                messagebox.showerror("Editor livelli", "Non riesco ad aprire %s:\n%s" % (p, ex))
                continue
            self.block_order.append(bid)
            added += 1
        if added:
            self.adopt_blocks()
            self.dirty = True
            self.refresh_lib()
            self.update_title()

    def remove_block(self):
        bid = self.lib_sel()
        if not bid:
            return
        used = sum(1 for L in self.levels for it in L["instances"] if it["block"] == bid)
        if used and not messagebox.askyesno("Rimuovi", "Il blocco \"%s\" e' usato %d volte: tolgo anche quelli?" % (bid, used)):
            return
        self.snapshot()
        for L in self.levels:
            L["instances"] = [it for it in L["instances"] if it["block"] != bid]
        del self.blocks[bid]
        self.block_order.remove(bid)
        self.sel = []
        self.refresh_all()

    def lib_sel(self):
        s = self.lib.selection()
        return s[0] if s else None

    def on_lib_pick(self, e=None):
        bid = self.lib_sel()
        if bid:
            self.mode = ("place", bid)
            self.cv.config(cursor="plus")
            self.flash("Clic nel mondo per mettere \"%s\" (MAIUSC: ne metti altri, ESC: annulla)" % bid)
            self.render()

    def cancel_mode(self):
        self.mode = None
        self.cv.config(cursor="")
        self.lib.selection_remove(self.lib.selection())
        self.render()

    def edit_collisions(self):
        bid = self.lib_sel()
        if not bid and self.sel:
            it = self.find_obj(self.sel[0])
            bid = it.get("block") if it else None
        if not bid:
            messagebox.showinfo("Collisioni", "Scegli prima un blocco nella libreria (o un oggetto nel mondo).")
            return
        if EC is None:
            messagebox.showerror("Collisioni", "Metti editor_collisioni.py nella stessa cartella di questo programma.")
            return
        self.cancel_mode()
        b = self.blocks[bid]
        top = tk.Toplevel(self.root)
        EC.Editor(top, b.path)

        def done(e=None):
            if e is not None and e.widget is not top:
                return
            b.load_collisions()
            self.render()
            self.refresh_lib()
            self.flash("Collisioni di \"%s\" aggiornate (%d forme)" % (bid, len(b.shapes)))
        top.bind("<Destroy>", done)

    def refresh_lib(self):
        self.lib.delete(*self.lib.get_children())
        for bid in self.block_order:
            b = self.blocks[bid]
            th = b.thumb or b.make_thumb()
            self.lib.insert("", "end", iid=bid, text="  %s\n  %dx%d  -  %s" % (
                bid, b.size[0], b.size[1], ("%d collisioni" % len(b.shapes)) if b.shapes else "senza collisioni"), image=th)

    # ================================================================== livelli
    def refresh_levels(self):
        self.level_cb["values"] = ["%d. %s" % (i + 1, L["name"]) for i, L in enumerate(self.levels)]
        self.level_cb.current(self.cur)

    def on_level_pick(self, e=None):
        self.cur = self.level_cb.current()
        self.sel = []
        self.refresh_all()
        self.fit()

    def new_level(self):
        n = simpledialog.askstring("Nuovo livello", "Nome del livello:", initialvalue="livello %d" % (len(self.levels) + 1))
        if not n:
            return
        self.snapshot()
        self.levels.append(self.new_level_data(n.strip()))
        self.cur = len(self.levels) - 1
        self.sel = []
        self.refresh_all()
        self.fit()
        self.level_props()

    def dup_level(self):
        self.snapshot()
        L = copy.deepcopy(self.level())
        L["name"] += " (copia)"
        self.levels.insert(self.cur + 1, L)
        self.cur += 1
        self.refresh_all()

    def del_level(self):
        if len(self.levels) < 2:
            messagebox.showinfo("Elimina", "Serve almeno un livello.")
            return
        if not messagebox.askyesno("Elimina", "Elimino il livello \"%s\"?" % self.level()["name"]):
            return
        self.snapshot()
        del self.levels[self.cur]
        self.cur = max(0, self.cur - 1)
        self.sel = []
        self.refresh_all()
        self.fit()

    def level_props(self):
        L = self.level()
        w = tk.Toplevel(self.root)
        w.title("Proprieta' del livello")
        w.transient(self.root)
        f = ttk.Frame(w, padding=12)
        f.pack(fill="both", expand=True)
        es = {}
        for i, (k, lab, v) in enumerate((("name", "Nome", L["name"]), ("w", "Larghezza (px)", L["size"][0]),
                                         ("h", "Altezza (px)", L["size"][1]))):
            ttk.Label(f, text=lab).grid(row=i, column=0, sticky="w", pady=3)
            e = ttk.Entry(f, width=30)
            e.insert(0, str(v))
            e.grid(row=i, column=1, sticky="ew", pady=3)
            es[k] = e
        ttk.Label(f, text="Lo schermo del gioco e' %d x %d px." % (GAME_W, GAME_H), foreground="#555").grid(row=3, column=0, columnspan=2, sticky="w")
        col = {"v": L["background"]}
        sw = tk.Label(f, text="      ", bg=col["v"], relief="solid")

        def pick():
            c = colorchooser.askcolor(color=col["v"], parent=w)[1]
            if c:
                col["v"] = c
                sw.config(bg=c)
        ttk.Label(f, text="Colore di sfondo").grid(row=4, column=0, sticky="w", pady=3)
        sw.grid(row=4, column=1, sticky="w")
        ttk.Button(f, text="Scegli...", command=pick).grid(row=4, column=1, sticky="e")
        ttk.Label(f, text="Nota per Claude (che livello e', dove va nel gioco...):").grid(row=5, column=0, columnspan=2, sticky="w", pady=(8, 2))
        t = tk.Text(f, height=5, width=50, wrap="word")
        t.insert("1.0", L["note"])
        t.grid(row=6, column=0, columnspan=2, sticky="ew")

        def ok():
            try:
                W, H = int(float(es["w"].get())), int(float(es["h"].get()))
            except ValueError:
                messagebox.showerror("Livello", "Larghezza e altezza devono essere numeri.", parent=w)
                return
            self.snapshot()
            L["name"] = es["name"].get().strip() or L["name"]
            L["size"] = [max(64, W), max(64, H)]
            L["background"] = col["v"]
            L["note"] = t.get("1.0", "end").strip()
            w.destroy()
            self.refresh_all()
        ttk.Button(f, text="OK", command=ok).grid(row=7, column=1, sticky="e", pady=(10, 0))
        w.grab_set()

    # ================================================================== oggetti
    def all_objs(self):
        L = self.level()
        return L["instances"] + L["markers"]

    def find_obj(self, oid):
        for o in self.all_objs():
            if o["id"] == oid:
                return o
        return None

    def is_marker(self, o):
        return "block" not in o

    def new_id(self, base):
        ids = {o["id"] for L in self.levels for o in L["instances"] + L["markers"]}
        k = 1
        while "%s_%d" % (base, k) in ids:
            k += 1
        return "%s_%d" % (base, k)

    def place(self, bid, x, y):
        b = self.blocks[bid]
        it = self.norm_inst({"id": self.new_id(bid), "block": bid, "x": x, "y": y})
        zs = [o["z"] for o in self.level()["instances"]]
        it["z"] = (max(zs) + 1) if zs else 0
        x, y = self.snap_pos(it, x, y)
        it["x"], it["y"] = x, y
        self.level()["instances"].append(it)
        self.sel = [it["id"]]

    def add_marker(self, typ=None):
        self.snapshot()
        cw, ch = self.cv.winfo_width(), self.cv.winfo_height()
        x, y = self.to_world(cw / 2, ch / 2)
        typ = typ or "partenza"
        m = self.norm_marker({"id": self.new_id(safe_name(typ.split(" ")[0])), "type": typ, "x": round(x), "y": round(y)})
        m["name"] = m["id"]
        if typ == "inquadratura":
            m["w"], m["h"] = GAME_W, GAME_H
        elif typ == "astronauta (scala)":
            m["h"] = 170
        elif typ == "zona":
            m["w"], m["h"] = 200, 150
        self.level()["markers"].append(m)
        self.sel = [m["id"]]
        self.refresh_all()

    def delete_sel(self):
        if not self.sel:
            return
        self.snapshot()
        L = self.level()
        L["instances"] = [o for o in L["instances"] if o["id"] not in self.sel]
        L["markers"] = [o for o in L["markers"] if o["id"] not in self.sel]
        self.sel = []
        self.refresh_all()

    def copy(self):
        self.clip = [copy.deepcopy(self.find_obj(i)) for i in self.sel if self.find_obj(i)]
        self.flash("Copiati %d oggetti" % len(self.clip))

    def paste(self, off=30):
        if not self.clip:
            return
        self.snapshot()
        new = []
        for o in self.clip:
            n = copy.deepcopy(o)
            n["x"] += off; n["y"] += off
            if self.is_marker(n):
                n["id"] = self.new_id(safe_name(n["type"].split(" ")[0]))
                self.level()["markers"].append(n)
            else:
                if n["block"] not in self.blocks:
                    continue
                n["id"] = self.new_id(n["block"])
                self.level()["instances"].append(n)
            new.append(n["id"])
        self.sel = new
        self.clip = [copy.deepcopy(self.find_obj(i)) for i in new]
        self.refresh_all()

    def duplicate(self):
        self.copy()
        self.paste()

    def nudge(self, dx, dy, e):
        if not self.sel:
            return
        k = 10 if (e.state & 0x0001) else 1
        self.snapshot()
        for i in self.sel:
            o = self.find_obj(i)
            o["x"] += dx * k; o["y"] += dy * k
        self.refresh_props(); self.render()

    def rotate(self, d, e):
        sel = [self.find_obj(i) for i in self.sel]
        sel = [o for o in sel if o and not self.is_marker(o)]
        if not sel:
            return
        self.snapshot()
        for o in sel:
            o["rotation"] = round((o["rotation"] + d) % 360, 2)
        self.refresh_props(); self.render()

    def flip(self, k):
        sel = [self.find_obj(i) for i in self.sel]
        sel = [o for o in sel if o and not self.is_marker(o)]
        if not sel:
            return
        self.snapshot()
        for o in sel:
            o[k] = not o[k]
        self.refresh_props(); self.render()

    def z_step(self, d):
        if not self.sel:
            return
        self.snapshot()
        for i in self.sel:
            o = self.find_obj(i)
            o["z"] += d
        self.refresh_all()

    def scale_sel(self, f):
        sel = [self.find_obj(i) for i in self.sel]
        sel = [o for o in sel if o and not self.is_marker(o)]
        if not sel:
            return
        if not self.drag or self.drag[0] != "scale":
            self.snapshot()
        for o in sel:
            o["scale_x"] = round(o["scale_x"] * f, 4)
            o["scale_y"] = round(o["scale_y"] * f, 4)
        self.refresh_props(); self.render()

    # ================================================================== proprieta'
    def refresh_props(self):
        o = self.find_obj(self.sel[0]) if len(self.sel) == 1 else None
        for k, e in self.props.items():
            st = "normal"
            val = ""
            if o is not None:
                if k == "nome":
                    val = o.get("name", o["id"]) if self.is_marker(o) else o["id"]
                elif k in o:
                    v = o[k]
                    val = ("%g" % v) if isinstance(v, float) else str(v)
                else:
                    st = "disabled"
            else:
                st = "disabled"
            if isinstance(e, ttk.Combobox):
                e.config(state="normal")
                e.set(val)
                e.config(state="readonly" if st == "normal" else "disabled")
            else:
                e.config(state="normal")
                e.delete(0, "end")
                e.insert(0, val)
                e.config(state=st)
        for k, v in self.flag_vars.items():
            v.set(bool(o.get(k, False)) if o is not None else False)
        self.note.delete("1.0", "end")
        if o is not None:
            self.note.insert("1.0", o.get("note", ""))

    def apply_prop(self, k):
        if len(self.sel) != 1:
            return
        o = self.find_obj(self.sel[0])
        if o is None:
            return
        raw = self.props[k].get().strip()
        if k == "nome":
            if self.is_marker(o):
                if raw and raw != o["name"]:
                    self.snapshot(); o["name"] = raw
            else:
                nid = safe_name(raw)
                if nid and nid != o["id"]:
                    if any(x["id"] == nid for x in self.all_objs()):
                        messagebox.showerror("Nome", "Esiste gia' un oggetto con questo nome.")
                        return
                    self.snapshot(); o["id"] = nid; self.sel = [nid]
            self.refresh_objs(); self.render()
            return
        if k not in o:
            return
        if k == "type":
            if raw != o["type"]:
                self.snapshot(); o["type"] = raw
            self.refresh_objs(); self.render()
            return
        try:
            v = float(raw)
        except ValueError:
            self.refresh_props()
            return
        if k == "z":
            v = int(v)
        if k in ("scale_x", "scale_y") and abs(v) < 0.001:
            return
        if o[k] != v:
            self.snapshot()
            o[k] = v
            self.refresh_objs(); self.render()

    def apply_flag(self, k):
        if len(self.sel) != 1:
            return
        o = self.find_obj(self.sel[0])
        if o is None or k not in o:
            self.refresh_props()
            return
        self.snapshot()
        o[k] = self.flag_vars[k].get()
        self.refresh_objs(); self.render()

    def on_note(self, e=None):
        if len(self.sel) == 1:
            o = self.find_obj(self.sel[0])
            if o is not None:
                o["note"] = self.note.get("1.0", "end").strip()
                self.dirty = True
                self.update_title()

    def refresh_objs(self):
        self.objs.delete(*self.objs.get_children())
        L = self.level()
        for o in sorted(L["markers"], key=lambda m: m["name"]):
            self.objs.insert("", "end", iid=o["id"], text="◆ %s  (%s)%s" % (o["name"], o["type"], "  [bloccato]" if o["locked"] else ""),
                             values=("",))
        for o in sorted(L["instances"], key=lambda i: -i["z"]):
            self.objs.insert("", "end", iid=o["id"], text="%s%s" % (o["id"], "  [bloccato]" if o["locked"] else ""),
                             values=(o["z"],))
        keep = [i for i in self.sel if self.objs.exists(i)]
        self._syncing = True
        self.objs.selection_set(keep)
        self._syncing = False

    def on_obj_pick(self, e=None):
        if getattr(self, "_syncing", False):
            return
        self.sel = list(self.objs.selection())
        self.refresh_props(); self.render()

    def refresh_all(self):
        self.refresh_levels()
        self.refresh_lib()
        self.refresh_objs()
        self.refresh_props()
        self.update_title()
        self.render()

    # ================================================================== vista
    def to_world(self, sx, sy):
        return self.ox + sx / self.zoom, self.oy + sy / self.zoom

    def to_scr(self, x, y):
        return (x - self.ox) * self.zoom, (y - self.oy) * self.zoom

    def fit(self):
        cw, ch = max(self.cv.winfo_width(), 100), max(self.cv.winfo_height(), 100)
        W, H = self.level()["size"]
        self.zoom = min(cw / W, ch / H) * 0.94
        self.ox = W / 2 - cw / 2 / self.zoom
        self.oy = H / 2 - ch / 2 / self.zoom
        self.render()

    def on_wheel(self, e, d):
        if e.state & 0x0004:
            self.scale_sel(1.05 if d > 0 else 1 / 1.05)
            return
        wx, wy = self.to_world(e.x, e.y)
        self.zoom = max(0.02, min(16.0, self.zoom * (1.2 if d > 0 else 1 / 1.2)))
        self.ox = wx - e.x / self.zoom
        self.oy = wy - e.y / self.zoom
        self.render()

    def _toggle(self, name):
        v = not getattr(self, name + "_on")
        setattr(self, name + "_on", v)
        getattr(self, name + "_var").set(v)
        self.render()

    def on_view_flags(self):
        self.grid_on = self.grid_var.get()
        self.snap_on = self.snap_var.get()
        self.coll_on = self.coll_var.get()
        try:
            self.grid = max(1, int(float(self.grid_e.get())))
        except ValueError:
            pass
        self.render()

    def toggle_help(self):
        self.help_on = not self.help_on
        self.render()

    # ================================================================== mouse
    def hit(self, sx, sy):
        """oggetto sotto il mouse: marcatori prima, poi i blocchi dal piu' davanti (pixel non trasparenti)"""
        wx, wy = self.to_world(sx, sy)
        for m in sorted(self.level()["markers"], key=lambda m: -m["z"]):
            if m["locked"]:
                continue
            x0, y0, x1, y1 = self.marker_box(m)
            pad = 6 / self.zoom
            if x0 - pad <= wx <= x1 + pad and y0 - pad <= wy <= y1 + pad:
                if m["w"] > 0 and m["h"] > 0 and m["type"] in ("inquadratura", "zona", "trigger"):
                    # i rettangoli grandi si prendono dal bordo o dall'etichetta
                    near = min(abs(wx - x0), abs(wx - x1), abs(wy - y0), abs(wy - y1)) < 10 / self.zoom
                    if not near and not (y0 - 22 / self.zoom <= wy <= y0 + 4 / self.zoom):
                        continue
                return m["id"]
        for it in sorted(self.level()["instances"], key=lambda i: -i["z"]):
            if it["locked"]:
                continue
            b = self.blocks[it["block"]]
            px, py = inst_inverse(it, b.size)(wx, wy)
            if 0 <= px < b.size[0] and 0 <= py < b.size[1]:
                if b.alpha.getpixel((int(px), int(py))) > 20:
                    return it["id"]
        return None

    def on_left(self, e):
        self.cv.focus_set()
        wx, wy = self.to_world(e.x, e.y)
        if self.mode and self.mode[0] == "place":
            self.snapshot()
            self.place(self.mode[1], wx, wy)
            if not (e.state & 0x0001):
                self.cancel_mode()
            self.refresh_objs(); self.refresh_props(); self.render()
            return
        oid = self.hit(e.x, e.y)
        if oid:
            if e.state & 0x0001:
                if oid in self.sel:
                    self.sel.remove(oid)
                else:
                    self.sel.append(oid)
            elif oid not in self.sel:
                self.sel = [oid]
            self.drag = ("move", wx, wy, {i: (self.find_obj(i)["x"], self.find_obj(i)["y"]) for i in self.sel}, False)
        else:
            if not (e.state & 0x0001):
                self.sel = []
            self.drag = ("box", e.x, e.y, e.x, e.y)
        self.refresh_objs(); self.refresh_props(); self.render()

    def on_pan_start(self, e):
        self.drag = ("pan", e.x, e.y, self.ox, self.oy)

    def on_drag(self, e):
        self.mouse = (e.x, e.y)
        d = self.drag
        if not d:
            self.render(light=True)
            return
        if d[0] == "pan":
            self.ox = d[3] - (e.x - d[1]) / self.zoom
            self.oy = d[4] - (e.y - d[2]) / self.zoom
            self.render()
        elif d[0] == "move":
            wx, wy = self.to_world(e.x, e.y)
            if not d[4]:
                self.snapshot()
                self.drag = d = (d[0], d[1], d[2], d[3], True)
            dx, dy = wx - d[1], wy - d[2]
            # aggancio: si calcola sul primo oggetto, gli altri lo seguono
            first = self.find_obj(self.sel[0])
            fx, fy = d[3][self.sel[0]]
            nx, ny = self.snap_pos(first, fx + dx, fy + dy, exclude=set(self.sel))
            dx, dy = nx - fx, ny - fy
            for i, (x0, y0) in d[3].items():
                o = self.find_obj(i)
                o["x"], o["y"] = round(x0 + dx, 1), round(y0 + dy, 1)
            self.render()
        elif d[0] == "box":
            self.drag = ("box", d[1], d[2], e.x, e.y)
            self.render()
        self.update_status()

    def on_release(self, e):
        d = self.drag
        self.drag = None
        if d and d[0] == "box":
            x0, x1 = sorted((d[1], d[3])); y0, y1 = sorted((d[2], d[4]))
            if x1 - x0 > 4 and y1 - y0 > 4:
                a0 = self.to_world(x0, y0); a1 = self.to_world(x1, y1)
                for o in self.all_objs():
                    if o["locked"]:
                        continue
                    bb = self.obj_box(o)
                    if bb[0] >= a0[0] and bb[2] <= a1[0] and bb[1] >= a0[1] and bb[3] <= a1[1] and o["id"] not in self.sel:
                        self.sel.append(o["id"])
        self.refresh_objs(); self.refresh_props(); self.render()

    def on_motion(self, e):
        self.mouse = (e.x, e.y)
        if self.mode:
            self.render(light=True)
        self.update_status()

    # ================================================================== aggancio
    def obj_box(self, o):
        if self.is_marker(o):
            return self.marker_box(o)
        return bbox(inst_corners(o, self.blocks[o["block"]].size))

    def marker_box(self, m):
        if m["type"] == "astronauta (scala)":
            h = m["h"] or 170
            return [m["x"] - h * 0.18, m["y"] - h, m["x"] + h * 0.18, m["y"]]
        if m["w"] > 0 and m["h"] > 0:
            return [m["x"] - m["w"] / 2, m["y"] - m["h"] / 2, m["x"] + m["w"] / 2, m["y"] + m["h"] / 2]
        return [m["x"] - 8, m["y"] - 8, m["x"] + 8, m["y"] + 8]

    def snap_pos(self, o, x, y, exclude=()):
        """posizione agganciata: bordi degli altri blocchi (A), altrimenti griglia (G)"""
        old = (o["x"], o["y"])
        o["x"], o["y"] = x, y
        bb = self.obj_box(o)
        o["x"], o["y"] = old
        dx = dy = None
        if self.snap_on:
            tol = 10 / self.zoom
            bestx, besty = tol, tol
            for p in self.all_objs():
                if p["id"] in exclude or p["id"] == o["id"]:
                    continue
                q = self.obj_box(p)
                for a in (bb[0], bb[2]):
                    for b in (q[0], q[2]):
                        if abs(b - a) < bestx:
                            bestx, dx = abs(b - a), b - a
                for a in (bb[1], bb[3]):
                    for b in (q[1], q[3]):
                        if abs(b - a) < besty:
                            besty, dy = abs(b - a), b - a
        if self.grid_on:
            g = self.grid
            if dx is None:
                dx = round(bb[0] / g) * g - bb[0]
            if dy is None:
                dy = round(bb[1] / g) * g - bb[1]
        return round(x + (dx or 0), 1), round(y + (dy or 0), 1)

    # ================================================================== disegno
    def inst_image(self, it, b):
        """immagine dell'oggetto alla scala dello schermo (solo la parte visibile se non e' ruotato)"""
        z = self.zoom
        sx, sy = abs(it["scale_x"]) * z, abs(it["scale_y"]) * z
        w, h = b.size
        tw, th = max(1, int(round(w * sx))), max(1, int(round(h * sy)))
        cw, ch = self.cv.winfo_width(), self.cv.winfo_height()
        if it["rotation"] % 360 == 0:
            cx, cy = self.to_scr(it["x"], it["y"])
            left, top = cx - tw / 2, cy - th / 2
            vx0, vy0 = max(0, left), max(0, top)
            vx1, vy1 = min(cw, left + tw), min(ch, top + th)
            if vx1 <= vx0 or vy1 <= vy0:
                return None, 0, 0
            # parte visibile in coordinate dell'immagine (tenendo conto degli specchi)
            u0, u1 = (vx0 - left) / sx, (vx1 - left) / sx
            v0, v1 = (vy0 - top) / sy, (vy1 - top) / sy
            if it["flip_h"]:
                u0, u1 = w - u1, w - u0
            if it["flip_v"]:
                v0, v1 = h - v1, h - v0
            box = (max(0, int(math.floor(u0))), max(0, int(math.floor(v0))), min(w, int(math.ceil(u1))), min(h, int(math.ceil(v1))))
            key = (it["block"], box, round(sx, 4), round(sy, 4), it["flip_h"], it["flip_v"])
            im = self._cache.get(key)
            if im is None:
                c = b.img.crop(box)
                if it["flip_h"]:
                    c = c.transpose(Image.FLIP_LEFT_RIGHT)
                if it["flip_v"]:
                    c = c.transpose(Image.FLIP_TOP_BOTTOM)
                c = c.resize((max(1, int(round(c.size[0] * sx))), max(1, int(round(c.size[1] * sy)))),
                             Image.BILINEAR if z < 2 else Image.NEAREST)
                im = ImageTk.PhotoImage(c)
                if len(self._cache) > 300:
                    self._cache.clear()
                self._cache[key] = im
            # angolo in alto a sinistra della parte visibile
            bx0 = box[0] if not it["flip_h"] else w - box[2]
            by0 = box[1] if not it["flip_v"] else h - box[3]
            return im, left + bx0 * sx, top + by0 * sy
        key = (it["block"], "rot", round(sx, 4), round(sy, 4), it["flip_h"], it["flip_v"], it["rotation"])
        im = self._cache.get(key)
        if im is None:
            if tw * th > 25e6:
                return None, 0, 0
            c = b.img
            if it["flip_h"]:
                c = c.transpose(Image.FLIP_LEFT_RIGHT)
            if it["flip_v"]:
                c = c.transpose(Image.FLIP_TOP_BOTTOM)
            c = c.resize((tw, th), Image.BILINEAR).rotate(-it["rotation"], expand=True, resample=Image.BICUBIC)
            im = ImageTk.PhotoImage(c)
            self._cache[key] = im
        cx, cy = self.to_scr(it["x"], it["y"])
        return im, cx - im.width() / 2, cy - im.height() / 2

    def render(self, light=False):
        c = self.cv
        c.delete("all")
        self._imgs = []
        if not self.levels:
            return
        L = self.level()
        cw, ch = c.winfo_width(), c.winfo_height()
        W, H = L["size"]
        x0, y0 = self.to_scr(0, 0)
        x1, y1 = self.to_scr(W, H)
        c.create_rectangle(x0, y0, x1, y1, fill=L["background"], outline="#8a96a3", width=2)
        if self.grid_on and self.grid * self.zoom >= 6:
            g = self.grid
            step = g
            while step * self.zoom < 12:
                step *= 2
            gx0 = max(0, math.floor(self.ox / step) * step)
            gx1 = min(W, self.ox + cw / self.zoom)
            gy0 = max(0, math.floor(self.oy / step) * step)
            gy1 = min(H, self.oy + ch / self.zoom)
            x = gx0
            while x <= gx1:
                sx, _ = self.to_scr(x, 0)
                c.create_line(sx, max(0, y0), sx, min(ch, y1), fill="#000000", stipple="gray12")
                x += step
            y = gy0
            while y <= gy1:
                _, sy = self.to_scr(0, y)
                c.create_line(max(0, x0), sy, min(cw, x1), sy, fill="#000000", stipple="gray12")
                y += step
        for it in sorted(L["instances"], key=lambda i: i["z"]):
            b = self.blocks.get(it["block"])
            if not b:
                continue
            im, px, py = self.inst_image(it, b)
            if im is not None:
                self._imgs.append(im)
                c.create_image(px, py, image=im, anchor="nw")
        if self.coll_on:
            for it in L["instances"]:
                b = self.blocks[it["block"]]
                if not b.shapes or not it["collide"]:
                    continue
                f = inst_matrix(it, b.size)
                for s in b.shapes:
                    pts = [self.to_scr(*f(*p)) for p in s["points"]]
                    if len(pts) < 2:
                        continue
                    col = TAG_COL.get(s["tag"], "#ffffff")
                    flat = [v for p in pts for v in p]
                    if s["closed"] and len(pts) >= 3:
                        c.create_polygon(*flat, fill=col, stipple="gray12", outline=col, width=2)
                    else:
                        c.create_line(*flat, fill=col, width=2)
        for m in L["markers"]:
            self.draw_marker(m)
        for oid in self.sel:
            o = self.find_obj(oid)
            if o is None:
                continue
            if self.is_marker(o):
                bb = self.marker_box(o)
                p0, p1 = self.to_scr(bb[0], bb[1]), self.to_scr(bb[2], bb[3])
                c.create_rectangle(p0[0] - 3, p0[1] - 3, p1[0] + 3, p1[1] + 3, outline="#ffd60a", dash=(4, 3), width=2)
            else:
                pts = [self.to_scr(*p) for p in inst_corners(o, self.blocks[o["block"]].size)]
                c.create_polygon(*[v for p in pts for v in p], fill="", outline="#ffd60a", dash=(5, 3), width=2)
        if self.mode and self.mode[0] == "place":
            b = self.blocks.get(self.mode[1])
            if b:
                wx, wy = self.to_world(*self.mouse)
                ghost = self.norm_inst({"id": "_", "block": b.id, "x": wx, "y": wy})
                gx, gy = self.snap_pos(ghost, wx, wy)
                ghost["x"], ghost["y"] = gx, gy
                im, px, py = self.inst_image(ghost, b)
                if im is not None:
                    self._imgs.append(im)
                    c.create_image(px, py, image=im, anchor="nw")
                pts = [self.to_scr(*p) for p in inst_corners(ghost, b.size)]
                c.create_polygon(*[v for p in pts for v in p], fill="", outline="#64d2ff", dash=(3, 3))
        if self.drag and self.drag[0] == "box":
            _, ax, ay, bx, by = self.drag
            c.create_rectangle(ax, ay, bx, by, outline="#64d2ff", dash=(3, 3))
        if self.help_on:
            c.create_rectangle(14, 14, 860, 250, fill="#11141a", outline="#c08a00")
            c.create_text(28, 26, anchor="nw", fill="#e8edf2", font=("Consolas", 10), text="COMANDI\n" + HELP)
        self.update_status()

    def draw_marker(self, m):
        c = self.cv
        col = MARKER_COL.get(m["type"], "#c7c7cc")
        x, y = self.to_scr(m["x"], m["y"])
        if m["type"] == "astronauta (scala)":
            h = (m["h"] or 170) * self.zoom
            c.create_oval(x - h * 0.11, y - h, x + h * 0.11, y - h * 0.78, fill=col, outline="")
            c.create_rectangle(x - h * 0.15, y - h * 0.78, x + h * 0.15, y - h * 0.32, fill=col, outline="")
            c.create_rectangle(x - h * 0.13, y - h * 0.32, x - h * 0.02, y, fill=col, outline="")
            c.create_rectangle(x + h * 0.02, y - h * 0.32, x + h * 0.13, y, fill=col, outline="")
            c.create_text(x, y - h - 10, text="%s (%d px)" % (m["name"], m["h"] or 170), fill=col, font=("Segoe UI", 8))
            return
        if m["w"] > 0 and m["h"] > 0:
            bb = self.marker_box(m)
            p0, p1 = self.to_scr(bb[0], bb[1]), self.to_scr(bb[2], bb[3])
            c.create_rectangle(p0[0], p0[1], p1[0], p1[1], outline=col, dash=(8, 4), width=2)
            c.create_text(p0[0] + 4, p0[1] - 4, anchor="sw", text="%s  [%s]" % (m["name"], m["type"]), fill=col,
                          font=("Segoe UI", 9, "bold"))
            return
        r = 8
        c.create_polygon(x, y - r, x + r, y, x, y + r, x - r, y, fill=col, outline="#000000")
        c.create_text(x + 12, y, anchor="w", text="%s  [%s]" % (m["name"], m["type"]), fill=col, font=("Segoe UI", 9, "bold"))

    def update_status(self):
        if not self.levels:
            return
        wx, wy = self.to_world(*self.mouse)
        L = self.level()
        txt = "x %.0f   y %.0f     zoom %d%%     livello \"%s\" %dx%d     oggetti %d     selezionati %d" % (
            wx, wy, round(self.zoom * 100), L["name"], L["size"][0], L["size"][1], len(L["instances"]) + len(L["markers"]),
            len(self.sel))
        fl = getattr(self, "_flash", None)
        if fl and time.time() < fl[1]:
            txt += "      >>> " + fl[0]
        self.status.config(text=txt)

    # ================================================================== esportazione
    def preview(self, L, max_w=2400, coll=True):
        W, H = L["size"]
        k = min(1.0, max_w / W)
        im = Image.new("RGBA", (max(1, int(W * k)), max(1, int(H * k))), L["background"])
        for it in sorted(L["instances"], key=lambda i: i["z"]):
            b = self.blocks[it["block"]]
            c = b.img
            if it["flip_h"]:
                c = c.transpose(Image.FLIP_LEFT_RIGHT)
            if it["flip_v"]:
                c = c.transpose(Image.FLIP_TOP_BOTTOM)
            tw, th = max(1, int(round(b.size[0] * abs(it["scale_x"]) * k))), max(1, int(round(b.size[1] * abs(it["scale_y"]) * k)))
            c = c.resize((tw, th), Image.LANCZOS)
            if it["rotation"] % 360:
                c = c.rotate(-it["rotation"], expand=True, resample=Image.BICUBIC)
            self._paste_clip(im, c, int(round(it["x"] * k - c.size[0] / 2)), int(round(it["y"] * k - c.size[1] / 2)))
        d = ImageDraw.Draw(im)
        if coll:
            for it in L["instances"]:
                b = self.blocks[it["block"]]
                if not it["collide"]:
                    continue
                f = inst_matrix(it, b.size)
                for s in b.shapes:
                    pts = [(q[0] * k, q[1] * k) for q in (f(*p) for p in s["points"])]
                    if len(pts) < 2:
                        continue
                    col = TAG_COL.get(s["tag"], "#ffffff")
                    if s["closed"] and len(pts) >= 3:
                        d.line(pts + [pts[0]], fill=col, width=3)
                    else:
                        d.line(pts, fill=col, width=3)
            for m in L["markers"]:
                col = MARKER_COL.get(m["type"], "#c7c7cc")
                bb = [v * k for v in self.marker_box(m)]
                d.rectangle(bb, outline=col, width=3)
                d.text((bb[0] + 3, bb[1] - 12), "%s [%s]" % (m["name"], m["type"]), fill=col)
        return im.convert("RGB")

    def _paste_clip(self, dst, src, x, y):
        sx0, sy0 = max(0, -x), max(0, -y)
        sx1, sy1 = min(src.size[0], dst.size[0] - x), min(src.size[1], dst.size[1] - y)
        if sx1 <= sx0 or sy1 <= sy0:
            return
        dst.alpha_composite(src.crop((sx0, sy0, sx1, sy1)), (x + sx0, y + sy0))

    def summary(self, data):
        out = ["PACCHETTO LIVELLI PER CLAUDE - Space Exploration", "esportato %s" % data["saved"], "",
               "Coordinate: " + data["units"] + ".", "Trasformazione: " + data["transform"] + ".", "",
               "BLOCCHI (%d)" % len(data["blocks"])]
        for b in data["blocks"]:
            out.append("  - %s: %s (%dx%d), %s" % (b["id"], b["file"], b["size"][0], b["size"][1],
                                                  ("%d forme di collisione" % len(b["collisions"])) if b["collisions"] else "senza collisioni"))
            for s in b["collisions"]:
                out.append("      * %s [%s, %s, %d punti]%s" % (s["name"], s["tag"], "chiusa" if s["closed"] else "aperta",
                                                              len(s["points"]), ("  nota: " + s["note"]) if s["note"] else ""))
        for i, L in enumerate(data["levels"]):
            out += ["", "LIVELLO %d: %s  (%dx%d px, sfondo %s)  anteprima: anteprime/%s.png" % (
                i + 1, L["name"], L["size"][0], L["size"][1], L["background"], safe_name(L["name"]))]
            if L["note"]:
                out.append("  nota: " + L["note"])
            out.append("  oggetti dal piu' dietro al piu' davanti:")
            for it in L["instances"]:
                fl = []
                if it["flip_h"]:
                    fl.append("specchiato X")
                if it["flip_v"]:
                    fl.append("specchiato Y")
                if it["parallax"] != 1:
                    fl.append("parallasse %g" % it["parallax"])
                if not it["collide"]:
                    fl.append("senza collisioni")
                out.append("    - %s = %s  centro (%g, %g)  scala %g x %g  rot %g  z %d  bbox %s%s%s" % (
                    it["id"], it["block"], it["x"], it["y"], it["scale_x"], it["scale_y"], it["rotation"], it["z"],
                    it["bbox"], ("  [" + ", ".join(fl) + "]") if fl else "", ("  nota: " + it["note"]) if it["note"] else ""))
            if L["markers"]:
                out.append("  marcatori:")
                for m in L["markers"]:
                    sz = ("  %gx%g" % (m["w"], m["h"])) if (m["w"] or m["h"]) else ""
                    out.append("    - %s [%s]  (%g, %g)%s%s" % (m["name"], m["type"], m["x"], m["y"], sz,
                                                             ("  nota: " + m["note"]) if m["note"] else ""))
        return "\n".join(out) + "\n"

    def export(self):
        if not self.proj_path:
            if not self.save():
                return
        else:
            self.save()
        base = self.proj_dir()
        stem = os.path.splitext(os.path.splitext(os.path.basename(self.proj_path))[0])[0]
        p = filedialog.asksaveasfilename(title="Esporta pacchetto per Claude", defaultextension=".zip",
                                         initialdir=base, initialfile="%s_per_Claude_%s.zip" % (stem, time.strftime("%Y%m%d_%H%M")),
                                         filetypes=[("Zip", "*.zip")])
        if not p:
            return
        data = self.project_data(for_export=True)
        try:
            with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("livelli.json", json.dumps(data, ensure_ascii=False, indent=1))
                z.writestr("LEGGIMI_PER_CLAUDE.txt", self.summary(data))
                for b in data["blocks"]:
                    z.write(os.path.join(base, b["file"]), b["file"])
                    if b["collisions_file"]:
                        z.write(os.path.join(base, b["collisions_file"]), b["collisions_file"])
                for L in self.levels:
                    buf = io.BytesIO()
                    self.preview(L).save(buf, "PNG")
                    z.writestr("anteprime/%s.png" % safe_name(L["name"]), buf.getvalue())
        except Exception as ex:
            messagebox.showerror("Editor livelli", "Esportazione non riuscita:\n%s" % ex)
            return
        self.flash("Pacchetto pronto: %s  (allegalo nella chat)" % p)
        messagebox.showinfo("Editor livelli", "Pacchetto pronto:\n%s\n\nAllegalo nella chat con Claude." % p)


def main():
    root = tk.Tk()
    LevelEditor(root, sys.argv[1] if len(sys.argv) > 1 else None)
    root.mainloop()


if __name__ == "__main__":
    main()
