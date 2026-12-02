# -*- coding: utf-8 -*-
"""
EDITOR DEI LIVELLI - Space Exploration (KAIMAN)

Apri un PACCHETTO (un livello del gioco preparato da Claude, es. Patus) e sposta gli oggetti con il mouse: le loro
collisioni vanno con loro. "Riporta nel gioco" scrive gli spostamenti nel codice del gioco (con una copia di
sicurezza prima); quello che non si puo' riportare da solo finisce nel file per Claude.
Puoi anche costruire livelli nuovi con le tue immagini (Blocchi) e i segnaposto.

Avvio:   python editor_livelli.py [pacchetto.livelli.json | pacchetto.zip]
Serve:   Python 3 con Pillow e numpy; editor_collisioni.py, kaiman_ui.py, kaiman_geo.py, riporta_nel_gioco.py accanto.

COMANDI
  Oggetti        clic: scegli (MAIUSC: aggiungi)    trascina: sposta (le collisioni e chi lo segue vanno con lui)
                 trascina sul vuoto: scegli con un rettangolo    doppio clic: collisioni dell'oggetto
                 frecce: 1 px (MAIUSC 10 px)    CTRL+rotellina: grandezza    Q / E: ruota    X / Y: specchia
                 PAG SU / PAG GIU': avanti / dietro    CANC: togli    CTRL+C CTRL+V CTRL+D: copia, incolla, duplica
                 R: torna com'era nel gioco
  Vista          rotellina: zoom    tasto destro o centrale trascinando (o SPAZIO): sposta la vista
                 0: tutto il livello    F: inquadra la selezione    striscia in basso: clic per andare li'
                 K collisioni    G griglia    A aggancio ai bordi    M segnaposto    H questo aiuto
  File           CTRL+S salva    CTRL+Z annulla    CTRL+Y ripeti
"""
import copy
import io
import json
import math
import os
import re
import shutil
import sys
import time
import zipfile

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, colorchooser
except ImportError:
    print("Manca tkinter: reinstalla Python da python.org (con l'opzione tcl/tk).")
    sys.exit(1)
try:
    from PIL import Image, ImageTk, ImageDraw
except ImportError:
    try:
        from tkinter import messagebox
        r = tk.Tk()
        r.withdraw()
        messagebox.showerror("Editor livelli", "Manca Pillow.\nApri il prompt dei comandi e scrivi:\n\npip install pillow")
    except Exception:
        print("Manca Pillow: pip install pillow")
    sys.exit(1)

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import kaiman_ui as ui            # noqa: E402
import kaiman_geo as geo          # noqa: E402
import riporta_nel_gioco as R     # noqa: E402
import importlib                  # noqa: E402
try:
    import editor_collisioni as EC
except Exception:
    EC = None

FORMAT = "kaiman-livelli"
VERSION = 2
GAME_W, GAME_H = 1152, 648
PKG_DIR = os.path.join(HERE, "pacchetti")
CONF = os.path.join(os.environ.get("APPDATA", HERE), "KAIMAN", "editor_livelli.json")
MARKER_TYPES = ["partenza", "uscita", "punto di salvataggio", "personaggio", "oggetto", "nemico", "trigger", "zona",
                "limite", "inquadratura", "astronauta (scala)", "altro"]
MARKER_COL = {"partenza": "#4cc97c", "uscita": "#f0a43a", "personaggio": "#4aa8ff", "oggetto": "#ffd23f",
              "nemico": "#ff5a4f", "trigger": "#c58bff", "zona": "#5fe0e6", "punto di salvataggio": "#7bf0a8",
              "inquadratura": "#e8f0ec", "astronauta (scala)": "#ff7fa8", "limite": "#ff9f43", "altro": "#c7cfcb"}
DEFAULT_LAYERS = [{"id": "oggetti", "name": "Oggetti", "visible": True, "locked": False},
                  {"id": "segnaposto", "name": "Segnaposto", "visible": True, "locked": False}]
FREE = {"x": True, "y": True, "scala": True, "ruota": True, "specchia": True}
BLOCK_KEYS = ("id", "file", "size", "collisions_file", "note", "collisions")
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
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return [min(xs), min(ys), max(xs), max(ys)]


class Block:
    """immagine della libreria con le sue collisioni (e le versioni rimpicciolite per disegnarla in fretta)"""

    def __init__(self, bid, path, note=""):
        self.id = bid
        self.path = path
        self.note = note
        im = Image.open(path)
        im.load()
        self.img = im.convert("RGBA")
        self.size = self.img.size
        self._alpha = None
        self.pyr = [self.img]
        self.shapes = []
        self.outl = []
        self.thumbs = {}
        self.extra = {}          # voci in piu' del pacchetto (es. "larghezza", "nuovo", "superficie"): si risalvano uguali
        self.load_collisions()

    def alpha(self):
        if self._alpha is None:
            self._alpha = self.img.getchannel("A")
        return self._alpha

    def level(self, L):
        while len(self.pyr) <= L:
            a = self.pyr[-1]
            if min(a.size) < 4:
                return a
            self.pyr.append(a.reduce(2))
        return self.pyr[L]

    def coll_path(self):
        return os.path.splitext(self.path)[0] + ".collisioni.json"

    def load_collisions(self):
        self.shapes, self.outl = [], []
        p = self.coll_path()
        if os.path.exists(p):
            try:
                d = json.load(open(p, encoding="utf-8"))
                for s in d.get("shapes", []):
                    sh = geo.shape_load(s)
                    self.shapes.append(sh)
                    self.outl.append(geo.outline(sh, 4.0))
            except Exception:
                pass

    def thumb(self, n):
        if n not in self.thumbs:
            k = max(0, int(math.log2(max(1.0, max(self.size) / (n * 2)))))
            t = self.level(k).copy()
            t.thumbnail((n, n), Image.LANCZOS)
            bg = Image.new("RGBA", (n, n), ui.rgba(ui.G750, 255))
            bg.alpha_composite(t, ((n - t.size[0]) // 2, (n - t.size[1]) // 2))
            self.thumbs[n] = ImageTk.PhotoImage(bg)
        return self.thumbs[n]


def load_conf():
    try:
        return json.load(open(CONF, encoding="utf-8"))
    except Exception:
        return {}


def save_conf(c):
    try:
        os.makedirs(os.path.dirname(CONF), exist_ok=True)
        json.dump(c, open(CONF, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    except Exception:
        pass


class LevelEditor:
    def __init__(self, root, project=None):
        self.root = root
        self.proj_path = None
        self.pkg = {}
        self.blocks = {}
        self.block_order = []
        self.levels = []
        self.cur = 0
        self.sel = []
        self.zoom = 0.5
        self.ox, self.oy = -100.0, -100.0
        self.undo, self.redo = [], []
        self.dirty = False
        self.mode = None
        self.drag = None
        self.clip = []
        self.space = False
        self.grid_on = tk.BooleanVar(value=False)
        self.snap_on = tk.BooleanVar(value=True)
        self.coll_on = tk.BooleanVar(value=True)
        self.mark_on = tk.BooleanVar(value=True)
        self.free_var = tk.BooleanVar(value=False)
        self.grid = 16
        self.help_on = False
        self.mouse = (0, 0)
        self.hover = None
        self.tab = "oggetti"
        self.search = tk.StringVar()
        self._cache = {}
        self._imgs = []
        self._mini = None
        self._mini_job = None
        self._mini_k = None
        self._help_img = None
        self._home = None
        self._render_job = None
        self.conf = load_conf()
        self._build()
        if not project:
            # (2/12/2026, Matteo) all'avvio si ritrova davanti il livello: l'ultimo pacchetto aperto, se no il primo (Patus)
            last = self.conf.get("ultimo")
            if last and os.path.exists(last):
                project = last
            else:
                pk = [q for q in self.packages() if os.path.dirname(os.path.abspath(q)).startswith(os.path.abspath(PKG_DIR))]
                project = pk[0] if pk else None
        if project and os.path.exists(project):
            self.new_project(ask=False)
            self.root.after(60, lambda: self.open_any(project))
        else:
            self.new_project(ask=False)
            self.root.after(80, self.show_home)

    # ================================================================== interfaccia
    def _build(self):
        r = self.root
        px = ui.px
        sw, sh = r.winfo_screenwidth(), r.winfo_screenheight()
        r.geometry("%dx%d" % (min(px(1600), int(sw * 0.94)), min(px(920), int(sh * 0.9))))
        r.minsize(px(1180), px(640))
        r.configure(bg=ui.BG)
        r.protocol("WM_DELETE_WINDOW", self.on_close)
        ui.dark_titlebar(r)

        _, self.subtitle, right = ui.header(r, "Editor livelli", "")
        ttk.Button(right, text="Pacchetti", style="Top.TButton", command=self.show_home).pack(side="left", padx=(0, px(6)))
        ttk.Button(right, text="Apri...", style="Top.TButton", command=self.ask_open).pack(side="left", padx=(0, px(6)))
        b = ttk.Button(right, text="Salva", style="TopAccent.TButton", command=self.save)
        b.pack(side="left", padx=(0, px(14)))
        ui.Tip(b, "CTRL+S")
        self.game_btn = ttk.Button(right, text="Riporta nel gioco", style="Top.TButton", command=self.riporta)
        self.game_btn.pack(side="left", padx=(0, px(6)))
        ui.Tip(self.game_btn, "Scrive nel codice del gioco gli spostamenti degli oggetti collegati (con una copia di sicurezza prima)")
        b = ttk.Button(right, text="Pacchetto per Claude", style="Top.TButton", command=self.export)
        b.pack(side="left", padx=(0, px(6)))
        ui.Tip(b, "Uno zip con tutto (immagini, collisioni, posizioni, modifiche) da allegare nella chat")
        ui.icon_button(right, "help", self.toggle_help, "Comandi (H)", style="TopIcon.TButton", text="?").pack(side="left")

        body = tk.Frame(r, bg=ui.BG)
        body.pack(fill="both", expand=True, padx=px(12), pady=(0, px(4)))
        left = ui.Panel(body, width=px(292))
        left.pack(side="left", fill="y", padx=(0, px(10)))
        left.pack_propagate(False)
        right_p = ui.Panel(body, width=px(316))
        right_p.pack(side="right", fill="y", padx=(px(10), 0))
        right_p.pack_propagate(False)
        main = ui.Panel(body, fill=ui.PANEL2, pad=6)
        main.pack(side="left", fill="both", expand=True)
        self.main_body = main.body

        tb = tk.Frame(main.body, bg=ui.PANEL2)
        tb.pack(side="top", fill="x", pady=(0, px(6)))
        self.level_cb = ttk.Combobox(tb, state="readonly", width=26)
        self.level_cb.pack(side="left")
        self.level_cb.bind("<<ComboboxSelected>>", self.on_level_pick)
        ui.Tip(self.level_cb, "Livello (o stanza) del pacchetto")
        lv_menu = ui.icon_button(tb, "sliders", self.level_menu, "Livello: nuovo, duplica, proprieta', elimina", "Row.TButton", "...")
        lv_menu.pack(side="left", padx=(px(4), 0))
        self._lv_menu_btn = lv_menu
        zf = tk.Frame(tb, bg=ui.PANEL2)
        zf.pack(side="right")
        ui.icon_button(zf, "zoom_out", lambda: self.zoom_at(None, None, 1 / 1.25), "Zoom indietro", "Row.TButton", "-").pack(side="left")
        self.zoom_lbl = tk.Label(zf, text="", bg=ui.PANEL2, fg=ui.FG2, font=ui.F["mono"], width=6)
        self.zoom_lbl.pack(side="left")
        ui.icon_button(zf, "zoom_in", lambda: self.zoom_at(None, None, 1.25), "Zoom avanti", "Row.TButton", "+").pack(side="left")
        ui.icon_button(zf, "fit", self.fit, "Tutto il livello (0)", "Row.TButton", "[]").pack(side="left", padx=(px(2), px(10)))
        for text, var, tip in (("Segnaposto", self.mark_on, "M"), ("Collisioni", self.coll_on, "K"),
                               ("Aggancio", self.snap_on, "A: ai bordi degli altri oggetti (ALT: senza)"),
                               ("Griglia", self.grid_on, "G")):
            t = ui.Toggle(tb, text, var, self.render, bg=ui.PANEL2)
            t.pack(side="right", padx=(0, px(12)))
            ui.Tip(t, tip)

        self.cv = tk.Canvas(main.body, bg=ui.CANVAS_BG, highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
        self.mini = tk.Canvas(main.body, bg=ui.FIELD, highlightthickness=0, height=px(58), cursor="hand2")
        self.mini.pack(fill="x", pady=(px(6), 0))
        self.toast = ui.Toast(self.cv)

        self.status = tk.Label(r, text="", bg=ui.BG, fg=ui.MUTED, font=ui.F["small"], anchor="w")
        self.status.pack(side="bottom", fill="x", padx=px(16), pady=(0, px(8)))
        self.coords = tk.Label(self.status, text="", bg=ui.BG, fg=ui.FG2, font=ui.F["mono"], anchor="e")
        self.coords.pack(side="right")

        self._build_left(left.body)
        self._build_right(right_p.body)
        self._bind()

    def _build_left(self, p):
        px = ui.px
        bg = ui.PANEL
        self.tabs = ui.Segmented(p, [("oggetti", "Oggetti", "Gli oggetti del livello"),
                                     ("blocchi", "Blocchi", "Le immagini da mettere nel livello")],
                                 self.set_tab, bg=bg, value="oggetti")
        self.tabs.pack(anchor="w", pady=(0, px(10)))
        # --- oggetti: strati + elenco
        self.tab_obj = tk.Frame(p, bg=bg)
        self.tab_obj.pack(fill="both", expand=True)
        ui.section(self.tab_obj, "Strati")
        self.layers_cv = tk.Canvas(self.tab_obj, bg=bg, highlightthickness=0, height=px(30))
        self.layers_cv.pack(fill="x")
        self.layers_cv.bind("<Button-1>", self._layers_click)
        ui.hline(self.tab_obj, pady=8)
        ui.section(self.tab_obj, "Oggetti")
        sf = tk.Frame(self.tab_obj, bg=bg)
        sf.pack(fill="x", pady=(0, px(6)))
        tk.Label(sf, text=ui.icon("zoom") or "?", bg=bg, fg=ui.MUTED, font=ui.F["icon_s"]).pack(side="left", padx=(0, px(6)))
        e = ttk.Entry(sf, textvariable=self.search)
        e.pack(side="left", fill="x", expand=True)
        ui.Tip(e, "Cerca per nome")
        self.search.trace_add("write", lambda *_: self.refresh_objs())
        lf = tk.Frame(self.tab_obj, bg=ui.FIELD, highlightthickness=1, highlightbackground=ui.LINE)
        lf.pack(fill="both", expand=True)
        self.objs_cv = tk.Canvas(lf, bg=ui.FIELD, highlightthickness=0)
        self.objs_cv.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.objs_cv.yview)
        sb.pack(side="right", fill="y")
        self.objs_cv.configure(yscrollcommand=sb.set)
        self.objs_cv.bind("<Button-1>", self._objs_click)
        self.objs_cv.bind("<Double-Button-1>", self._objs_double)
        self.objs_cv.bind("<MouseWheel>", lambda e: self.objs_cv.yview_scroll(int(-e.delta / 120), "units"))
        self.objs_cv.bind("<Configure>", lambda e: self.refresh_objs())
        row = tk.Frame(self.tab_obj, bg=bg)
        row.pack(fill="x", pady=(px(6), 0))
        ttk.Button(row, text="+ Segnaposto", command=self.marker_menu).pack(side="left")
        ttk.Button(row, text="Togli", style="Ghost.TButton", command=self.delete_sel).pack(side="right")
        # --- blocchi
        self.tab_blk = tk.Frame(p, bg=bg)
        ui.section(self.tab_blk, "Immagini del progetto")
        tk.Label(self.tab_blk, text="Clic su un'immagine e poi nel livello per metterla.\nDoppio clic: le sue collisioni.",
                 bg=bg, fg=ui.MUTED, font=ui.F["small"], justify="left", anchor="w").pack(fill="x", pady=(0, px(6)))
        lf = tk.Frame(self.tab_blk, bg=ui.FIELD, highlightthickness=1, highlightbackground=ui.LINE)
        lf.pack(fill="both", expand=True)
        self.lib_cv = tk.Canvas(lf, bg=ui.FIELD, highlightthickness=0)
        self.lib_cv.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.lib_cv.yview)
        sb.pack(side="right", fill="y")
        self.lib_cv.configure(yscrollcommand=sb.set)
        self.lib_cv.bind("<Button-1>", self._lib_click)
        self.lib_cv.bind("<Double-Button-1>", self._lib_double)
        self.lib_cv.bind("<MouseWheel>", lambda e: self.lib_cv.yview_scroll(int(-e.delta / 120), "units"))
        self.lib_cv.bind("<Configure>", lambda e: self.refresh_lib())
        row = tk.Frame(self.tab_blk, bg=bg)
        row.pack(fill="x", pady=(px(6), 0))
        ttk.Button(row, text="+ Aggiungi immagini", command=self.add_blocks).pack(side="left")
        ttk.Button(row, text="Rimuovi", style="Ghost.TButton", command=self.remove_block).pack(side="right")
        self.lib_sel = None

    def _build_right(self, p):
        px = ui.px
        bg = ui.PANEL
        self.empty_box = tk.Frame(p, bg=bg)
        tk.Label(self.empty_box, text="Niente di scelto", bg=bg, fg=ui.FG, font=ui.F["sec"], anchor="w").pack(fill="x")
        tk.Label(self.empty_box, text="Clic su un oggetto nel livello o nell'elenco a sinistra.\n\nGli oggetti collegati al "
                 "gioco (simbolo della catena) si riportano nel codice con \"Riporta nel gioco\".",
                 bg=bg, fg=ui.MUTED, font=ui.F["small"], justify="left", anchor="w", wraplength=px(280)).pack(fill="x", pady=(px(4), 0))
        self.lvl_info = tk.Label(self.empty_box, text="", bg=bg, fg=ui.FG2, font=ui.F["small"], justify="left", anchor="w",
                                 wraplength=px(280))
        self.lvl_info.pack(fill="x", pady=(px(16), 0))

        self.props_box = tk.Frame(p, bg=bg)
        top = tk.Frame(self.props_box, bg=bg)
        top.pack(fill="x")
        self.p_thumb = tk.Label(top, bg=bg)
        self.p_thumb.pack(side="left", padx=(0, px(10)))
        tb = tk.Frame(top, bg=bg)
        tb.pack(side="left", fill="x", expand=True)
        self.p_title = tk.Label(tb, text="", bg=bg, fg=ui.FG, font=ui.F["sec"], anchor="w", justify="left", wraplength=px(210))
        self.p_title.pack(fill="x")
        self.p_sub = tk.Label(tb, text="", bg=bg, fg=ui.MUTED, font=ui.F["small"], anchor="w", justify="left", wraplength=px(210))
        self.p_sub.pack(fill="x")
        # scheda del collegamento al gioco
        self.link_box = tk.Frame(self.props_box, bg=ui.G800, highlightthickness=1, highlightbackground=ui.LINE)
        self.link_box.pack(fill="x", pady=(px(10), 0))
        self.link_title = tk.Label(self.link_box, text="", bg=ui.G800, fg=ui.FG, font=ui.F["smallb"], anchor="w", justify="left")
        self.link_title.pack(fill="x", padx=px(10), pady=(px(7), 0))
        self.link_text = tk.Label(self.link_box, text="", bg=ui.G800, fg=ui.FG2, font=ui.F["small"], anchor="w", justify="left",
                                  wraplength=px(270))
        self.link_text.pack(fill="x", padx=px(10), pady=(px(2), px(8)))

        g = tk.Frame(self.props_box, bg=bg)
        g.pack(fill="x", pady=(px(12), 0))
        g.columnconfigure(1, weight=1)
        g.columnconfigure(3, weight=1)
        self.props = {}
        self.lock_lbls = {}

        def field(r, c, key, label):
            tk.Label(g, text=label, bg=bg, fg=ui.MUTED, font=ui.F["small"]).grid(row=r, column=c, sticky="w", padx=(0 if c == 0 else px(10), px(6)), pady=px(3))
            v = tk.StringVar()
            e = ttk.Entry(g, textvariable=v, width=8, font=ui.F["mono"])
            e.grid(row=r, column=c + 1, sticky="ew", pady=px(3))
            e.bind("<Return>", lambda ev, k=key: self.apply_prop(k))
            e.bind("<FocusOut>", lambda ev, k=key: self.apply_prop(k))
            self.props[key] = (v, e)
        tk.Label(g, text="Nome", bg=bg, fg=ui.MUTED, font=ui.F["small"]).grid(row=0, column=0, sticky="w", pady=px(3))
        v = tk.StringVar()
        e = ttk.Entry(g, textvariable=v)
        e.grid(row=0, column=1, columnspan=3, sticky="ew", pady=px(3))
        e.bind("<Return>", lambda ev: self.apply_prop("name"))
        e.bind("<FocusOut>", lambda ev: self.apply_prop("name"))
        self.props["name"] = (v, e)
        field(1, 0, "x", "X")
        field(1, 2, "y", "Y")
        field(2, 0, "scale", "Scala")
        field(2, 2, "rotation", "Gradi")
        field(3, 0, "w", "Largh.")
        field(3, 2, "h", "Alt.")
        tk.Label(g, text="Tipo", bg=bg, fg=ui.MUTED, font=ui.F["small"]).grid(row=4, column=0, sticky="w", pady=px(3))
        self.type_cb = ttk.Combobox(g, values=MARKER_TYPES, state="readonly")
        self.type_cb.grid(row=4, column=1, columnspan=3, sticky="ew", pady=px(3))
        self.type_cb.bind("<<ComboboxSelected>>", lambda ev: self.apply_prop("type"))
        self.type_row = [w for w in g.grid_slaves(row=4)]
        self.wh_row = [w for w in g.grid_slaves(row=3)]
        self.inst_rows = [w for w in g.grid_slaves(row=2)]

        row = tk.Frame(self.props_box, bg=bg)
        row.pack(fill="x", pady=(px(8), 0))
        self.btn_front = ttk.Button(row, text="Avanti", style="Ghost.TButton", command=lambda: self.z_step(1))
        self.btn_front.pack(side="left")
        self.btn_back = ttk.Button(row, text="Dietro", style="Ghost.TButton", command=lambda: self.z_step(-1))
        self.btn_back.pack(side="left", padx=(px(2), 0))
        self.btn_flip = ttk.Button(row, text="Specchia", style="Ghost.TButton", command=lambda: self.flip("flip_h"))
        self.btn_flip.pack(side="left", padx=(px(2), 0))
        ui.Tip(self.btn_front, "PAG SU")
        ui.Tip(self.btn_back, "PAG GIU'")
        ui.Tip(self.btn_flip, "X")

        self.flags_box = tk.Frame(self.props_box, bg=bg)
        self.flags_box.pack(fill="x", pady=(px(10), 0))
        self.flag_vars = {}
        for k, lab, tip in (("collide", "Collisioni attive", "Le sue collisioni valgono nel livello"),
                            ("locked", "Bloccato", "Non si prende con il mouse"),
                            ("hidden", "Nascosto", "Non si vede nell'editor")):
            v = tk.BooleanVar()
            t = ui.Toggle(self.flags_box, lab, v, lambda k=k: self.apply_flag(k))
            t.pack(anchor="w", pady=px(2))
            ui.Tip(t, tip)
            self.flag_vars[k] = (v, t)
        self.free_t = ui.Toggle(self.flags_box, "Movimento libero", self.free_var, lambda: (self.refresh_props(), self.render()))
        self.free_t.pack(anchor="w", pady=px(2))
        ui.Tip(self.free_t, "Ignora i limiti del gioco (es. scogli che si spostano solo in orizzontale). Quello che non si "
                            "riporta da solo lo sistemera' Claude.")

        row = tk.Frame(self.props_box, bg=bg)
        row.pack(fill="x", pady=(px(10), 0))
        self.btn_coll = ttk.Button(row, text="Collisioni...", command=self.edit_collisions)
        self.btn_coll.pack(side="left")
        ui.Tip(self.btn_coll, "Apre l'Editor collisioni su questa immagine (anche con doppio clic)")
        self.btn_reset = ttk.Button(row, text="Torna com'era", style="Ghost.TButton", command=self.reset_sel)
        self.btn_reset.pack(side="left", padx=(px(4), 0))
        ui.Tip(self.btn_reset, "R: rimette la posizione che ha nel gioco")
        tk.Label(self.props_box, text="Nota per Claude", bg=bg, fg=ui.MUTED, font=ui.F["small"], anchor="w").pack(fill="x", pady=(px(10), px(2)))
        self.note = tk.Text(self.props_box, height=4, wrap="word", font=ui.F["small"], bg=ui.FIELD, fg=ui.FG,
                            insertbackground=ui.FG, relief="flat", highlightthickness=1, highlightbackground=ui.LINE,
                            highlightcolor=ui.ACCENT, padx=px(6), pady=px(4))
        self.note.pack(fill="x")
        self.note.bind("<KeyRelease>", self.on_note)
        self.empty_box.pack(fill="both", expand=True)

    def _bind(self):
        c, r = self.cv, self.root
        c.bind("<Configure>", lambda e: self.render())
        c.bind("<Motion>", self.on_motion)
        c.bind("<ButtonPress-1>", self.on_left)
        c.bind("<B1-Motion>", self.on_drag)
        c.bind("<ButtonRelease-1>", self.on_release)
        c.bind("<Double-Button-1>", self.on_double)
        for b in ("2", "3"):
            c.bind("<ButtonPress-%s>" % b, self.on_pan_start)
            c.bind("<B%s-Motion>" % b, self.on_drag)
            c.bind("<ButtonRelease-%s>" % b, self.on_release)
        c.bind("<MouseWheel>", lambda e: self.on_wheel(e, 1 if e.delta > 0 else -1))
        self.mini.bind("<Button-1>", self.on_mini)
        self.mini.bind("<B1-Motion>", self.on_mini)
        self.mini.bind("<Configure>", lambda e: self.mini_dirty())
        keys = {"Left": lambda e: self.nudge(-1, 0, e), "Right": lambda e: self.nudge(1, 0, e),
                "Up": lambda e: self.nudge(0, -1, e), "Down": lambda e: self.nudge(0, 1, e),
                "q": lambda e: self.rotate(-1, e), "e": lambda e: self.rotate(1, e),
                "Q": lambda e: self.rotate(-15, e), "E": lambda e: self.rotate(15, e),
                "x": lambda e: self.flip("flip_h"), "X": lambda e: self.flip("flip_h"),
                "y": lambda e: self.flip("flip_v"), "Y": lambda e: self.flip("flip_v"),
                "Prior": lambda e: self.z_step(1), "Next": lambda e: self.z_step(-1),
                "Delete": lambda e: self.delete_sel(), "BackSpace": lambda e: self.delete_sel(),
                "g": lambda e: self._toggle(self.grid_on, "Griglia"), "G": lambda e: self._toggle(self.grid_on, "Griglia"),
                "a": lambda e: self._toggle(self.snap_on, "Aggancio"), "A": lambda e: self._toggle(self.snap_on, "Aggancio"),
                "k": lambda e: self._toggle(self.coll_on, "Collisioni"), "K": lambda e: self._toggle(self.coll_on, "Collisioni"),
                "m": lambda e: self._toggle(self.mark_on, "Segnaposto"), "M": lambda e: self._toggle(self.mark_on, "Segnaposto"),
                "h": lambda e: self.toggle_help(), "H": lambda e: self.toggle_help(),
                "f": lambda e: self.fit_sel(), "F": lambda e: self.fit_sel(),
                "r": lambda e: self.reset_sel(), "R": lambda e: self.reset_sel(),
                "0": lambda e: self.fit(), "Escape": lambda e: self.escape()}
        for k, f in keys.items():
            r.bind("<KeyPress-%s>" % k, lambda e, f=f: None if self._typing(e) else (f(e), "break")[1])
        r.bind("<KeyPress-space>", lambda e: None if self._typing(e) else self._space(True))
        r.bind("<KeyRelease-space>", lambda e: self._space(False))
        for k, f in (("c", self.copy), ("v", self.paste), ("d", self.duplicate), ("z", self.do_undo), ("y", self.do_redo),
                     ("s", self.save)):
            r.bind("<Control-%s>" % k, lambda e, f=f: None if self._typing(e) else (f(), "break")[1])
            r.bind("<Control-%s>" % k.upper(), lambda e, f=f: None if self._typing(e) else (f(), "break")[1])

    def _typing(self, e):
        return isinstance(e.widget, (tk.Text, tk.Entry, ttk.Entry, ttk.Combobox))

    def _space(self, on):
        self.space = on
        self.cv.configure(cursor="fleur" if on else "")

    def _toggle(self, var, name):
        var.set(not var.get())
        self.toast.show("%s: %s" % (name, "acceso" if var.get() else "spento"), ms=1300)
        self.render()

    def set_tab(self, t):
        self.tab = t
        if t == "oggetti":
            self.tab_blk.pack_forget()
            self.tab_obj.pack(fill="both", expand=True)
            self.refresh_objs()
        else:
            self.tab_obj.pack_forget()
            self.tab_blk.pack(fill="both", expand=True)
            self.refresh_lib()

    def escape(self):
        if self._home is not None and self.levels and (self.proj_path or self.block_order):
            self.hide_home()
            return
        if self.help_on:
            self.toggle_help()
            return
        if self.mode:
            self.cancel_mode()
            return
        if self.sel:
            self.sel = []
            self.refresh_side()
            self.render()

    # ================================================================== pagina dei pacchetti
    def packages(self):
        out = []
        if os.path.isdir(PKG_DIR):
            for n in sorted(os.listdir(PKG_DIR)):
                d = os.path.join(PKG_DIR, n)
                if not os.path.isdir(d):
                    continue
                for f in os.listdir(d):
                    if f.endswith(".livelli.json"):
                        out.append(os.path.join(d, f))
        def order(p):
            try:
                return int((json.load(open(p, encoding="utf-8")).get("pacchetto") or {}).get("ordine", 50))
            except Exception:
                return 99
        out.sort(key=lambda p: (order(p), p))
        for p in self.conf.get("recenti", []):
            if os.path.exists(p) and os.path.abspath(p) not in [os.path.abspath(q) for q in out]:
                out.append(p)
        return out

    def show_home(self):
        if self._home is not None:
            self._home.destroy()
        px = ui.px
        h = tk.Frame(self.main_body, bg=ui.PANEL2)
        h.place(x=0, y=0, relwidth=1, relheight=1)
        self._home = h
        inner = tk.Frame(h, bg=ui.PANEL2)
        inner.place(relx=0.5, rely=0.06, anchor="n")
        tk.Label(inner, text="Apri un pacchetto", bg=ui.PANEL2, fg=ui.FG, font=ui.F["big"], anchor="w").pack(fill="x")
        tk.Label(inner, text="Ogni pacchetto e' un pezzo del gioco preparato da Claude: sposti gli oggetti e poi li riporti nel gioco.",
                 bg=ui.PANEL2, fg=ui.MUTED, font=ui.F["base"], anchor="w").pack(fill="x", pady=(px(4), px(18)))
        grid = tk.Frame(inner, bg=ui.PANEL2)
        grid.pack(fill="x")
        self._home_imgs = []
        pk = self.packages()
        if not pk:
            tk.Label(grid, text="Nessun pacchetto in %s" % PKG_DIR, bg=ui.PANEL2, fg=ui.FG2, font=ui.F["base"]).pack(anchor="w")
        cw = px(300)
        for k, p in enumerate(pk):
            try:
                d = json.load(open(p, encoding="utf-8"))
                meta = d.get("pacchetto") or {}
                name = meta.get("nome") or os.path.basename(p).replace(".livelli.json", "")
                desc = meta.get("descrizione", "")
                nlev = len(d.get("levels", []))
            except Exception:
                continue
            card = ui.Panel(grid, fill=ui.G800, outer=ui.PANEL2, radius=12, pad=10, width=cw, height=px(262))
            card.grid(row=k // 3, column=k % 3, padx=(0, px(12)), pady=(0, px(12)), sticky="nw")
            card.grid_propagate(False)
            body = card.body
            pv = os.path.join(os.path.dirname(p), "anteprima.png")
            th = None
            if os.path.exists(pv):
                im = Image.open(pv).convert("RGB")
                tw, thh = cw - px(20), px(110)
                k = max(tw / im.size[0], thh / im.size[1])          # riempie il riquadro e taglia al centro
                im = im.resize((max(tw, int(im.size[0] * k)), max(thh, int(im.size[1] * k))), Image.LANCZOS)
                x0, y0 = (im.size[0] - tw) // 2, (im.size[1] - thh) // 2
                im = im.crop((x0, y0, x0 + tw, y0 + thh))
                th = ImageTk.PhotoImage(im)
                self._home_imgs.append(th)
            if th is not None:
                tk.Label(body, image=th, bg=ui.G800).pack(fill="x")
            else:
                tk.Frame(body, bg=ui.G750, height=px(110)).pack(fill="x")
            tk.Label(body, text=name, bg=ui.G800, fg=ui.FG, font=ui.F["sec"], anchor="w").pack(fill="x", pady=(px(8), 0))
            tk.Label(body, text=desc, bg=ui.G800, fg=ui.MUTED, font=ui.F["small"], anchor="nw", justify="left",
                     wraplength=cw - px(24), height=3).pack(fill="x")
            row = tk.Frame(body, bg=ui.G800)
            row.pack(fill="x", side="bottom")
            ttk.Button(row, text="Apri", style="Accent.TButton", command=lambda p=p: self.open_any(p)).pack(side="left")
            tk.Label(row, text="%d %s" % (nlev, "livello" if nlev == 1 else "livelli"), bg=ui.G800, fg=ui.MUTED,
                     font=ui.F["small"]).pack(side="right")
            for w in (body,) + tuple(body.winfo_children()):
                w.bind("<Double-Button-1>", lambda e, p=p: self.open_any(p))
        row = tk.Frame(inner, bg=ui.PANEL2)
        row.pack(fill="x", pady=(px(14), 0))
        ttk.Button(row, text="Apri un altro pacchetto...", command=self.ask_open).pack(side="left")
        ttk.Button(row, text="Nuovo livello vuoto", style="Ghost.TButton",
                   command=lambda: (self.new_project(), self.hide_home())).pack(side="left", padx=(px(6), 0))
        if self.proj_path:
            ttk.Button(row, text="Torna al livello aperto", style="Ghost.TButton", command=self.hide_home).pack(side="right")

    def hide_home(self):
        if self._home is not None:
            self._home.destroy()
            self._home = None
            self.root.after(30, self.render)

    # ================================================================== progetto
    def level(self):
        return self.levels[self.cur]

    def new_level_data(self, name):
        return {"name": name, "bounds": [0, 0, 4000, 1200], "size": [4000, 1200], "background": "#16241f", "note": "",
                "layers": copy.deepcopy(DEFAULT_LAYERS), "instances": [], "markers": []}

    def new_project(self, ask=True):
        if ask and not self.confirm_discard():
            return
        self.proj_path = None
        self.pkg = {}
        self.blocks, self.block_order = {}, []
        self.levels = [self.new_level_data("livello 1")]
        self.cur = 0
        self.sel = []
        self.undo, self.redo = [], []
        self.dirty = False
        self._cache = {}
        self.refresh_all()
        self.root.after(80, self.fit)
        if ask:
            self.toast.show("Livello nuovo: aggiungi le immagini da Blocchi, poi salvalo in una cartella vuota", ms=4000)

    def proj_dir(self):
        return os.path.dirname(self.proj_path) if self.proj_path else None

    def ask_open(self):
        if not self.confirm_discard():
            return
        p = filedialog.askopenfilename(parent=self.root, title="Apri un pacchetto o un progetto", initialdir=PKG_DIR if os.path.isdir(PKG_DIR) else None,
                                       filetypes=[("Pacchetti e progetti", "*.livelli.json *.zip *.json")])
        if p:
            self.open_any(p, ask=False)

    def open_any(self, p, ask=True):
        if ask and self.proj_path and os.path.abspath(p) != os.path.abspath(self.proj_path) and not self.confirm_discard():
            return
        if p.lower().endswith(".zip"):
            dest = os.path.splitext(p)[0]
            if os.path.exists(dest) and os.listdir(dest):
                a = ui.ask(self.root, "Pacchetto gia' estratto", "La cartella %s esiste gia'. Apro quella o la sovrascrivo con lo zip?" % os.path.basename(dest),
                           (("Annulla", None), ("Sovrascrivi", "over"), ("Apri quella", "open")))
                if a is None:
                    return
                if a == "over":
                    shutil.rmtree(dest)
            if not os.path.exists(dest) or not os.listdir(dest):
                with zipfile.ZipFile(p) as z:
                    z.extractall(dest)
            found = [os.path.join(dp, f) for dp, _dn, fs in os.walk(dest) for f in fs if f.endswith(".livelli.json")]
            if not found:
                ui.info(self.root, "Pacchetto vuoto", "Nello zip non c'e' un file .livelli.json.")
                return
            p = found[0]
        self.open_project(p)

    def open_project(self, p):
        try:
            d = json.load(open(p, encoding="utf-8"))
            assert d.get("format") == FORMAT
        except Exception as ex:
            ui.info(self.root, "Non e' un pacchetto", "Questo file non e' un progetto dell'Editor livelli.", str(ex))
            return
        self.root.configure(cursor="watch")
        self.root.update_idletasks()
        self.proj_path = os.path.abspath(p)
        self.pkg = d.get("pacchetto") or {}
        base = self.proj_dir()
        self.blocks, self.block_order = {}, []
        missing = []
        for b in d.get("blocks", []):
            fp = os.path.join(base, b["file"])
            if not os.path.exists(fp):
                missing.append(b["file"])
                continue
            try:
                self.blocks[b["id"]] = Block(b["id"], fp, b.get("note", ""))
                self.blocks[b["id"]].extra = {k: v for k, v in b.items() if k not in BLOCK_KEYS}
                self.block_order.append(b["id"])
            except Exception:
                missing.append(b["file"])
        self.levels = []
        for lv in d.get("levels", []):
            L = self.new_level_data(lv.get("name", "livello"))
            L.update({k: lv[k] for k in ("size", "background", "note", "floor_y") if k in lv})
            L["bounds"] = lv.get("bounds") or [0, 0, L["size"][0], L["size"][1]]
            L["layers"] = lv.get("layers") or copy.deepcopy(DEFAULT_LAYERS)
            for it in lv.get("instances", []):
                if it.get("block") in self.blocks:
                    L["instances"].append(self.norm_inst(it))
            for m in lv.get("markers", []):
                L["markers"].append(self.norm_marker(m))
            ids = {l["id"] for l in L["layers"]}
            for o in L["instances"] + L["markers"]:
                if o["layer"] not in ids:
                    L["layers"].append({"id": o["layer"], "name": o["layer"].capitalize(), "visible": True, "locked": False})
                    ids.add(o["layer"])
            self.levels.append(L)
        if not self.levels:
            self.levels = [self.new_level_data("livello 1")]
        self.cur = 0
        self.sel = []
        self.undo, self.redo = [], []
        self.dirty = False
        self._cache = {}
        rec = [q for q in self.conf.get("recenti", []) if os.path.abspath(q) != self.proj_path]
        self.conf["recenti"] = [self.proj_path] + rec[:7]
        self.conf["ultimo"] = self.proj_path          # si riapre da solo al prossimo avvio
        save_conf(self.conf)
        self.hide_home()
        self.refresh_all()
        self.root.configure(cursor="")
        self.root.after(80, self.fit)
        if missing:
            ui.info(self.root, "Immagini mancanti", "Alcune immagini non ci sono: gli oggetti che le usano sono stati tolti.",
                    "\n".join(missing[:12]))
        else:
            n = len(self.level()["instances"])
            self.toast.show("%s: %d oggetti. Trascinali per spostarli; le collisioni vanno con loro." %
                            (self.pkg.get("nome", os.path.basename(p)), n), "ok", 4200)

    def norm_inst(self, it):
        d = dict(it)
        d.update({"id": it["id"], "block": it["block"], "name": it.get("name", it["id"]), "x": float(it.get("x", 0)),
                  "y": float(it.get("y", 0)), "scale_x": float(it.get("scale_x", 1)), "scale_y": float(it.get("scale_y", 1)),
                  "rotation": float(it.get("rotation", 0)), "flip_h": bool(it.get("flip_h", False)),
                  "flip_v": bool(it.get("flip_v", False)), "z": float(it.get("z", 0)), "parallax": float(it.get("parallax", 1)),
                  "collide": bool(it.get("collide", True)), "locked": bool(it.get("locked", False)),
                  "hidden": bool(it.get("hidden", False)), "note": it.get("note", ""), "layer": it.get("layer", "oggetti")})
        return d

    def norm_marker(self, m):
        d = dict(m)
        d.update({"id": m["id"], "type": m.get("type", "altro"), "name": m.get("name", m["id"]), "x": float(m.get("x", 0)),
                  "y": float(m.get("y", 0)), "w": float(m.get("w", 0)), "h": float(m.get("h", 0)), "z": float(m.get("z", 1000)),
                  "locked": bool(m.get("locked", False)), "hidden": bool(m.get("hidden", False)), "note": m.get("note", ""),
                  "layer": m.get("layer", "segnaposto")})
        return d

    def project_data(self, for_export=False):
        base = self.proj_dir() or HERE
        blocks = []
        for bid in self.block_order:
            b = self.blocks[bid]
            rel = os.path.relpath(b.path, base).replace("\\", "/")
            cp = b.coll_path()
            d = {"id": bid, "file": rel, "size": list(b.size),
                 "collisions_file": os.path.relpath(cp, base).replace("\\", "/") if os.path.exists(cp) else None}
            if b.note:
                d["note"] = b.note
            d.update(b.extra)
            if for_export:
                d["collisions"] = b.shapes
            blocks.append(d)
        levels = []
        for L in self.levels:
            insts = []
            for it in sorted(L["instances"], key=lambda i: i["z"]):
                b = self.blocks[it["block"]]
                d = dict(it)
                d["bbox"] = [round(v, 1) for v in bbox(inst_corners(it, b.size))]
                if for_export:
                    f = inst_matrix(it, b.size)
                    d["collisions_world"] = [{"name": s["name"], "tag": s["tag"], "closed": s["closed"],
                                              "points": [[round(q[0], 1), round(q[1], 1)] for q in (f(*p) for p in outl)]}
                                             for s, outl in zip(b.shapes, b.outl)] if it["collide"] else []
                insts.append(d)
            lv = {k: L[k] for k in ("name", "bounds", "size", "background", "note", "layers") if k in L}
            if "floor_y" in L:
                lv["floor_y"] = L["floor_y"]
            lv["instances"] = insts
            lv["markers"] = [dict(m) for m in L["markers"]]
            levels.append(lv)
        out = {"format": FORMAT, "version": VERSION, "saved": now(),
               "units": "pixel del mondo del gioco (schermo %dx%d), y verso il basso; x, y di un oggetto = centro della sua "
                        "immagine; rotazione in gradi in senso orario" % (GAME_W, GAME_H),
               "transform": "mondo = (x, y) + R(rotazione) * ((p - dimensione/2) * scala * (-1 se specchiato))",
               "blocks": blocks, "levels": levels}
        if self.pkg:
            out["pacchetto"] = self.pkg
        return out

    def save(self):
        if not self.proj_path:
            p = filedialog.asksaveasfilename(parent=self.root, title="Salva il progetto (meglio in una cartella vuota)",
                                             defaultextension=".livelli.json", initialfile="progetto.livelli.json",
                                             filetypes=[("Progetto livelli", "*.livelli.json")])
            if not p:
                return False
            self.proj_path = os.path.abspath(p)
            self.adopt_blocks()
        try:
            tmp = self.proj_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.project_data(), f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.proj_path)
        except Exception as ex:
            ui.info(self.root, "Salvataggio non riuscito", "Non riesco a scrivere il file.", str(ex))
            return False
        self.dirty = False
        self.update_title()
        self.toast.show("Salvato  ·  %s" % os.path.basename(self.proj_path), "ok")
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
                dst = os.path.join(bd, "%s_%d%s" % (stem, k, ext))
                k += 1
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
        a = ui.ask(self.root, "Modifiche non salvate", "Vuoi salvare il livello prima?",
                   (("Annulla", None), ("Non salvare", "no"), ("Salva", "si")))
        if a is None:
            return False
        if a == "si":
            return self.save()
        return True

    def on_close(self):
        if self.confirm_discard():
            self.root.destroy()

    def update_title(self):
        n = self.pkg.get("nome") if self.pkg else None
        n = n or (os.path.basename(self.proj_path) if self.proj_path else "Livello nuovo")
        self.root.title("%s%s - Editor livelli" % ("* " if self.dirty else "", n))
        bits = [n]
        if len(self.levels) > 1:
            bits.append(self.level()["name"])
        ch = self.count_changes()
        if ch:
            bits.append("%d %s da riportare nel gioco" % (ch, "oggetto" if ch == 1 else "oggetti"))
        if self.dirty:
            bits.append("non salvato")
        self.subtitle.configure(text="  ·  ".join(bits), fg=ui.WARN if (self.dirty or ch) else ui.MUTED)
        self.game_btn.configure(style="TopWarn.TButton" if ch else "Top.TButton",
                                text="Riporta nel gioco (%d)" % ch if ch else "Riporta nel gioco")

    def count_changes(self):
        n = 0
        for L in self.levels:
            objs = L["instances"] + L["markers"]
            by_id = {o["id"]: o for o in objs}
            for o in objs:
                if "orig" not in o or not o.get("gioco"):
                    continue
                bh = float(self.blocks[o["block"]].size[1]) if "block" in o and o["block"] in self.blocks else 0.0
                d = R.deltas(o, by_id, bh)
                if "block" not in o:
                    d["s"], d["flip"], d["rot"] = 1.0, False, 0.0
                if R.changed(d):
                    n += 1
        return n

    def is_changed(self, o):
        if "orig" not in o:
            return False
        og = o["orig"]
        if abs(o["x"] - og.get("x", o["x"])) > 0.05 or abs(o["y"] - og.get("y", o["y"])) > 0.05:
            return True
        if "block" in o:
            return (abs(o["scale_x"] - og.get("scale_x", o["scale_x"])) > 1e-4 or o["flip_h"] != og.get("flip_h", o["flip_h"])
                    or abs(o["rotation"] - og.get("rotation", o["rotation"])) > 0.01)
        return abs(o["w"] - og.get("w", o["w"])) > 0.05 or abs(o["h"] - og.get("h", o["h"])) > 0.05

    # ================================================================== annulla
    def snapshot(self):
        self.undo.append((copy.deepcopy(self.levels), self.cur, list(self.sel)))
        if len(self.undo) > 120:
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
        ps = filedialog.askopenfilenames(parent=self.root, title="Immagini dei blocchi",
                                         filetypes=[("Immagini", "*.png *.jpg *.jpeg *.webp *.bmp"), ("Tutti i file", "*.*")])
        added = 0
        for p in ps:
            stem = safe_name(os.path.splitext(os.path.basename(p))[0]).lower()
            bid = stem
            k = 2
            while bid in self.blocks:
                bid = "%s_%d" % (stem, k)
                k += 1
            try:
                self.blocks[bid] = Block(bid, os.path.abspath(p))
            except Exception as ex:
                ui.info(self.root, "Immagine non valida", "Non riesco ad aprire %s." % os.path.basename(p), str(ex))
                continue
            self.block_order.append(bid)
            added += 1
        if added:
            self.adopt_blocks()
            self.dirty = True
            self.set_tab("blocchi")
            self.update_title()

    def remove_block(self):
        bid = self.lib_sel
        if not bid:
            return
        used = sum(1 for L in self.levels for it in L["instances"] if it["block"] == bid)
        if used:
            a = ui.ask(self.root, "Rimuovi immagine", "L'immagine \"%s\" e' usata %d volte: tolgo anche quegli oggetti?" % (bid, used),
                       (("Annulla", None), ("Togli tutto", True)), danger=True)
            if not a:
                return
        self.snapshot()
        for L in self.levels:
            L["instances"] = [it for it in L["instances"] if it["block"] != bid]
        del self.blocks[bid]
        self.block_order.remove(bid)
        self.lib_sel = None
        self.sel = []
        self.refresh_all()

    def _lib_index(self, e, cv):
        return int(cv.canvasy(e.y) // ui.px(52))

    def _lib_click(self, e):
        i = self._lib_index(e, self.lib_cv)
        if 0 <= i < len(self.block_order):
            self.lib_sel = self.block_order[i]
            self.mode = ("place", self.lib_sel)
            self.cv.configure(cursor="plus")
            self.toast.show("Clic nel livello per mettere \"%s\"  ·  MAIUSC: ne metti altri  ·  ESC: annulla" % self.lib_sel, ms=3000)
            self.refresh_lib()

    def _lib_double(self, e):
        i = self._lib_index(e, self.lib_cv)
        if 0 <= i < len(self.block_order):
            self.cancel_mode()
            self.lib_sel = self.block_order[i]
            self.edit_collisions(self.lib_sel)

    def cancel_mode(self):
        self.mode = None
        self.cv.configure(cursor="")
        self.render()

    def refresh_lib(self):
        c = self.lib_cv
        c.delete("all")
        px = ui.px
        w = max(c.winfo_width(), px(200))
        rh = px(52)
        for i, bid in enumerate(self.block_order):
            b = self.blocks[bid]
            y = i * rh
            if bid == self.lib_sel:
                c.create_rectangle(0, y, w, y + rh, fill=ui.G750, outline="")
                c.create_rectangle(0, y, px(3), y + rh, fill=ui.SELECT, outline="")
            c.create_image(px(10), y + px(6), image=b.thumb(px(40)), anchor="nw")
            c.create_text(px(58), y + px(16), text=bid, anchor="w", fill=ui.FG, font=ui.F["base"])
            sub = "%d x %d  ·  %s" % (b.size[0], b.size[1], ("%d collisioni" % len(b.shapes)) if b.shapes else "senza collisioni")
            if b.extra.get("nuovo") and b.note:
                sub = b.note
            c.create_text(px(58), y + px(34), text=sub, anchor="w", fill=ui.MUTED, font=ui.F["small"])
        if not self.block_order:
            c.create_text(px(12), px(16), text="Nessuna immagine", anchor="w", fill=ui.MUTED, font=ui.F["small"])
        c.configure(scrollregion=(0, 0, w, max(1, len(self.block_order) * rh)))

    def edit_collisions(self, bid=None):
        if bid is None:
            it = self.find_obj(self.sel[0]) if self.sel else None
            bid = it.get("block") if it else None
        if not bid:
            ui.info(self.root, "Collisioni", "Scegli prima un oggetto (o un'immagine fra i Blocchi).")
            return
        if EC is None:
            ui.info(self.root, "Collisioni", "Metti editor_collisioni.py nella stessa cartella di questo programma.")
            return
        b = self.blocks[bid]
        top = tk.Toplevel(self.root)
        top.transient(self.root)

        def reload():
            b.load_collisions()
            self.refresh_side()
            self.render()
        EC.Editor(top, b.path, on_save=reload)

        def done(e=None):
            if e is not None and e.widget is not top:
                return
            reload()
            self.refresh_lib()
            self.toast.show("Collisioni di \"%s\": %d forme" % (bid, len(b.shapes)), "ok")
        top.bind("<Destroy>", done)

    # ================================================================== livelli
    def refresh_levels(self):
        self.level_cb["values"] = ["%d. %s" % (i + 1, L["name"]) for i, L in enumerate(self.levels)]
        if self.levels:
            self.level_cb.current(self.cur)

    def on_level_pick(self, e=None):
        self.cur = self.level_cb.current()
        self.sel = []
        self.refresh_all()
        self.fit()

    def level_menu(self):
        m = ui.dark_menu(self.root)
        m.add_command(label="Nuovo livello", command=self.new_level)
        m.add_command(label="Duplica questo livello", command=self.dup_level)
        m.add_command(label="Proprieta' del livello...", command=self.level_props)
        m.add_separator()
        m.add_command(label="Elimina questo livello", command=self.del_level)
        b = self._lv_menu_btn
        m.tk_popup(b.winfo_rootx(), b.winfo_rooty() + b.winfo_height())

    def new_level(self):
        n = ui.ask_text(self.root, "Nuovo livello", "Nome del livello:", "livello %d" % (len(self.levels) + 1))
        if not n:
            return
        self.snapshot()
        self.levels.append(self.new_level_data(n))
        self.cur = len(self.levels) - 1
        self.sel = []
        self.refresh_all()
        self.fit()

    def dup_level(self):
        self.snapshot()
        L = copy.deepcopy(self.level())
        L["name"] += " (copia)"
        for o in L["instances"] + L["markers"]:
            o.pop("gioco", None)
            o.pop("orig", None)
        self.levels.insert(self.cur + 1, L)
        self.cur += 1
        self.refresh_all()

    def del_level(self):
        if len(self.levels) < 2:
            ui.info(self.root, "Elimina livello", "Serve almeno un livello.")
            return
        if not ui.ask(self.root, "Elimina livello", "Elimino il livello \"%s\"?" % self.level()["name"],
                      (("Annulla", None), ("Elimina", True)), danger=True):
            return
        self.snapshot()
        del self.levels[self.cur]
        self.cur = max(0, self.cur - 1)
        self.sel = []
        self.refresh_all()
        self.fit()

    def level_props(self):
        L = self.level()
        d = ui.Dialog(self.root, "Proprieta' del livello")
        g = tk.Frame(d.body, bg=ui.PANEL)
        g.pack(fill="x")
        es = {}
        b = L["bounds"]
        for i, (k, lab, v) in enumerate((("name", "Nome", L["name"]), ("x0", "Sinistra", b[0]), ("y0", "Alto", b[1]),
                                         ("x1", "Destra", b[2]), ("y1", "Basso", b[3]))):
            tk.Label(g, text=lab, bg=ui.PANEL, fg=ui.MUTED, font=ui.F["small"]).grid(row=i, column=0, sticky="w", pady=ui.px(3), padx=(0, ui.px(10)))
            e = ttk.Entry(g, width=32)
            e.insert(0, ("%g" % v) if isinstance(v, (int, float)) else str(v))
            e.grid(row=i, column=1, sticky="ew", pady=ui.px(3))
            es[k] = e
        tk.Label(d.body, text="Lo schermo del gioco e' %d x %d px." % (GAME_W, GAME_H), bg=ui.PANEL, fg=ui.MUTED,
                 font=ui.F["small"], anchor="w").pack(fill="x", pady=(ui.px(6), 0))
        col = {"v": L["background"]}
        sw = tk.Label(d.body, text="   Colore di fondo   ", bg=col["v"], fg="#ffffff", font=ui.F["small"], cursor="hand2")
        sw.pack(anchor="w", pady=(ui.px(8), 0))

        def pick(_e=None):
            c = colorchooser.askcolor(color=col["v"], parent=d)[1]
            if c:
                col["v"] = c
                sw.configure(bg=c)
        sw.bind("<Button-1>", pick)
        tk.Label(d.body, text="Nota per Claude (che livello e', dove va nel gioco...):", bg=ui.PANEL, fg=ui.MUTED,
                 font=ui.F["small"], anchor="w").pack(fill="x", pady=(ui.px(10), ui.px(2)))
        t = tk.Text(d.body, height=5, width=52, wrap="word", bg=ui.FIELD, fg=ui.FG, insertbackground=ui.FG, relief="flat",
                    font=ui.F["small"])
        t.insert("1.0", L.get("note", ""))
        t.pack(fill="x")

        def ok():
            try:
                nb = [float(es[k].get().replace(",", ".")) for k in ("x0", "y0", "x1", "y1")]
                assert nb[2] - nb[0] >= 64 and nb[3] - nb[1] >= 64
            except Exception:
                ui.info(d, "Misure", "I bordi devono essere numeri (destra > sinistra, basso > alto).")
                return
            self.snapshot()
            L["name"] = es["name"].get().strip() or L["name"]
            L["bounds"] = nb
            L["size"] = [round(nb[2] - nb[0]), round(nb[3] - nb[1])]
            L["background"] = col["v"]
            L["note"] = t.get("1.0", "end").strip()
            d.destroy()
            self.refresh_all()
        d.buttons([("Annulla", "TButton", d.destroy), ("OK", "Accent.TButton", ok)])
        d.show()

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

    def layer(self, lid):
        for l in self.level()["layers"]:
            if l["id"] == lid:
                return l
        return {"id": lid, "name": lid, "visible": True, "locked": False}

    def visible(self, o):
        if o.get("hidden"):
            return False
        if self.is_marker(o) and not self.mark_on.get():
            return False
        return self.layer(o.get("layer", "oggetti")).get("visible", True)

    def pickable(self, o):
        return self.visible(o) and not o.get("locked") and not self.layer(o.get("layer", "oggetti")).get("locked", False)

    def allowed(self, o, what):
        """limiti del gioco: es. uno scoglio si sposta solo in orizzontale (se no non si potrebbe riportare)"""
        if self.free_var.get():
            return True
        return (o.get("vincoli") or FREE).get(what, True)

    def followers(self, ids):
        """oggetti che seguono quelli scelti (anche a catena), esclusi quelli gia' scelti"""
        out, todo = [], list(ids)
        seen = set(ids)
        objs = self.all_objs()
        while todo:
            p = todo.pop()
            for o in objs:
                if o.get("segue") == p and o["id"] not in seen:
                    seen.add(o["id"])
                    out.append(o["id"])
                    todo.append(o["id"])
        return out

    def new_id(self, base):
        ids = {o["id"] for L in self.levels for o in L["instances"] + L["markers"]}
        k = 1
        while "%s_%d" % (base, k) in ids:
            k += 1
        return "%s_%d" % (base, k)

    def place(self, bid, x, y):
        it = self.norm_inst({"id": self.new_id(bid), "block": bid, "x": x, "y": y})
        it["name"] = it["id"]
        zs = [o["z"] for o in self.level()["instances"]]
        it["z"] = (max(zs) + 1) if zs else 0
        lids = [l["id"] for l in self.level()["layers"]]
        nuovo = copy.deepcopy(self.blocks[bid].extra.get("nuovo") or {})
        it.update({k: v for k, v in nuovo.items() if k not in ("id", "block", "x", "y")})
        if it.get("layer") not in lids or not nuovo.get("layer"):
            it["layer"] = nuovo.get("layer") if nuovo.get("layer") in lids else ("oggetti" if "oggetti" in lids else lids[0])
        x, y = self.snap_pos(it, x, y)
        it["x"], it["y"] = x, y
        self.level()["instances"].append(it)
        self.sel = [it["id"]]

    def marker_menu(self):
        m = ui.dark_menu(self.root)
        for t in MARKER_TYPES:
            m.add_command(label=t.capitalize(), command=lambda t=t: self.add_marker(t))
        m.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())

    def add_marker(self, typ="partenza"):
        self.snapshot()
        cw, ch = self.cv.winfo_width(), self.cv.winfo_height()
        x, y = self.to_world(cw / 2, ch / 2)
        m = self.norm_marker({"id": self.new_id(safe_name(typ.split(" ")[0])), "type": typ, "x": round(x), "y": round(y)})
        m["name"] = m["id"]
        if typ == "inquadratura":
            m["w"], m["h"] = GAME_W, GAME_H
        elif typ == "astronauta (scala)":
            m["h"] = 147
        elif typ in ("zona", "trigger"):
            m["w"], m["h"] = 200, 150
        lids = [l["id"] for l in self.level()["layers"]]
        if "segnaposto" not in lids:
            self.level()["layers"].append({"id": "segnaposto", "name": "Segnaposto", "visible": True, "locked": False})
        self.level()["markers"].append(m)
        self.sel = [m["id"]]
        self.mark_on.set(True)
        self.refresh_all()

    def delete_sel(self):
        if not self.sel:
            return
        linked = [self.find_obj(i) for i in self.sel if self.find_obj(i) and self.find_obj(i).get("gioco")
                  and not self.find_obj(i).get("pozzo")]
        if linked:
            a = ui.ask(self.root, "Togliere oggetti del gioco?",
                       "%d degli oggetti scelti sono nel gioco: toglierli qui non li toglie dal gioco "
                       "(Claude lo vedra' nel pacchetto per Claude)." % len(linked),
                       (("Annulla", None), ("Togli", True)), danger=True)
            if not a:
                return
        self.snapshot()
        L = self.level()
        L["instances"] = [o for o in L["instances"] if o["id"] not in self.sel]
        L["markers"] = [o for o in L["markers"] if o["id"] not in self.sel]
        self.sel = []
        self.refresh_all()

    def copy(self):
        self.clip = [copy.deepcopy(self.find_obj(i)) for i in self.sel if self.find_obj(i)]
        if self.clip:
            self.toast.show("Copiati %d oggetti" % len(self.clip), ms=1400)

    def paste(self, off=30):
        if not self.clip:
            return
        self.snapshot()
        new = []
        for o in self.clip:
            n = copy.deepcopy(o)
            n["x"] += off
            n["y"] += off
            for k in ("gioco", "orig", "segue"):
                n.pop(k, None)
            n["vincoli"] = dict(FREE)
            if self.is_marker(n):
                n["id"] = self.new_id(safe_name(n["type"].split(" ")[0]))
                n["name"] = n.get("name", "") + " (copia)"
                self.level()["markers"].append(n)
            else:
                if n["block"] not in self.blocks:
                    continue
                n["id"] = self.new_id(n["block"])
                n["name"] = n.get("name", n["id"]) + " (copia)"
                self.level()["instances"].append(n)
            new.append(n["id"])
        self.sel = new
        self.clip = [copy.deepcopy(self.find_obj(i)) for i in new]
        self.refresh_all()

    def duplicate(self):
        self.copy()
        self.paste()

    def move_ids(self, ids, dx, dy):
        for i in ids:
            o = self.find_obj(i)
            if o:
                o["x"] = round(o["x"] + dx, 1)
                o["y"] = round(o["y"] + dy, 1)

    def nudge(self, dx, dy, e):
        if not self.sel:
            return
        sel = [self.find_obj(i) for i in self.sel]
        if dx and not all(self.allowed(o, "x") for o in sel if o):
            self.toast.show("Questo oggetto non si sposta in orizzontale", "warn")
            return
        if dy and not all(self.allowed(o, "y") for o in sel if o):
            self.toast.show("Nel gioco questo oggetto non si sposta in verticale (accendi 'Movimento libero' per farlo lo stesso)", "warn", 3200)
            return
        k = 10 if (e.state & 0x0001) else 1
        self.snapshot()
        self.move_ids(self.sel + self.followers(self.sel), dx * k, dy * k)
        self.refresh_props()
        self.render()

    def rotate(self, d, e):
        sel = [o for o in (self.find_obj(i) for i in self.sel) if o and not self.is_marker(o)]
        if not sel:
            return
        if not all(self.allowed(o, "ruota") for o in sel):
            self.toast.show("Nel gioco questo oggetto non si ruota", "warn")
            return
        self.snapshot()
        for o in sel:
            o["rotation"] = round((o["rotation"] + d) % 360, 2)
        self.refresh_props()
        self.render()

    def flip(self, k):
        sel = [o for o in (self.find_obj(i) for i in self.sel) if o and not self.is_marker(o)]
        if not sel:
            return
        if not all(self.allowed(o, "specchia") for o in sel):
            self.toast.show("Nel gioco questo oggetto non si specchia", "warn")
            return
        self.snapshot()
        for o in sel:
            o[k] = not o[k]
        self.refresh_props()
        self.render()

    def z_step(self, d):
        if not self.sel:
            return
        self.snapshot()
        objs = sorted(self.level()["instances"], key=lambda i: i["z"])
        for i in (reversed(self.sel) if d > 0 else self.sel):
            o = self.find_obj(i)
            if o is None or self.is_marker(o):
                continue
            k = objs.index(o)
            j = k + (1 if d > 0 else -1)
            if 0 <= j < len(objs):
                objs[k], objs[j] = objs[j], objs[k]
        for n, o in enumerate(objs):
            o["z"] = n
        self.refresh_all()

    def scale_sel(self, f):
        sel = [o for o in (self.find_obj(i) for i in self.sel) if o and not self.is_marker(o)]
        if not sel:
            return
        if not all(self.allowed(o, "scala") for o in sel):
            self.toast.show("Nel gioco questo oggetto non cambia grandezza", "warn")
            return
        if not self.drag or self.drag.get("kind") != "scale":
            self.snapshot()
        for o in sel:
            self.set_scale(o, o["scale_x"] * f)
        self.refresh_props()
        self.render()

    def set_scale(self, o, sx):
        """grandezza nuova (uguale in x e y); con 'ancora: basso' il bordo di sotto resta dov'e' (come nel gioco)"""
        b = self.blocks[o["block"]]
        ratio = o["scale_y"] / o["scale_x"] if o["scale_x"] else 1.0
        sx = max(0.01, sx)
        if o.get("ancora") == "basso" and not o["rotation"]:
            bottom = o["y"] + b.size[1] * abs(o["scale_y"]) / 2
            o["scale_x"], o["scale_y"] = round(sx, 4), round(sx * ratio, 4)
            o["y"] = round(bottom - b.size[1] * abs(o["scale_y"]) / 2, 2)
        else:
            o["scale_x"], o["scale_y"] = round(sx, 4), round(sx * ratio, 4)

    def set_width(self, o, w):
        """pezzo che si ripete (es. pavimento del pozzo): si rifa' l'immagine larga w (il disegno si ripete, non si stira)
        e si cambia il blocco dell'oggetto. Resta fermo il bordo attaccato alla parete (se c'e'), se no quello sinistro."""
        b = self.blocks[o["block"]]
        spec = b.extra.get("larghezza") or {}
        if not spec:
            return
        w = int(round(min(max(w, float(spec.get("min", 20))), float(spec.get("max", 4000)))))
        cur = b.size[0] * abs(o["scale_x"])
        if abs(w - cur) < 0.5:
            return
        try:
            mod = importlib.import_module(spec.get("generatore", "kaiman_pozzo"))
            d = mod.blocco_pavimento(self.proj_dir(), self.game_dir(), spec.get("tipo", "pietra"), w)
        except Exception as ex:
            ui.info(self.root, "Larghezza", "Non riesco a fare il pezzo largo %d px." % w, str(ex))
            return
        bid = d["id"]
        if bid not in self.blocks:
            nb = Block(bid, os.path.join(self.proj_dir(), d["file"]), d.get("note", ""))
            nb.extra = {k: v for k, v in d.items() if k not in BLOCK_KEYS}
            self.blocks[bid] = nb
            self.block_order.append(bid)
        self.snapshot()
        left, right = o["x"] - cur / 2, o["x"] + cur / 2
        muri = spec.get("muri") or []
        destra = len(muri) == 2 and abs(right - float(muri[1])) < 3 and abs(left - float(muri[0])) >= 3
        o["block"] = bid
        o["scale_x"] = o["scale_y"] = 1.0
        nw = self.blocks[bid].size[0]
        o["x"] = round((right - nw / 2) if destra else (left + nw / 2), 1)
        self.refresh_lib()
        self.toast.show("Larghezza %d px  ·  nel gioco con \"Riporta nel gioco\"" % nw, "ok", 2200)

    def reset_sel(self):
        sel = [o for o in (self.find_obj(i) for i in self.sel) if o and "orig" in o]
        if not sel:
            return
        self.snapshot()
        for o in sel:
            dx = o["orig"].get("x", o["x"]) - o["x"]
            dy = o["orig"].get("y", o["y"]) - o["y"]
            o.update(o["orig"])
            self.move_ids([f for f in self.followers([o["id"]]) if f not in self.sel], dx, dy)
        self.refresh_all()
        self.toast.show("Rimesso com'e' nel gioco", "ok", 1600)

    # ================================================================== pannelli
    def refresh_all(self):
        self.refresh_levels()
        self.refresh_layers()
        self.refresh_lib()
        self.refresh_objs()
        self.refresh_side()
        self.update_title()
        self._cache = {}
        self.render()
        self.mini_dirty()

    def refresh_side(self):
        self.refresh_props()

    def refresh_props(self):
        px = ui.px
        o = self.find_obj(self.sel[0]) if len(self.sel) == 1 else None
        if not self.sel:
            self.props_box.pack_forget()
            self.empty_box.pack(fill="both", expand=True)
            L = self.level() if self.levels else None
            if L:
                b = L["bounds"]
                txt = "%s\n%g x %g px  ·  %d oggetti  ·  %d segnaposto" % (L["name"], b[2] - b[0], b[3] - b[1],
                                                                          len(L["instances"]), len(L["markers"]))
                if L.get("note"):
                    txt += "\n\n" + L["note"]
                self.lvl_info.configure(text=txt)
            return
        self.empty_box.pack_forget()
        self.props_box.pack(fill="both", expand=True)
        if o is None:
            self.p_thumb.configure(image="")
            self.p_title.configure(text="%d oggetti scelti" % len(self.sel))
            self.p_sub.configure(text="Trascinali insieme, o usa le frecce")
            self.link_box.pack_forget()
            for k, (v, e) in self.props.items():
                v.set("")
                e.state(["disabled"])
            self.note.delete("1.0", "end")
            return
        mk = self.is_marker(o)
        if mk:
            self.p_thumb.configure(image="")
            self.p_sub.configure(text="Segnaposto  ·  %s" % o["type"])
        else:
            b = self.blocks[o["block"]]
            self.p_thumb.configure(image=b.thumb(px(48)))
            self.p_sub.configure(text="%s  ·  %d x %d px  ·  %s" % (self.layer(o["layer"])["name"], b.size[0], b.size[1],
                                                                    ("%d collisioni" % len(b.shapes)) if b.shapes else "senza collisioni"))
        self.p_title.configure(text=o.get("name", o["id"]))
        # collegamento al gioco
        link = o.get("gioco")
        lines = []
        if link:
            self.link_title.configure(text="%s  Collegato al gioco" % ui.icon("link"), fg=ui.ACCENT_HI)
            lines.append(link.get("descrizione", ""))
            if self.is_changed(o):
                lines.append("Spostato: lo riporti con \"Riporta nel gioco\".")
        elif "orig" in o:
            self.link_title.configure(text="Non collegato al codice", fg=ui.FG2)
            lines.append("Se lo sposti, lo sistemera' Claude (con il pacchetto per Claude).")
        else:
            self.link_title.configure(text="Oggetto nuovo", fg=ui.FG2)
            lines.append("Non e' ancora nel gioco: lo aggiungera' Claude.")
        if o.get("segue"):
            p = self.find_obj(o["segue"])
            lines.append("Si muove con: %s" % (p.get("name", p["id"]) if p else o["segue"]))
        fol = self.followers([o["id"]])
        if fol:
            lines.append("Porta con se': %d %s" % (len(fol), "oggetto" if len(fol) == 1 else "oggetti"))
        v = o.get("vincoli") or FREE
        lim = [n for k, n in (("x", "in orizzontale"), ("y", "in verticale"), ("scala", "di grandezza"), ("ruota", "ruotando")) if not v.get(k, True)]
        if lim and not self.free_var.get():
            lines.append("Nel gioco non si muove " + ", ".join(lim) + ".")
        if o.get("note") and link:
            pass
        self.link_text.configure(text="\n".join(l for l in lines if l))
        self.link_box.pack(fill="x", pady=(px(10), 0), after=self.p_title.master.master)
        vals = {"name": o.get("name", o["id"]), "x": "%g" % round(o["x"], 1), "y": "%g" % round(o["y"], 1)}
        larg = (not mk) and bool(self.blocks[o["block"]].extra.get("larghezza"))
        if not mk:
            vals.update({"scale": "%g" % round(o["scale_x"], 4), "rotation": "%g" % o["rotation"]})
            if larg:
                vals["w"] = "%g" % round(self.blocks[o["block"]].size[0] * abs(o["scale_x"]), 1)
        else:
            vals.update({"w": "%g" % o["w"], "h": "%g" % o["h"]})
        for k, (var, e) in self.props.items():
            var.set(vals.get(k, ""))
            ok = k in vals
            if k == "x" and not self.allowed(o, "x"):
                ok = False
            if k == "y" and not self.allowed(o, "y"):
                ok = False
            if k == "scale" and not self.allowed(o, "scala"):
                ok = False
            if k == "rotation" and not self.allowed(o, "ruota"):
                ok = False
            e.state(["!disabled"] if ok else ["disabled"])
        for w in self.type_row:
            if mk:
                w.grid()
            else:
                w.grid_remove()
        for w in self.wh_row:
            if mk or larg:
                w.grid()
            else:
                w.grid_remove()
        for w in self.inst_rows:
            if mk:
                w.grid_remove()
            else:
                w.grid()
        if mk:
            self.type_cb.set(o["type"])
        for k, (var, t) in self.flag_vars.items():
            var.set(bool(o.get(k, False)))
        self.flag_vars["collide"][1].configure(state="normal")
        for b in (self.btn_front, self.btn_back, self.btn_flip, self.btn_coll):
            b.state(["disabled"] if mk else ["!disabled"])
        if not mk and not self.allowed(o, "specchia"):
            self.btn_flip.state(["disabled"])
        self.btn_reset.state(["!disabled"] if ("orig" in o and self.is_changed(o)) else ["disabled"])
        self.note.delete("1.0", "end")
        self.note.insert("1.0", o.get("note", ""))

    def apply_prop(self, k):
        if len(self.sel) != 1:
            return
        o = self.find_obj(self.sel[0])
        if o is None:
            return
        raw = self.props[k][0].get().strip() if k != "type" else self.type_cb.get()
        if k == "name":
            if raw and raw != o.get("name"):
                self.snapshot()
                o["name"] = raw
                self.refresh_objs()
                self.refresh_props()
                self.render()
            return
        if k == "type":
            if raw and raw != o.get("type"):
                self.snapshot()
                o["type"] = raw
                self.refresh_objs()
                self.render()
            return
        try:
            v = float(raw.replace(",", "."))
        except ValueError:
            self.refresh_props()
            return
        if k in ("x", "y"):
            d = v - o[k]
            if abs(d) > 1e-6:
                self.snapshot()
                self.move_ids([o["id"]] + self.followers([o["id"]]), d if k == "x" else 0, d if k == "y" else 0)
        elif k == "scale":
            if abs(v) >= 0.01 and abs(v - o["scale_x"]) > 1e-6:
                self.snapshot()
                self.set_scale(o, v)
        elif k == "rotation":
            if abs(v - o["rotation"]) > 1e-6:
                self.snapshot()
                o["rotation"] = v % 360
        elif k == "w" and not self.is_marker(o):
            self.set_width(o, v)
        elif k in ("w", "h") and self.is_marker(o):
            if abs(v - o[k]) > 1e-6:
                self.snapshot()
                o[k] = max(0.0, v)
        self.refresh_props()
        self.refresh_objs()
        self.render()

    def apply_flag(self, k):
        if len(self.sel) != 1:
            return
        o = self.find_obj(self.sel[0])
        if o is None:
            return
        self.snapshot()
        o[k] = self.flag_vars[k][0].get()
        if k in ("locked", "hidden") and o[k]:
            self.toast.show("%s: lo ritrovi nell'elenco a sinistra" % ("Bloccato" if k == "locked" else "Nascosto"), ms=2000)
        self.refresh_objs()
        self.render()

    def on_note(self, e=None):
        if len(self.sel) == 1:
            o = self.find_obj(self.sel[0])
            if o is not None:
                o["note"] = self.note.get("1.0", "end").strip()
                self.dirty = True
                self.update_title()

    # ---- strati
    def refresh_layers(self):
        c = self.layers_cv
        c.delete("all")
        if not self.levels:
            return
        px = ui.px
        rh = px(28)
        L = self.level()
        c.configure(height=max(rh, len(L["layers"]) * rh))
        w = max(c.winfo_width(), px(250))
        cnt = {}
        for o in L["instances"] + L["markers"]:
            cnt[o.get("layer")] = cnt.get(o.get("layer"), 0) + 1
        for i, l in enumerate(L["layers"]):
            y = i * rh + rh / 2
            vis, lk = l.get("visible", True), l.get("locked", False)
            c.create_text(px(10), y, text=ui.icon("eye" if vis else "eye_off") or ("o" if vis else "-"), anchor="w",
                          fill=ui.FG2 if vis else ui.G500, font=ui.F["icon_s"])
            c.create_text(px(32), y, text=ui.icon("lock" if lk else "unlock") or ("#" if lk else "o"), anchor="w",
                          fill=ui.WARN if lk else ui.G500, font=ui.F["icon_s"])
            c.create_text(px(56), y, text=l.get("name", l["id"]), anchor="w", fill=ui.FG if vis else ui.MUTED, font=ui.F["small"])
            c.create_text(w - px(4), y, text=str(cnt.get(l["id"], 0)), anchor="e", fill=ui.MUTED, font=ui.F["small"])

    def _layers_click(self, e):
        px = ui.px
        i = int(e.y // px(28))
        L = self.level()
        if not 0 <= i < len(L["layers"]):
            return
        l = L["layers"][i]
        if e.x < px(28):
            l["visible"] = not l.get("visible", True)
        elif e.x < px(52):
            l["locked"] = not l.get("locked", False)
            if l["locked"]:
                self.sel = [s for s in self.sel if self.find_obj(s) and self.find_obj(s).get("layer") != l["id"]]
        else:
            # clic sul nome: sceglie tutti gli oggetti dello strato
            ids = [o["id"] for o in self.all_objs() if o.get("layer") == l["id"] and self.pickable(o)]
            if ids:
                self.sel = ids
            elif l.get("locked"):
                self.toast.show("Strato bloccato: sbloccalo (lucchetto) per spostarne gli oggetti", "warn")
        self.dirty = True
        self.refresh_layers()
        self.refresh_objs()
        self.refresh_props()
        self.render()
        self.mini_dirty()

    # ---- elenco degli oggetti
    def obj_rows(self):
        q = self.search.get().strip().lower()
        L = self.level()
        order = {l["id"]: k for k, l in enumerate(L["layers"])}
        rows = []
        for o in L["instances"] + L["markers"]:
            if q and q not in o.get("name", o["id"]).lower() and q not in o["id"].lower():
                continue
            rows.append(o)
        rows.sort(key=lambda o: (order.get(o.get("layer"), 99), o["x"]))
        return rows

    def refresh_objs(self):
        c = self.objs_cv
        c.delete("all")
        if not self.levels:
            return
        px = ui.px
        w = max(c.winfo_width(), px(200))
        rh = px(40)
        rows = self.obj_rows()
        self._rows = rows
        for i, o in enumerate(rows):
            y = i * rh
            on = o["id"] in self.sel
            if on:
                c.create_rectangle(0, y, w, y + rh, fill=ui.G750, outline="")
                c.create_rectangle(0, y, px(3), y + rh, fill=ui.SELECT, outline="")
            vis = self.visible(o)
            if self.is_marker(o):
                col = MARKER_COL.get(o["type"], "#ccc")
                cx_, cy_ = px(24), y + rh / 2
                r = px(7)
                c.create_polygon(cx_, cy_ - r, cx_ + r, cy_, cx_, cy_ + r, cx_ - r, cy_, fill=col, outline="")
            else:
                b = self.blocks.get(o["block"])
                if b:
                    c.create_image(px(8), y + px(5), image=b.thumb(px(30)), anchor="nw")
            name = o.get("name", o["id"])
            c.create_text(px(48), y + px(13), text=name if len(name) < 34 else name[:33] + "…", anchor="w",
                          fill=(ui.FG if on else ui.FG2) if vis else ui.G500, font=ui.F["smallb"] if on else ui.F["small"])
            bits = [self.layer(o.get("layer"))["name"].split(" (")[0]]
            if o.get("gioco"):
                bits.append(ui.icon("link") + " gioco" if ui.ICON_FAM else "gioco")
            if o.get("locked") or self.layer(o.get("layer")).get("locked"):
                bits.append("bloccato")
            if not vis:
                bits.append("nascosto")
            sub = "  ·  ".join(bits)
            c.create_text(px(48), y + px(29), text=sub, anchor="w", fill=ui.MUTED, font=ui.F["small"])
            if self.is_changed(o):
                c.create_oval(w - px(16), y + rh / 2 - px(4), w - px(8), y + rh / 2 + px(4), fill=ui.WARN, outline="")
        c.configure(scrollregion=(0, 0, w, max(1, len(rows) * rh)))

    def _objs_click(self, e):
        rows = getattr(self, "_rows", [])
        i = int(self.objs_cv.canvasy(e.y) // ui.px(40))
        if 0 <= i < len(rows):
            o = rows[i]
            if e.state & 0x0001:
                if o["id"] in self.sel:
                    self.sel.remove(o["id"])
                else:
                    self.sel.append(o["id"])
            else:
                self.sel = [o["id"]]
            self.refresh_objs()
            self.refresh_props()
            if not self.on_screen(o):
                self.center_on(o)
            else:
                self.render()

    def _objs_double(self, e):
        rows = getattr(self, "_rows", [])
        i = int(self.objs_cv.canvasy(e.y) // ui.px(40))
        if 0 <= i < len(rows):
            self.sel = [rows[i]["id"]]
            self.fit_sel()

    # ================================================================== vista
    def to_world(self, sx, sy):
        return self.ox + sx / self.zoom, self.oy + sy / self.zoom

    def to_scr(self, x, y):
        return (x - self.ox) * self.zoom, (y - self.oy) * self.zoom

    def fit(self):
        if not self.levels:
            return
        cw, ch = max(self.cv.winfo_width(), 100), max(self.cv.winfo_height(), 100)
        b = self.level()["bounds"]
        W, H = b[2] - b[0], b[3] - b[1]
        self.zoom = min(cw / W, ch / H) * 0.96
        self.ox = (b[0] + b[2]) / 2 - cw / 2 / self.zoom
        self.oy = (b[1] + b[3]) / 2 - ch / 2 / self.zoom
        self.render()

    def fit_sel(self):
        boxes = [self.obj_box(o) for o in (self.find_obj(i) for i in self.sel) if o]
        if not boxes:
            return
        x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
        x1, y1 = max(b[2] for b in boxes), max(b[3] for b in boxes)
        cw, ch = max(self.cv.winfo_width(), 100), max(self.cv.winfo_height(), 100)
        self.zoom = max(0.02, min(4.0, min(cw / max(x1 - x0, 50), ch / max(y1 - y0, 50)) * 0.7))
        self.ox = (x0 + x1) / 2 - cw / 2 / self.zoom
        self.oy = (y0 + y1) / 2 - ch / 2 / self.zoom
        self.render()

    def on_screen(self, o):
        b = self.obj_box(o)
        cw, ch = self.cv.winfo_width(), self.cv.winfo_height()
        a = self.to_scr(b[0], b[1])
        c = self.to_scr(b[2], b[3])
        return a[0] > 0 and a[1] > 0 and c[0] < cw and c[1] < ch

    def center_on(self, o):
        b = self.obj_box(o)
        cw, ch = self.cv.winfo_width(), self.cv.winfo_height()
        if (b[2] - b[0]) * self.zoom > cw * 0.9 or (b[3] - b[1]) * self.zoom > ch * 0.9:
            self.fit_sel()
            return
        self.ox = (b[0] + b[2]) / 2 - cw / 2 / self.zoom
        self.oy = (b[1] + b[3]) / 2 - ch / 2 / self.zoom
        self.render()

    def zoom_at(self, sx, sy, f):
        if sx is None:
            sx, sy = self.cv.winfo_width() / 2, self.cv.winfo_height() / 2
        wx, wy = self.to_world(sx, sy)
        self.zoom = max(0.01, min(16.0, self.zoom * f))
        self.ox, self.oy = wx - sx / self.zoom, wy - sy / self.zoom
        self.render()

    def on_wheel(self, e, d):
        if e.state & 0x0004:
            self.scale_sel(1.03 if d > 0 else 1 / 1.03)
            return
        self.zoom_at(e.x, e.y, 1.2 if d > 0 else 1 / 1.2)

    def toggle_help(self):
        self.help_on = not self.help_on
        self.render()

    # ================================================================== mouse
    def hit(self, sx, sy):
        """oggetto sotto il mouse: segnaposto prima, poi gli oggetti dal piu' davanti (pixel non trasparenti)"""
        wx, wy = self.to_world(sx, sy)
        L = self.level()
        if self.mark_on.get():
            for m in sorted(L["markers"], key=lambda m: -m["z"]):
                if not self.pickable(m):
                    continue
                x0, y0, x1, y1 = self.marker_box(m)
                pad = 6 / self.zoom
                if m["type"] == "limite":
                    if abs(wx - m["x"]) < 6 / self.zoom:
                        return m["id"]
                    continue
                if x0 - pad <= wx <= x1 + pad and y0 - pad <= wy <= y1 + pad:
                    if m["w"] > 0 and m["h"] > 0 and m["type"] in ("inquadratura", "zona", "trigger"):
                        near = min(abs(wx - x0), abs(wx - x1), abs(wy - y0), abs(wy - y1)) < 10 / self.zoom
                        if not near and not (y0 - 22 / self.zoom <= wy <= y0 + 4 / self.zoom):
                            continue
                    return m["id"]
        for it in sorted(L["instances"], key=lambda i: -i["z"]):
            if not self.pickable(it):
                continue
            b = self.blocks[it["block"]]
            px_, py_ = inst_inverse(it, b.size)(wx, wy)
            if 0 <= px_ < b.size[0] and 0 <= py_ < b.size[1]:
                if b.alpha().getpixel((int(px_), int(py_))) > 20:
                    return it["id"]
        return None

    def on_left(self, e):
        self.cv.focus_set()
        if self.space:
            self.on_pan_start(e)
            return
        wx, wy = self.to_world(e.x, e.y)
        if self.mode and self.mode[0] == "place":
            self.snapshot()
            self.place(self.mode[1], wx, wy)
            if not (e.state & 0x0001):
                self.cancel_mode()
            self.refresh_all()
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
            ids = list(self.sel) + self.followers(self.sel)
            self.drag = {"kind": "move", "start": (wx, wy), "orig": {i: (self.find_obj(i)["x"], self.find_obj(i)["y"]) for i in ids},
                         "moved": False, "last": {}, "warned": False}
        else:
            if not (e.state & 0x0001):
                self.sel = []
            self.drag = {"kind": "box", "a": (e.x, e.y), "b": (e.x, e.y)}
        self.refresh_objs()
        self.refresh_props()
        self.render()

    def on_double(self, e):
        oid = self.hit(e.x, e.y)
        if oid:
            o = self.find_obj(oid)
            if o and not self.is_marker(o):
                self.sel = [oid]
                self.drag = None
                self.edit_collisions(o["block"])

    def on_pan_start(self, e):
        self.drag = {"kind": "pan", "a": (e.x, e.y), "o": (self.ox, self.oy)}
        self.cv.configure(cursor="fleur")

    def on_drag(self, e):
        self.mouse = (e.x, e.y)
        d = self.drag
        if not d:
            return
        if d["kind"] == "pan":
            self.ox = d["o"][0] - (e.x - d["a"][0]) / self.zoom
            self.oy = d["o"][1] - (e.y - d["a"][1]) / self.zoom
            self.render()
        elif d["kind"] == "move":
            wx, wy = self.to_world(e.x, e.y)
            dx, dy = wx - d["start"][0], wy - d["start"][1]
            if not d["moved"]:
                if abs(dx) * self.zoom < 3 and abs(dy) * self.zoom < 3:
                    return
                self.snapshot()
                d["moved"] = True
            sel = [self.find_obj(i) for i in self.sel]
            if not all(self.allowed(o, "x") for o in sel if o):
                dx = 0
            if not all(self.allowed(o, "y") for o in sel if o):
                if abs(dy) * self.zoom > 30 and not d["warned"]:
                    d["warned"] = True
                    self.toast.show("Nel gioco si sposta solo in orizzontale (sta sul fondale o galleggia). "
                                    "Per forzarlo: 'Movimento libero' a destra.", "warn", 3600)
                dy = 0
            first = sel[0] if sel else None
            if first is not None and self.snap_on.get() and not (e.state & 0x20000):
                fx, fy = d["orig"][first["id"]]
                nx, ny = self.snap_pos(first, fx + dx, fy + dy, exclude=set(d["orig"].keys()))
                dx = nx - fx if self.allowed(first, "x") else 0
                dy = ny - fy if self.allowed(first, "y") else 0
            for i, (x0, y0) in d["orig"].items():
                o = self.find_obj(i)
                if o is None:
                    continue
                nx, ny = round(x0 + dx, 1), round(y0 + dy, 1)
                px_, py_ = d["last"].get(i, (x0, y0))
                if (nx, ny) != (px_, py_):
                    self.cv.move("o_" + i, (nx - px_) * self.zoom, (ny - py_) * self.zoom)
                o["x"], o["y"] = nx, ny
                d["last"][i] = (nx, ny)
            self.update_coords()
        elif d["kind"] == "box":
            d["b"] = (e.x, e.y)
            self.cv.delete("boxsel")
            (ax, ay), (bx, by) = d["a"], d["b"]
            self.cv.create_rectangle(ax, ay, bx, by, outline=ui.SELECT, dash=(4, 3), tags="boxsel")

    def on_release(self, e):
        d = self.drag
        self.drag = None
        if d and d["kind"] == "box":
            (ax, ay), (bx, by) = d["a"], d["b"]
            x0, x1 = sorted((ax, bx))
            y0, y1 = sorted((ay, by))
            if x1 - x0 > 4 and y1 - y0 > 4:
                a0 = self.to_world(x0, y0)
                a1 = self.to_world(x1, y1)
                for o in self.all_objs():
                    if not self.pickable(o):
                        continue
                    bb = self.obj_box(o)
                    if bb[0] >= a0[0] and bb[2] <= a1[0] and bb[1] >= a0[1] and bb[3] <= a1[1] and o["id"] not in self.sel:
                        self.sel.append(o["id"])
        if d and d["kind"] == "pan":
            self.cv.configure(cursor="fleur" if self.space else ("plus" if self.mode else ""))
        if d and d["kind"] == "move" and d["moved"]:
            self.mini_dirty()
            self.update_title()
        self.refresh_objs()
        self.refresh_props()
        self.render()

    def on_motion(self, e):
        self.mouse = (e.x, e.y)
        if self.mode:
            self.render(light=True)
        else:
            h = self.hit(e.x, e.y) if not self.space else None
            if h != self.hover:
                self.hover = h
                self.cv.delete("hover")
                if h and h not in self.sel:
                    self._draw_outline(self.find_obj(h), ui.G300, (3, 3), "hover")
                self.cv.configure(cursor="fleur" if (h or self.space) else "")
        self.update_coords()

    # ================================================================== aggancio
    def obj_box(self, o):
        if self.is_marker(o):
            return self.marker_box(o)
        return bbox(inst_corners(o, self.blocks[o["block"]].size))

    def marker_box(self, m):
        if m["type"] == "astronauta (scala)":
            h = m["h"] or 147
            return [m["x"] - h * 0.18, m["y"] - h, m["x"] + h * 0.18, m["y"]]
        if m["type"] == "limite":
            b = self.level()["bounds"]
            return [m["x"] - 4, b[1], m["x"] + 4, b[3]]
        if m["w"] > 0 and m["h"] > 0:
            return [m["x"] - m["w"] / 2, m["y"] - m["h"] / 2, m["x"] + m["w"] / 2, m["y"] + m["h"] / 2]
        return [m["x"] - 8, m["y"] - 8, m["x"] + 8, m["y"] + 8]

    def snap_pos(self, o, x, y, exclude=()):
        """posizione agganciata: bordi degli altri oggetti (A), altrimenti griglia (G)"""
        old = (o["x"], o["y"])
        o["x"], o["y"] = x, y
        bb = self.obj_box(o)
        o["x"], o["y"] = old
        dx = dy = None
        if self.snap_on.get():
            tol = 8 / self.zoom
            bestx, besty = tol, tol
            for p in self.level()["instances"]:
                if p["id"] in exclude or p["id"] == o["id"] or not self.visible(p) or p.get("layer") in ("sfondo", "acqua"):
                    continue
                q = self.obj_box(p)
                if q[2] - q[0] > 5000:
                    continue
                for a in (bb[0], bb[2]):
                    for b in (q[0], q[2]):
                        if abs(b - a) < bestx:
                            bestx, dx = abs(b - a), b - a
                for a in (bb[1], bb[3]):
                    for b in (q[1], q[3]):
                        if abs(b - a) < besty:
                            besty, dy = abs(b - a), b - a
        if self.grid_on.get():
            g = self.grid
            if dx is None:
                dx = round(bb[0] / g) * g - bb[0]
            if dy is None:
                dy = round(bb[1] / g) * g - bb[1]
        return round(x + (dx or 0), 1), round(y + (dy or 0), 1)

    # ================================================================== disegno
    def inst_image(self, it, b):
        """immagine dell'oggetto alla scala dello schermo; usa le versioni rimpicciolite e, se e' enorme, solo la parte visibile"""
        z = self.zoom
        esx, esy = abs(it["scale_x"]) * z, abs(it["scale_y"]) * z
        e = max(esx, esy)
        L = 0
        while e * (2 ** (L + 1)) <= 1.0 and min(b.size) / (2 ** (L + 1)) >= 8:
            L += 1
        src = b.level(L)
        k = 2 ** L
        w, h = b.size
        tw, th = max(1, int(round(w * esx))), max(1, int(round(h * esy)))
        cw, ch = self.cv.winfo_width(), self.cv.winfo_height()
        rs = Image.BILINEAR if e < 2 else Image.NEAREST
        if it["rotation"] % 360 == 0:
            cx, cy = self.to_scr(it["x"], it["y"])
            left, top = cx - tw / 2, cy - th / 2
            if left > cw or top > ch or left + tw < 0 or top + th < 0:
                return None, 0, 0
            if tw * th <= 4_000_000:
                key = (it["block"], "full", L, tw, th, it["flip_h"], it["flip_v"])
                im = self._cache.get(key)
                if im is None:
                    c = src
                    if it["flip_h"]:
                        c = c.transpose(Image.FLIP_LEFT_RIGHT)
                    if it["flip_v"]:
                        c = c.transpose(Image.FLIP_TOP_BOTTOM)
                    im = ImageTk.PhotoImage(c.resize((tw, th), rs))
                    self._cache_put(key, im)
                return im, left, top
            # enorme: solo la parte visibile
            vx0, vy0 = max(0, left), max(0, top)
            vx1, vy1 = min(cw, left + tw), min(ch, top + th)
            u0, u1 = (vx0 - left) / esx, (vx1 - left) / esx
            v0, v1 = (vy0 - top) / esy, (vy1 - top) / esy
            if it["flip_h"]:
                u0, u1 = w - u1, w - u0
            if it["flip_v"]:
                v0, v1 = h - v1, h - v0
            box = (max(0, int(u0 // k)), max(0, int(v0 // k)), min(src.size[0], int(math.ceil(u1 / k)) + 1),
                   min(src.size[1], int(math.ceil(v1 / k)) + 1))
            key = (it["block"], box, L, round(esx, 5), round(esy, 5), it["flip_h"], it["flip_v"])
            im = self._cache.get(key)
            if im is None:
                c = src.crop(box)
                if it["flip_h"]:
                    c = c.transpose(Image.FLIP_LEFT_RIGHT)
                if it["flip_v"]:
                    c = c.transpose(Image.FLIP_TOP_BOTTOM)
                im = ImageTk.PhotoImage(c.resize((max(1, int(round(c.size[0] * k * esx))), max(1, int(round(c.size[1] * k * esy)))), rs))
                self._cache_put(key, im)
            bx0 = box[0] * k if not it["flip_h"] else w - box[2] * k
            by0 = box[1] * k if not it["flip_v"] else h - box[3] * k
            return im, left + bx0 * esx, top + by0 * esy
        key = (it["block"], "rot", L, tw, th, it["flip_h"], it["flip_v"], it["rotation"])
        im = self._cache.get(key)
        if im is None:
            if tw * th > 16e6:
                return None, 0, 0
            c = src
            if it["flip_h"]:
                c = c.transpose(Image.FLIP_LEFT_RIGHT)
            if it["flip_v"]:
                c = c.transpose(Image.FLIP_TOP_BOTTOM)
            c = c.resize((tw, th), Image.BILINEAR).rotate(-it["rotation"], expand=True, resample=Image.BICUBIC)
            im = ImageTk.PhotoImage(c)
            self._cache_put(key, im)
        cx, cy = self.to_scr(it["x"], it["y"])
        return im, cx - im.width() / 2, cy - im.height() / 2

    def _cache_put(self, key, im):
        if len(self._cache) > 260:
            for k in list(self._cache.keys())[:120]:
                del self._cache[k]
        self._cache[key] = im

    def render(self, light=False):
        c = self.cv
        c.delete("all")
        self._imgs = []
        self.hover = None
        if not self.levels:
            return
        L = self.level()
        cw, ch = c.winfo_width(), c.winfo_height()
        b = L["bounds"]
        x0, y0 = self.to_scr(b[0], b[1])
        x1, y1 = self.to_scr(b[2], b[3])
        c.create_rectangle(x0, y0, x1, y1, fill=L.get("background", "#16241f"), outline=ui.G600)
        if "floor_y" in L:
            _, fy = self.to_scr(0, L["floor_y"])
        for it in sorted(L["instances"], key=lambda i: i["z"]):
            if not self.visible(it):
                continue
            bk = self.blocks.get(it["block"])
            if not bk:
                continue
            im, px_, py_ = self.inst_image(it, bk)
            if im is not None:
                self._imgs.append(im)
                c.create_image(px_, py_, image=im, anchor="nw", tags=("o_" + it["id"],))
        if self.grid_on.get() and self.grid * self.zoom >= 5:
            step = self.grid
            while step * self.zoom < 12:
                step *= 2
            gx = math.floor(max(b[0], self.ox) / step) * step
            gx1 = min(b[2], self.ox + cw / self.zoom)
            while gx <= gx1:
                sx, _ = self.to_scr(gx, 0)
                c.create_line(sx, max(0, y0), sx, min(ch, y1), fill="#ffffff", stipple="gray12")
                gx += step
            gy = math.floor(max(b[1], self.oy) / step) * step
            gy1 = min(b[3], self.oy + ch / self.zoom)
            while gy <= gy1:
                _, sy = self.to_scr(0, gy)
                c.create_line(max(0, x0), sy, min(cw, x1), sy, fill="#ffffff", stipple="gray12")
                gy += step
        if self.coll_on.get():
            for it in L["instances"]:
                if not self.visible(it) or not it["collide"]:
                    continue
                bk = self.blocks.get(it["block"])
                if not bk or not bk.shapes:
                    continue
                f = inst_matrix(it, bk.size)
                for s, outl in zip(bk.shapes, bk.outl):
                    pts = [self.to_scr(*f(*p)) for p in outl]
                    if len(pts) < 2:
                        continue
                    col = ui.TAG_COL.get(s["tag"], "#ffffff")
                    flat = [v for p in pts for v in p]
                    if s["closed"] and len(pts) >= 3:
                        c.create_polygon(*flat, fill=col, stipple="gray12", outline=col, width=2, tags=("o_" + it["id"],))
                    else:
                        c.create_line(*flat, fill=col, width=3, tags=("o_" + it["id"],))
        for m in L["markers"]:
            if self.visible(m):
                self.draw_marker(m)
        for oid in self.sel:
            o = self.find_obj(oid)
            if o is not None:
                self._draw_outline(o, ui.SELECT, (6, 3), "o_" + oid, width=2)
        for oid in self.followers(self.sel):
            o = self.find_obj(oid)
            if o is not None:
                self._draw_outline(o, ui.ACCENT, (2, 4), "o_" + oid, width=1)
        for o in self.all_objs():
            if self.visible(o) and self.is_changed(o):
                bb = self.obj_box(o)
                sx, sy = self.to_scr(bb[0], bb[1])
                if -20 < sx < cw and -20 < sy < ch:
                    r = ui.px(4)
                    c.create_oval(sx - r, sy - r, sx + r, sy + r, fill=ui.WARN, outline=ui.CANVAS_BG, tags=("o_" + o["id"],))
        if self.mode and self.mode[0] == "place":
            bk = self.blocks.get(self.mode[1])
            if bk:
                wx, wy = self.to_world(*self.mouse)
                ghost = self.norm_inst({"id": "_", "block": bk.id, "x": wx, "y": wy})
                gx, gy = self.snap_pos(ghost, wx, wy)
                ghost["x"], ghost["y"] = gx, gy
                im, px_, py_ = self.inst_image(ghost, bk)
                if im is not None:
                    self._imgs.append(im)
                    c.create_image(px_, py_, image=im, anchor="nw")
                pts = [self.to_scr(*p) for p in inst_corners(ghost, bk.size)]
                c.create_polygon(*[v for p in pts for v in p], fill="", outline=ui.ACCENT, dash=(3, 3))
        if self.help_on:
            self._draw_help()
        self.zoom_lbl.configure(text="%d%%" % round(self.zoom * 100))
        self.update_status()
        self.draw_mini_view()

    def _draw_outline(self, o, col, dash, tag, width=1):
        c = self.cv
        if self.is_marker(o):
            bb = self.marker_box(o)
            p0, p1 = self.to_scr(bb[0], bb[1]), self.to_scr(bb[2], bb[3])
            c.create_rectangle(p0[0] - 3, p0[1] - 3, p1[0] + 3, p1[1] + 3, outline=col, dash=dash, width=width, tags=(tag,))
        else:
            pts = [self.to_scr(*p) for p in inst_corners(o, self.blocks[o["block"]].size)]
            c.create_polygon(*[v for p in pts for v in p], fill="", outline=col, dash=dash, width=width, tags=(tag,))
            if col == ui.SELECT:
                r = ui.px(3)
                for (x, y) in pts:
                    c.create_rectangle(x - r, y - r, x + r, y + r, fill=ui.SELECT, outline="#000000", tags=(tag,))

    def draw_marker(self, m):
        c = self.cv
        tag = ("o_" + m["id"],)
        col = MARKER_COL.get(m["type"], "#c7cfcb")
        x, y = self.to_scr(m["x"], m["y"])
        f = ui.F["smallb"]
        if m["type"] == "astronauta (scala)":
            h = (m["h"] or 147) * self.zoom
            c.create_oval(x - h * 0.11, y - h, x + h * 0.11, y - h * 0.78, fill=col, outline="", tags=tag)
            c.create_rectangle(x - h * 0.15, y - h * 0.78, x + h * 0.15, y - h * 0.32, fill=col, outline="", tags=tag)
            c.create_rectangle(x - h * 0.13, y - h * 0.32, x - h * 0.02, y, fill=col, outline="", tags=tag)
            c.create_rectangle(x + h * 0.02, y - h * 0.32, x + h * 0.13, y, fill=col, outline="", tags=tag)
            if h > 30:
                c.create_text(x, y - h - 10, text="%s (%d px)" % (m["name"], m["h"] or 147), fill=col, font=ui.F["small"], tags=tag)
            return
        label = self.zoom >= 0.12 or m["id"] in self.sel
        if m["type"] == "limite":
            b = self.level()["bounds"]
            _, ya = self.to_scr(0, b[1])
            _, yb = self.to_scr(0, b[3])
            c.create_line(x, ya, x, yb, fill=col, dash=(6, 5), width=2, tags=tag)
            _, ty = self.to_scr(0, m["y"])
            if label:
                c.create_text(x + 6, ty - 160 * self.zoom - 8, text=m["name"], anchor="sw", fill=col, font=f, tags=tag)
            return
        if m["w"] > 0 and m["h"] > 0:
            bb = self.marker_box(m)
            p0, p1 = self.to_scr(bb[0], bb[1]), self.to_scr(bb[2], bb[3])
            c.create_rectangle(p0[0], p0[1], p1[0], p1[1], outline=col, dash=(8, 4), width=2, tags=tag)
            if label:
                c.create_text(p0[0] + 4, p0[1] - 4, anchor="sw", text=m["name"], fill=col, font=f, tags=tag)
            return
        r = ui.px(8)
        c.create_polygon(x, y - r, x + r, y, x, y + r, x - r, y, fill=col, outline="#000000", tags=tag)
        if label:
            c.create_text(x + r + 4, y, anchor="w", text=m["name"], fill=col, font=f, tags=tag)

    def _draw_help(self):
        c = self.cv
        px = ui.px
        lines = HELP.split("\n")
        w, h = px(900), px(22) + len(lines) * px(17) + px(20)
        if self._help_img is None or self._help_img.width() != w:
            self._help_img = ImageTk.PhotoImage(ui.rr_image(w, h, px(12), ui.G850, outline=ui.G600))
        x, y = px(16), px(16)
        c.create_image(x, y, image=self._help_img, anchor="nw")
        c.create_text(x + px(18), y + px(14), text="COMANDI  ·  H per chiudere", anchor="nw", fill=ui.ACCENT, font=ui.F["cap"])
        c.create_text(x + px(18), y + px(34), text="\n".join(l.rstrip() for l in lines), anchor="nw", fill=ui.FG2, font=ui.F["mono"])

    def update_status(self):
        if self.mode:
            txt = "Clic nel livello per mettere l'immagine  ·  MAIUSC: ne metti altre  ·  ESC: annulla"
        elif self.sel:
            txt = "Trascina per spostare  ·  frecce: 1 px (MAIUSC 10)  ·  doppio clic: collisioni  ·  R: torna com'era"
        else:
            txt = "Clic su un oggetto per sceglierlo  ·  rotellina: zoom  ·  tasto destro: sposta la vista  ·  H: tutti i comandi"
        self.status.configure(text=txt)

    def update_coords(self):
        wx, wy = self.to_world(*self.mouse)
        t = "x %6.0f   y %6.0f" % (wx, wy)
        L = self.level() if self.levels else None
        if L and "floor_y" in L:
            t += "   (%+.0f sopra il fondale)" % (L["floor_y"] - wy)
        self.coords.configure(text=t)

    # ================================================================== striscia di navigazione
    def mini_dirty(self):
        if self._mini_job:
            self.root.after_cancel(self._mini_job)
        self._mini_job = self.root.after(220, self.build_mini)

    def build_mini(self):
        self._mini_job = None
        if not self.levels:
            return
        L = self.level()
        mw, mh = max(self.mini.winfo_width(), 100), max(self.mini.winfo_height(), 20)
        b = L["bounds"]
        k = min(mw / (b[2] - b[0]), mh / (b[3] - b[1]))
        W, H = max(1, int((b[2] - b[0]) * k)), max(1, int((b[3] - b[1]) * k))
        out = Image.new("RGBA", (W, H), ui.rgba(L.get("background", "#16241f"), 255))
        for it in sorted(L["instances"], key=lambda i: i["z"]):
            if not self.visible(it):
                continue
            bk = self.blocks.get(it["block"])
            if not bk:
                continue
            e = abs(it["scale_x"]) * k
            lv = 0
            while e * (2 ** (lv + 1)) <= 1.0 and min(bk.size) / (2 ** (lv + 1)) >= 4:
                lv += 1
            src = bk.level(lv)
            tw, th = max(1, int(bk.size[0] * abs(it["scale_x"]) * k)), max(1, int(bk.size[1] * abs(it["scale_y"]) * k))
            im = src.resize((tw, th), Image.BILINEAR)
            if it["flip_h"]:
                im = im.transpose(Image.FLIP_LEFT_RIGHT)
            if it["rotation"] % 360:
                im = im.rotate(-it["rotation"], expand=True)
            x = int((it["x"] - b[0]) * k - im.size[0] / 2)
            y = int((it["y"] - b[1]) * k - im.size[1] / 2)
            try:
                out.alpha_composite(im, (max(0, x), max(0, y)), (max(0, -x), max(0, -y)))
            except ValueError:
                pass
        self._mini = ImageTk.PhotoImage(out)
        self._mini_k = (k, (mw - W) / 2, (mh - H) / 2)
        self.draw_mini_view()

    def draw_mini_view(self):
        c = self.mini
        c.delete("all")
        if self._mini is None or self._mini_k is None or not self.levels:
            return
        k, ox, oy = self._mini_k
        c.create_image(ox, oy, image=self._mini, anchor="nw")
        b = self.level()["bounds"]
        cw, ch = self.cv.winfo_width(), self.cv.winfo_height()
        a = self.to_world(0, 0)
        z = self.to_world(cw, ch)
        x0, y0 = ox + (a[0] - b[0]) * k, oy + (a[1] - b[1]) * k
        x1, y1 = ox + (z[0] - b[0]) * k, oy + (z[1] - b[1]) * k
        c.create_rectangle(x0, y0, x1, y1, outline=ui.SELECT, width=2)
        for oid in self.sel:
            o = self.find_obj(oid)
            if o:
                bb = self.obj_box(o)
                c.create_rectangle(ox + (bb[0] - b[0]) * k, oy + (bb[1] - b[1]) * k, ox + (bb[2] - b[0]) * k,
                                   oy + (bb[3] - b[1]) * k, outline=ui.SELECT)

    def on_mini(self, e):
        if self._mini_k is None:
            return
        k, ox, oy = self._mini_k
        b = self.level()["bounds"]
        wx = b[0] + (e.x - ox) / k
        wy = b[1] + (e.y - oy) / k
        cw, ch = self.cv.winfo_width(), self.cv.winfo_height()
        self.ox = wx - cw / 2 / self.zoom
        self.oy = wy - ch / 2 / self.zoom
        self.render()

    # ================================================================== riporta nel gioco
    def game_dir(self):
        g = (self.pkg.get("gioco") or {}).get("cartella", "") if self.pkg else ""
        return g

    def riporta(self):
        if not self.pkg:
            ui.info(self.root, "Riporta nel gioco", "Questo livello non viene da un pacchetto del gioco: usa \"Pacchetto per Claude\".")
            return
        game = self.game_dir()
        if not game or not os.path.isdir(game):
            ui.info(self.root, "Cartella del gioco", "Non trovo la cartella del gioco (%s). Scegli quella giusta." % (game or "?"))
            g = filedialog.askdirectory(parent=self.root, title="Cartella del gioco (quella con project.godot)")
            if not g or not os.path.exists(os.path.join(g, "project.godot")):
                return
            self.pkg.setdefault("gioco", {})["cartella"] = g
            self.dirty = True
            game = g
        proj = {"levels": self.levels, "pacchetto": self.pkg,
                "blocks": [dict(b.extra, id=b.id, size=list(b.size)) for b in self.blocks.values()]}
        items = R.plan(proj, game)
        if not items:
            ui.info(self.root, "Riporta nel gioco", "Non c'e' niente da riportare: nessun oggetto e' stato spostato rispetto al gioco.")
            return
        self._riporta_dialog(items, proj, game)

    def _riporta_dialog(self, items, proj, game):
        px = ui.px
        d = ui.Dialog(self.root, "Riporta nel gioco")
        tk.Label(d.body, text="Riporta nel gioco", bg=ui.PANEL, fg=ui.FG, font=ui.F["sec"], anchor="w").pack(fill="x")
        ok_rows = sum(1 for it in items for r in it["righe"] if "errore" not in r)
        probs = sum(1 for it in items if it["problemi"] or any("errore" in r for r in it["righe"]))
        tk.Label(d.body, text="Gioco: %s\n%d numeri da cambiare nel codice%s." %
                 (game, ok_rows, ("  ·  %d cose le sistema Claude" % probs) if probs else ""),
                 bg=ui.PANEL, fg=ui.FG2, font=ui.F["small"], anchor="w", justify="left").pack(fill="x", pady=(px(4), px(10)))
        box = tk.Frame(d.body, bg=ui.FIELD, highlightthickness=1, highlightbackground=ui.LINE)
        box.pack(fill="both", expand=True)
        t = tk.Text(box, width=104, height=22, wrap="none", bg=ui.FIELD, fg=ui.FG2, relief="flat", font=ui.F["mono"],
                    padx=px(10), pady=px(8), insertbackground=ui.FG)
        sb = ttk.Scrollbar(box, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        t.pack(side="left", fill="both", expand=True)
        t.tag_configure("name", foreground=ui.FG, font=ui.F["bold"])
        t.tag_configure("what", foreground=ui.MUTED, font=ui.F["small"])
        t.tag_configure("old", foreground="#ff9a9a")
        t.tag_configure("new", foreground=ui.ACCENT_HI)
        t.tag_configure("warn", foreground=ui.WARN, font=ui.F["small"])
        t.tag_configure("file", foreground=ui.G300, font=ui.F["small"])
        for it in items:
            t.insert("end", it["nome"], "name")
            t.insert("end", "   " + it["cosa"] + "\n", "what")
            for r in it["righe"]:
                if "errore" in r:
                    t.insert("end", "   %s: %s\n" % (r["file"], r["errore"]), "warn")
                    continue
                t.insert("end", "   %s, riga %d\n" % (r["file"], r["n"]), "file")
                t.insert("end", "     - " + r["pezzo"] + "\n", "old")
                t.insert("end", "     + " + r["nuovo_pezzo"] + "\n", "new")
            for p in it["problemi"] + it.get("avvisi", []):
                t.insert("end", "   ! " + p + "\n", "warn")
            t.insert("end", "\n")
        t.configure(state="disabled")
        tk.Label(d.body, text="Prima di scrivere faccio una copia dei file del gioco in copie_del_gioco/ dentro al pacchetto. "
                 "Le cose segnate con ! finiscono nel pacchetto per Claude.", bg=ui.PANEL, fg=ui.MUTED,
                 font=ui.F["small"], anchor="w", justify="left", wraplength=px(760)).pack(fill="x", pady=(px(8), 0))

        def for_claude():
            p = os.path.join(self.proj_dir(), "modifiche_per_claude.txt")
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(R.report_text(items, self.pkg.get("nome", "")))
                fh.write("\nCartella del gioco: %s\nPacchetto: %s\n" % (game, self.proj_path))
            d.destroy()
            self.toast.show("Scritto %s" % p, "ok", 4000)

        def do_apply():
            d.destroy()
            if not self.save():
                return
            try:
                n, bdir, done = R.apply(proj, items, game, self.proj_dir())
            except Exception as ex:
                ui.info(self.root, "Non riuscito", "Non sono riuscito a scrivere nel gioco.", str(ex))
                return
            left = [it for it in items if it["problemi"] or any("errore" in r for r in it["righe"])]
            if left:
                p = os.path.join(self.proj_dir(), "modifiche_per_claude.txt")
                with open(p, "w", encoding="utf-8") as fh:
                    fh.write(R.report_text(left, self.pkg.get("nome", "")))
            self.undo, self.redo = [], []          # le posizioni "di partenza" ora sono quelle nuove del gioco
            self.save()
            self.refresh_all()
            ui.info(self.root, "Fatto", "Ho cambiato %d numeri nel codice del gioco." % n,
                    "Copia di sicurezza: %s\nElenco delle modifiche: riportato_nel_gioco.txt nel pacchetto.%s" %
                    (bdir, "\nQuello che non si riporta da solo e' in modifiche_per_claude.txt." if left else ""))
        btns = [("Annulla", "TButton", d.destroy), ("Solo il file per Claude", "TButton", for_claude)]
        if ok_rows:
            btns.append(("Scrivi nel gioco", "Accent.TButton", do_apply))
        d.buttons(btns)
        d.show()

    # ================================================================== pacchetto per Claude
    def preview(self, L, max_w=2400, coll=True):
        b = L["bounds"]
        W, H = b[2] - b[0], b[3] - b[1]
        k = min(1.0, max_w / W)
        im = Image.new("RGBA", (max(1, int(W * k)), max(1, int(H * k))), L.get("background", "#16241f"))
        for it in sorted(L["instances"], key=lambda i: i["z"]):
            bk = self.blocks[it["block"]]
            if it.get("hidden"):
                continue
            lv = 0
            e = abs(it["scale_x"]) * k
            while e * (2 ** (lv + 1)) <= 1.0 and min(bk.size) / (2 ** (lv + 1)) >= 8:
                lv += 1
            c = bk.level(lv)
            if it["flip_h"]:
                c = c.transpose(Image.FLIP_LEFT_RIGHT)
            if it["flip_v"]:
                c = c.transpose(Image.FLIP_TOP_BOTTOM)
            tw, th = max(1, int(round(bk.size[0] * abs(it["scale_x"]) * k))), max(1, int(round(bk.size[1] * abs(it["scale_y"]) * k)))
            c = c.resize((tw, th), Image.LANCZOS)
            if it["rotation"] % 360:
                c = c.rotate(-it["rotation"], expand=True, resample=Image.BICUBIC)
            self._paste_clip(im, c, int(round((it["x"] - b[0]) * k - c.size[0] / 2)), int(round((it["y"] - b[1]) * k - c.size[1] / 2)))
        d = ImageDraw.Draw(im)
        if coll:
            for it in L["instances"]:
                bk = self.blocks[it["block"]]
                if not it["collide"] or it.get("hidden"):
                    continue
                f = inst_matrix(it, bk.size)
                for s, outl in zip(bk.shapes, bk.outl):
                    pts = [((q[0] - b[0]) * k, (q[1] - b[1]) * k) for q in (f(*p) for p in outl)]
                    if len(pts) < 2:
                        continue
                    col = ui.TAG_COL.get(s["tag"], "#ffffff")
                    d.line(pts + ([pts[0]] if s["closed"] and len(pts) >= 3 else []), fill=col, width=3)
            for m in L["markers"]:
                col = MARKER_COL.get(m["type"], "#c7c7cc")
                bb = self.marker_box(m) if L is self.level() else [m["x"] - 8, m["y"] - 8, m["x"] + 8, m["y"] + 8]
                bb = [(bb[0] - b[0]) * k, (bb[1] - b[1]) * k, (bb[2] - b[0]) * k, (bb[3] - b[1]) * k]
                d.rectangle(bb, outline=col, width=3)
                d.text((bb[0] + 3, bb[1] - 12), "%s [%s]" % (m["name"], m["type"]), fill=col)
        return im.convert("RGB")

    def _paste_clip(self, dst, src, x, y):
        sx0, sy0 = max(0, -x), max(0, -y)
        sx1, sy1 = min(src.size[0], dst.size[0] - x), min(src.size[1], dst.size[1] - y)
        if sx1 <= sx0 or sy1 <= sy0:
            return
        dst.alpha_composite(src.crop((sx0, sy0, sx1, sy1)), (x + sx0, y + sy0))

    def summary(self, data, items):
        out = ["PACCHETTO LIVELLI PER CLAUDE - Space Exploration", "esportato %s" % data["saved"], ""]
        if self.pkg:
            out.append("Pacchetto: %s  (gioco: %s)" % (self.pkg.get("nome", ""), (self.pkg.get("gioco") or {}).get("cartella", "")))
        out += ["Coordinate: " + data["units"] + ".", "Trasformazione: " + data["transform"] + ".", ""]
        if items:
            out.append(R.report_text(items, self.pkg.get("nome", "") if self.pkg else ""))
        for i, L in enumerate(data["levels"]):
            out += ["", "LIVELLO %d: %s  (bordi %s)  anteprima: anteprime/%s.png" % (i + 1, L["name"], L.get("bounds"), safe_name(L["name"]))]
            if L.get("note"):
                out.append("  nota: " + L["note"])
            out.append("  oggetti dal piu' dietro al piu' davanti:")
            for it in L["instances"]:
                fl = []
                if it["flip_h"]:
                    fl.append("specchiato X")
                if it["flip_v"]:
                    fl.append("specchiato Y")
                if not it["collide"]:
                    fl.append("senza collisioni")
                if it.get("gioco"):
                    fl.append("gioco: " + it["gioco"].get("descrizione", ""))
                out.append("    - %s (%s) = %s  centro (%g, %g)  scala %g  rot %g  bbox %s%s%s" % (
                    it.get("name", it["id"]), it["id"], it["block"], it["x"], it["y"], it["scale_x"], it["rotation"],
                    it["bbox"], ("  [" + ", ".join(fl) + "]") if fl else "", ("  nota: " + it["note"]) if it.get("note") else ""))
            if L["markers"]:
                out.append("  segnaposto:")
                for m in L["markers"]:
                    sz = ("  %gx%g" % (m["w"], m["h"])) if (m["w"] or m["h"]) else ""
                    out.append("    - %s [%s]  (%g, %g)%s%s" % (m["name"], m["type"], m["x"], m["y"], sz,
                                                             ("  nota: " + m["note"]) if m.get("note") else ""))
        return "\n".join(out) + "\n"

    def export(self):
        if not self.save():
            return
        base = self.proj_dir()
        stem = os.path.basename(self.proj_path).replace(".livelli.json", "")
        p = filedialog.asksaveasfilename(parent=self.root, title="Pacchetto per Claude", defaultextension=".zip",
                                         initialdir=base, initialfile="%s_per_Claude_%s.zip" % (stem, time.strftime("%Y%m%d_%H%M")),
                                         filetypes=[("Zip", "*.zip")])
        if not p:
            return
        self.root.configure(cursor="watch")
        self.root.update_idletasks()
        data = self.project_data(for_export=True)
        items = []
        if self.pkg and self.game_dir():
            try:
                items = R.plan({"levels": self.levels, "blocks": [{"id": b.id, "size": list(b.size)} for b in self.blocks.values()]},
                               self.game_dir())
            except Exception:
                items = []
        try:
            with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr("livelli.json", json.dumps(data, ensure_ascii=False, indent=1))
                z.writestr("LEGGIMI_PER_CLAUDE.txt", self.summary(data, items))
                for b in data["blocks"]:
                    z.write(os.path.join(base, b["file"]), b["file"])
                    if b["collisions_file"]:
                        z.write(os.path.join(base, b["collisions_file"]), b["collisions_file"])
                for L in self.levels:
                    buf = io.BytesIO()
                    self.preview(L).save(buf, "PNG")
                    z.writestr("anteprime/%s.png" % safe_name(L["name"]), buf.getvalue())
        except Exception as ex:
            self.root.configure(cursor="")
            ui.info(self.root, "Non riuscito", "Esportazione non riuscita.", str(ex))
            return
        self.root.configure(cursor="")
        ui.info(self.root, "Pacchetto pronto", "Allegalo nella chat con Claude.", p)


def main():
    ui.enable_dpi_awareness()
    root = tk.Tk()
    ui.init(root)
    LevelEditor(root, sys.argv[1] if len(sys.argv) > 1 else None)
    root.mainloop()


if __name__ == "__main__":
    main()
