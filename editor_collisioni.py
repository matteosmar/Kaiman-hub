# -*- coding: utf-8 -*-
"""
EDITOR DELLE COLLISIONI - Space Exploration (KAIMAN)

Disegni sopra un'immagine il bordo delle collisioni e lo salvi in <nome immagine>.collisioni.json (accanto
all'immagine). L'Editor livelli lo legge e lo porta con l'oggetto quando lo sposti.

Avvio:   python editor_collisioni.py [immagine] [file.collisioni.json]
Serve:   Python 3 con Pillow (pip install pillow); numpy per il contorno automatico.

COMANDI
  Strumenti      V modifica    P disegna    T contorno automatico (clic sull'immagine)
  Punti          trascina un punto: lo sposti      clic su un lato: aggiungi un punto e lo trascini
                 tasto destro su un punto: lo togli     MAIUSC + clic: piu' punti insieme
                 trascina sul vuoto: scegli i punti nel rettangolo     CTRL+A: tutti i punti della forma
                 frecce: sposti i punti scelti di 1 px (MAIUSC 10 px, ALT 0,1 px)    CANC: togli i punti scelti
  Forme          trascina dentro una forma: la sposti tutta     N nuova forma     TAB forma dopo
                 C chiusa / aperta     M bordi morbidi / spigoli     CTRL+D duplica
                 con i bordi morbidi: doppio clic su un punto (o B) = punto spigolo (li' la curva fa l'angolo)
  Disegno        clic: un punto (tieni premuto e trascina per metterlo preciso)     clic sul primo punto: chiudi
                 INVIO: finisci     ESC: annulla     CTRL: dritto in orizzontale o verticale
  Vista          rotellina: zoom     tasto destro o centrale trascinando (o SPAZIO): sposti la vista
                 0 adatta     1 zoom 100%     F riempimento     G sbiadisci     S aggancio al contorno (ALT: senza)
  File           CTRL+S salva     CTRL+Z annulla     CTRL+Y ripeti     H questo aiuto
"""
import copy
import json
import math
import os
import sys
import time

try:
    import tkinter as tk
    from tkinter import ttk, filedialog
except ImportError:
    print("Manca tkinter: reinstalla Python da python.org (con l'opzione tcl/tk).")
    sys.exit(1)
try:
    from PIL import Image, ImageTk, ImageEnhance, ImageDraw
except ImportError:
    try:
        from tkinter import messagebox
        r = tk.Tk()
        r.withdraw()
        messagebox.showerror("Editor collisioni", "Manca Pillow.\nApri il prompt dei comandi e scrivi:\n\npip install pillow")
    except Exception:
        print("Manca Pillow: pip install pillow")
    sys.exit(1)

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import kaiman_ui as ui          # noqa: E402
import kaiman_geo as geo        # noqa: E402

FORMAT = "kaiman-collisioni"
VERSION = 2
TAGS = ui.TAGS
HELP = __doc__.split("COMANDI")[1].strip("\n").rstrip()
TOOL_HINT = {
    "edit": "Trascina i punti  ·  clic su un lato aggiunge un punto  ·  tasto destro su un punto lo toglie  ·  "
            "trascina dentro la forma per spostarla",
    "draw": "Clic per mettere i punti  ·  clic sul primo punto per chiudere  ·  INVIO finisce  ·  ESC annulla",
    "trace": "Clic su una parte dell'immagine: il bordo si crea da solo seguendo il disegno",
}


def shape_new(name, tag="solido"):
    return {"name": name, "closed": True, "smooth": False, "tag": tag, "note": "", "points": []}


def shape_norm(s):
    return geo.shape_load(s)


def load_shapes(path):
    d = json.load(open(path, encoding="utf-8"))
    return [shape_norm(s) for s in d.get("shapes", [])]


def shapes_data(shapes, img_path, size):
    out = [geo.shape_dump(s) for s in shapes]
    return {"format": FORMAT, "version": VERSION, "image": os.path.basename(img_path), "image_size": list(size),
            "units": "pixel dell'immagine originale, origine in alto a sinistra, x verso destra, y verso il basso",
            "note_formato": "points = punti di controllo; se smooth e' vero, 'curva' e' il bordo morbido gia' calcolato "
                            "e 'spigoli' sono i punti in cui la curva resta ad angolo",
            "saved": time.strftime("%Y-%m-%d %H:%M"), "shapes": out}


class Editor:
    def __init__(self, root, img_path=None, json_path=None, on_save=None):
        self.root = root
        self.on_save = on_save
        self.standalone = isinstance(root, tk.Tk)
        if not ui.F:
            ui.init(root)
        self.img = None
        self.img_path = None
        self.json_path = None
        self.shapes = []
        self.sel = -1
        self.sel_pts = set()
        self.hover = None
        self.tool = "edit"
        self.drawing = False
        self.zoom = 1.0
        self.ox = self.oy = 0.0
        self.undo, self.redo = [], []
        self.dirty = False
        self.drag = None
        self.mouse = (0, 0)
        self.space = False
        self.fill = tk.BooleanVar(value=True)
        self.fade = tk.BooleanVar(value=False)
        self.snap = tk.BooleanVar(value=True)
        self.help_on = False
        self.eps = tk.DoubleVar(value=3.0)
        self._pyr = []
        self._fpyr = []
        self._edges = None
        self._outl = None
        self._tkimg = None
        self._loupe = None
        self._help_img = None
        self._view_key = None
        self._job = None
        self._build()
        if img_path:
            self.root.after(30, lambda: self.open_image(img_path, json_path))
        else:
            self.render()

    # ================================================================== interfaccia
    def _build(self):
        r = self.root
        px = ui.px
        r.title("Editor collisioni - KAIMAN")
        sw, sh = r.winfo_screenwidth(), r.winfo_screenheight()
        r.geometry("%dx%d" % (min(px(1440), int(sw * 0.92)), min(px(880), int(sh * 0.88))))
        r.minsize(px(980), px(600))
        r.configure(bg=ui.BG)
        r.protocol("WM_DELETE_WINDOW", self.on_close)
        ui.dark_titlebar(r)

        _, self.subtitle, right = ui.header(r, "Editor collisioni", "Nessuna immagine")
        ttk.Button(right, text="Apri immagine", style="Top.TButton", command=self.ask_image).pack(side="left", padx=(0, px(6)))
        ttk.Button(right, text="Apri collisioni", style="Top.TButton", command=self.ask_json).pack(side="left", padx=(0, px(6)))
        self.save_btn = ttk.Button(right, text="Salva", style="TopAccent.TButton", command=self.save)
        self.save_btn.pack(side="left", padx=(0, px(6)))
        ui.Tip(self.save_btn, "CTRL+S")
        ui.icon_button(right, "help", self.toggle_help, "Comandi (H)", style="TopIcon.TButton", text="?").pack(side="left")

        body = tk.Frame(r, bg=ui.BG)
        body.pack(fill="both", expand=True, padx=px(12), pady=(0, px(4)))
        side = ui.Panel(body, width=px(318))
        side.pack(side="right", fill="y", padx=(px(10), 0))
        side.pack_propagate(False)
        main = ui.Panel(body, fill=ui.PANEL2, pad=6)
        main.pack(side="left", fill="both", expand=True)

        # barra degli strumenti sopra la tela
        tb = tk.Frame(main.body, bg=ui.PANEL2)
        tb.pack(side="top", fill="x", pady=(0, px(6)))
        self.tools = ui.Segmented(tb, [("edit", "Modifica", "V: sposta, aggiungi e togli punti"),
                                       ("draw", "Disegna", "P: una forma nuova punto per punto"),
                                       ("trace", "Contorno", "T: clic sull'immagine, il bordo si crea da solo")],
                                  self.set_tool, value="edit")
        self.tools.pack(side="left")
        zf = tk.Frame(tb, bg=ui.PANEL2)
        zf.pack(side="right")
        ui.icon_button(zf, "zoom_out", lambda: self.zoom_at(None, None, 1 / 1.25), "Zoom indietro", "Row.TButton", "-").pack(side="left")
        self.zoom_lbl = tk.Label(zf, text="100%", bg=ui.PANEL2, fg=ui.FG2, font=ui.F["mono"], width=6)
        self.zoom_lbl.pack(side="left")
        ui.icon_button(zf, "zoom_in", lambda: self.zoom_at(None, None, 1.25), "Zoom avanti", "Row.TButton", "+").pack(side="left")
        ui.icon_button(zf, "fit", self.fit, "Adatta alla finestra (0)", "Row.TButton", "[]").pack(side="left", padx=(px(2), px(10)))
        for text, var, tip in (("Aggancio", self.snap, "S: i punti si attaccano al bordo del disegno (ALT tenuto: senza)"),
                               ("Riempimento", self.fill, "F"), ("Sbiadisci", self.fade, "G: immagine piu' scura")):
            t = ui.Toggle(tb, text, var, self._flags_changed, bg=ui.PANEL2)
            t.pack(side="right", padx=(0, px(12)))
            ui.Tip(t, tip)

        self.cv = tk.Canvas(main.body, bg=ui.CANVAS_BG, highlightthickness=0, cursor="crosshair")
        self.cv.pack(fill="both", expand=True)
        self.toast = ui.Toast(self.cv)

        self.status = tk.Label(r, text="", bg=ui.BG, fg=ui.MUTED, font=ui.F["small"], anchor="w")
        self.status.pack(side="bottom", fill="x", padx=px(16), pady=(0, px(8)))
        self.coords = tk.Label(self.status, text="", bg=ui.BG, fg=ui.FG2, font=ui.F["mono"], anchor="e")
        self.coords.pack(side="right")

        self._build_side(side.body)
        self._bind()

    def _build_side(self, p):
        px = ui.px
        bg = ui.PANEL
        ui.section(p, "Forme")
        lf = tk.Frame(p, bg=ui.FIELD, highlightthickness=1, highlightbackground=ui.LINE)
        lf.pack(fill="both", expand=True)
        self.list = tk.Canvas(lf, bg=ui.FIELD, highlightthickness=0, height=px(150))
        self.list.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.list.yview)
        sb.pack(side="right", fill="y")
        self.list.configure(yscrollcommand=sb.set)
        self.list.bind("<Button-1>", self._list_click)
        self.list.bind("<Double-Button-1>", lambda e: self.rename())
        self.list.bind("<MouseWheel>", lambda e: self.list.yview_scroll(int(-e.delta / 120), "units"))
        self.list.bind("<Configure>", lambda e: self.refresh_list())
        row = tk.Frame(p, bg=bg)
        row.pack(fill="x", pady=(px(6), 0))
        ttk.Button(row, text="+ Nuova", command=self.new_shape_draw).pack(side="left")
        ttk.Button(row, text="Duplica", style="Ghost.TButton", command=self.duplicate).pack(side="left", padx=(px(4), 0))
        ttk.Button(row, text="Elimina", style="Ghost.TButton", command=self.delete_shape).pack(side="left", padx=(px(4), 0))

        ui.hline(p, pady=10)
        self.sel_title = tk.Label(p, text="Nessuna forma scelta", bg=bg, fg=ui.FG, font=ui.F["sec"], anchor="w")
        self.sel_title.pack(fill="x")
        self.sel_sub = tk.Label(p, text="Disegnane una con Disegna (P) o Contorno (T)", bg=bg, fg=ui.MUTED,
                                font=ui.F["small"], anchor="w", justify="left", wraplength=px(280))
        self.sel_sub.pack(fill="x", pady=(px(2), px(8)))
        self.shape_box = tk.Frame(p, bg=bg)
        self.shape_box.pack(fill="x")
        g = self.shape_box
        g.columnconfigure(1, weight=1)
        tk.Label(g, text="Nome", bg=bg, fg=ui.MUTED, font=ui.F["small"]).grid(row=0, column=0, sticky="w", pady=px(3))
        self.name_var = tk.StringVar()
        e = ttk.Entry(g, textvariable=self.name_var)
        e.grid(row=0, column=1, sticky="ew", pady=px(3))
        e.bind("<Return>", lambda ev: self.apply_name())
        e.bind("<FocusOut>", lambda ev: self.apply_name())
        tk.Label(g, text="Tipo", bg=bg, fg=ui.MUTED, font=ui.F["small"]).grid(row=1, column=0, sticky="w", pady=px(3), padx=(0, px(10)))
        self.tag_var = tk.StringVar(value=TAGS[0])
        self.tag_cb = ttk.Combobox(g, textvariable=self.tag_var, values=TAGS)
        self.tag_cb.grid(row=1, column=1, sticky="ew", pady=px(3))
        for ev in ("<<ComboboxSelected>>", "<Return>", "<FocusOut>"):
            self.tag_cb.bind(ev, self.apply_tag)
        tk.Label(g, text="Contorno", bg=bg, fg=ui.MUTED, font=ui.F["small"]).grid(row=2, column=0, sticky="w", pady=px(3))
        self.closed_seg = ui.Segmented(g, [(True, "Chiuso", "C: poligono"), (False, "Aperto", "C: linea")],
                                       self.apply_closed, bg=bg)
        self.closed_seg.grid(row=2, column=1, sticky="w", pady=px(3))
        tk.Label(g, text="Bordi", bg=bg, fg=ui.MUTED, font=ui.F["small"]).grid(row=3, column=0, sticky="w", pady=px(3))
        self.smooth_seg = ui.Segmented(g, [(False, "Spigoli", "M"), (True, "Morbidi", "M: curva che passa per i punti")],
                                       self.apply_smooth, bg=bg)
        self.smooth_seg.grid(row=3, column=1, sticky="w", pady=px(3))
        row = tk.Frame(p, bg=bg)
        row.pack(fill="x", pady=(px(8), 0))
        ttk.Button(row, text="Meno punti", command=self.simplify_shape).pack(side="left")
        ttk.Button(row, text="Arrotonda", style="Ghost.TButton", command=self.round_shape).pack(side="left", padx=(px(4), 0))
        self.eps_lbl = tk.Label(row, text="", bg=bg, fg=ui.MUTED, font=ui.F["small"])
        self.eps_lbl.pack(side="right")
        ui.Tip(row.winfo_children()[0], "Toglie i punti che non servono (precisione qui sotto)")
        sc = ui.Slider(p, self.eps, 0.5, 12.0, command=lambda v: self._eps_text())
        sc.pack(fill="x", pady=(px(4), 0))
        ui.Tip(sc, "Precisione per 'Meno punti' e per il contorno automatico: a sinistra piu' fedele, a destra piu' semplice")
        self._eps_text()
        self.eps.trace_add("write", lambda *_: self._eps_text())
        tk.Label(p, text="Nota per Claude", bg=bg, fg=ui.MUTED, font=ui.F["small"], anchor="w").pack(fill="x", pady=(px(8), px(2)))
        self.note = tk.Text(p, height=3, wrap="word", font=ui.F["small"], bg=ui.FIELD, fg=ui.FG, insertbackground=ui.FG,
                            relief="flat", highlightthickness=1, highlightbackground=ui.LINE, highlightcolor=ui.ACCENT,
                            padx=px(6), pady=px(4))
        self.note.pack(fill="x")
        self.note.bind("<KeyRelease>", self.on_note)

        ui.hline(p, pady=10)
        ui.section(p, "Punti scelti")
        pr = tk.Frame(p, bg=bg)
        pr.pack(fill="x")
        self.pt_vars = {}
        for i, k in enumerate(("x", "y")):
            tk.Label(pr, text=k.upper(), bg=bg, fg=ui.MUTED, font=ui.F["smallb"]).pack(side="left", padx=(0 if i == 0 else px(10), px(4)))
            v = tk.StringVar()
            en = ttk.Entry(pr, textvariable=v, width=8, style="Num.TEntry", font=ui.F["mono"])
            en.pack(side="left")
            en.bind("<Return>", lambda ev, k=k: self.apply_point(k))
            en.bind("<FocusOut>", lambda ev, k=k: self.apply_point(k))
            self.pt_vars[k] = (v, en)
        self.corner_btn = ttk.Button(pr, text="Spigolo", style="Ghost.TButton", command=self.toggle_corner)
        self.corner_btn.pack(side="right")
        ui.Tip(self.corner_btn, "B o doppio clic sul punto: con i bordi morbidi la curva fa l'angolo qui")
        self.pt_info = tk.Label(p, text="", bg=bg, fg=ui.MUTED, font=ui.F["small"], anchor="w")
        self.pt_info.pack(fill="x", pady=(px(4), 0))

    def _eps_text(self):
        self.eps_lbl.configure(text="precisione %.1f px" % self.eps.get())

    def _bind(self):
        c, r = self.cv, self.root
        c.bind("<Configure>", lambda e: self.render())
        c.bind("<Motion>", self.on_motion)
        c.bind("<Leave>", lambda e: self._set_hover(None))
        c.bind("<ButtonPress-1>", self.on_left)
        c.bind("<B1-Motion>", self.on_drag)
        c.bind("<ButtonRelease-1>", self.on_release)
        c.bind("<Double-Button-1>", self.on_double)
        c.bind("<ButtonPress-2>", self.on_pan_start)
        c.bind("<B2-Motion>", self.on_drag)
        c.bind("<ButtonRelease-2>", self.on_release)
        c.bind("<ButtonPress-3>", self.on_right)
        c.bind("<B3-Motion>", self.on_drag)
        c.bind("<ButtonRelease-3>", self.on_release)
        c.bind("<MouseWheel>", lambda e: self.zoom_at(e.x, e.y, 1.2 if e.delta > 0 else 1 / 1.2))
        keys = {"v": lambda: self.set_tool("edit", True), "p": lambda: self.set_tool("draw", True),
                "t": lambda: self.set_tool("trace", True), "n": self.new_shape_draw, "c": self.toggle_closed,
                "m": self.toggle_smooth, "h": self.toggle_help, "0": self.fit, "1": lambda: self.set_zoom(1.0),
                "f": lambda: self._toggle(self.fill), "g": lambda: self._toggle(self.fade),
                "s": lambda: self._toggle(self.snap, "Aggancio al contorno"), "b": self.toggle_corner}
        for k, f in keys.items():
            for kk in (k, k.upper()):
                r.bind("<KeyPress-%s>" % kk, lambda e, f=f: None if self._typing(e) else (f(), "break")[1])
        r.bind("<Tab>", lambda e: None if self._typing(e) else (self.next_shape(), "break")[1])
        for k in ("Delete", "BackSpace"):
            r.bind("<%s>" % k, lambda e: None if self._typing(e) else self.delete_points())
        for k, (dx, dy) in (("Left", (-1, 0)), ("Right", (1, 0)), ("Up", (0, -1)), ("Down", (0, 1))):
            r.bind("<KeyPress-%s>" % k, lambda e, dx=dx, dy=dy: None if self._typing(e) else (self.nudge(dx, dy, e), "break")[1])
        r.bind("<Return>", lambda e: None if self._typing(e) else self.finish_draw())
        r.bind("<Escape>", lambda e: self.escape())
        r.bind("<KeyPress-space>", lambda e: None if self._typing(e) else self._space(True))
        r.bind("<KeyRelease-space>", lambda e: self._space(False))
        for k, f in (("z", self.do_undo), ("y", self.do_redo), ("s", self.save), ("d", self.duplicate),
                     ("a", self.select_all)):
            for kk in (k, k.upper()):
                r.bind("<Control-%s>" % kk, lambda e, f=f: None if self._typing(e) and f is self.select_all else (f(), "break")[1])

    def _typing(self, e):
        return isinstance(e.widget, (tk.Text, tk.Entry, ttk.Entry, ttk.Combobox))

    def _space(self, on):
        self.space = on
        self.cv.configure(cursor="fleur" if on else "crosshair")

    def _toggle(self, var, name=None):
        var.set(not var.get())
        if name:
            self.toast.show("%s: %s" % (name, "acceso" if var.get() else "spento"), ms=1400)
        self._flags_changed()

    def _flags_changed(self):
        self._view_key = None
        self.render()

    def set_tool(self, t, from_key=False):
        if self.drawing and t != "draw":
            self.finish_draw()
        self.tool = t
        self.tools.set(t)
        self.hover = None
        self.update_status()
        self.render_overlay()

    # ================================================================== file
    def ask_image(self):
        if not self.confirm_discard():
            return
        p = filedialog.askopenfilename(parent=self.root, title="Scegli l'immagine",
                                       filetypes=[("Immagini", "*.png *.jpg *.jpeg *.webp *.bmp"), ("Tutti i file", "*.*")])
        if p:
            self.open_image(p)

    def ask_json(self):
        if not self.confirm_discard():
            return
        p = filedialog.askopenfilename(parent=self.root, title="Scegli il file delle collisioni",
                                       filetypes=[("Collisioni", "*.collisioni.json *.json"), ("Tutti i file", "*.*")])
        if not p:
            return
        try:
            d = json.load(open(p, encoding="utf-8"))
        except Exception as ex:
            ui.info(self.root, "File illeggibile", "Non riesco a leggere il file.", str(ex))
            return
        img = d.get("image", "")
        cand = os.path.join(os.path.dirname(p), img) if img else ""
        if not cand or not os.path.exists(cand):
            ui.info(self.root, "Manca l'immagine", "Scegli l'immagine di questo file (%s)." % (img or "?"))
            cand = filedialog.askopenfilename(parent=self.root, title="Immagine di %s" % os.path.basename(p))
            if not cand:
                return
        self.open_image(cand, p)

    def open_image(self, path, json_path=None):
        try:
            im = Image.open(path)
            im.load()
        except Exception as ex:
            ui.info(self.root, "Immagine non valida", "Non riesco ad aprire l'immagine.", str(ex))
            return
        self.img = im.convert("RGBA")
        self.img_path = os.path.abspath(path)
        self._pyr = [self.img]
        while max(self._pyr[-1].size) > 600:
            a = self._pyr[-1]
            self._pyr.append(a.resize((max(1, a.size[0] // 2), max(1, a.size[1] // 2)), Image.LANCZOS))
        self._fpyr = [None] * len(self._pyr)
        self._edges = None
        self._outl = None
        self.shapes = []
        self.undo, self.redo = [], []
        self.sel, self.sel_pts = -1, set()
        self.drawing = False
        jp = json_path or self.default_json()
        self.json_path = jp
        if os.path.exists(jp):
            try:
                self.shapes = load_shapes(jp)
            except Exception as ex:
                ui.info(self.root, "Collisioni illeggibili", "Il file delle collisioni non si legge: parto da zero.", str(ex))
        self.sel = 0 if self.shapes else -1
        self.dirty = False
        self._view_key = None
        self.root.after(40, self.fit)
        self.refresh_side()
        self.update_title()
        if not self.shapes:
            self.toast.show("Nessuna collisione ancora: usa Contorno (T) e clicca sul disegno, oppure Disegna (P)", ms=5000)

    def default_json(self):
        return os.path.splitext(self.img_path)[0] + ".collisioni.json"

    def save(self):
        if not self.img:
            return False
        if self.drawing:
            self.finish_draw()
        if not self.json_path:
            self.json_path = self.default_json()
        try:
            with open(self.json_path, "w", encoding="utf-8") as f:
                json.dump(shapes_data(self.shapes, self.img_path, self.img.size), f, ensure_ascii=False, indent=1)
        except Exception as ex:
            ui.info(self.root, "Salvataggio non riuscito", "Non riesco a scrivere il file.", str(ex))
            return False
        self.dirty = False
        self.update_title()
        self.toast.show("Salvato  ·  %s" % os.path.basename(self.json_path), "ok")
        if self.on_save:
            self.on_save()
        return True

    def confirm_discard(self):
        if not self.dirty:
            return True
        a = ui.ask(self.root, "Modifiche non salvate", "Vuoi salvare le collisioni prima?",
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
        n = os.path.basename(self.img_path) if self.img_path else "Nessuna immagine"
        self.root.title("%s%s - Editor collisioni" % ("* " if self.dirty else "", n))
        if self.img:
            info = "%s  ·  %d x %d px" % (n, self.img.size[0], self.img.size[1])
            if self.dirty:
                info += "  ·  modifiche non salvate"
            self.subtitle.configure(text=info, fg=ui.WARN if self.dirty else ui.MUTED)
        else:
            self.subtitle.configure(text=n, fg=ui.MUTED)

    # ================================================================== annulla
    def snapshot(self):
        self.undo.append((copy.deepcopy(self.shapes), self.sel, set(self.sel_pts)))
        if len(self.undo) > 300:
            self.undo.pop(0)
        self.redo = []
        self.dirty = True
        self.update_title()

    def do_undo(self):
        if self.drawing:
            self.drawing = False
        if self.undo:
            self.redo.append((copy.deepcopy(self.shapes), self.sel, set(self.sel_pts)))
            self.shapes, self.sel, self.sel_pts = self.undo.pop()
            self.dirty = True
            self.refresh_side()
            self.render_overlay()
            self.update_title()

    def do_redo(self):
        if self.redo:
            self.undo.append((copy.deepcopy(self.shapes), self.sel, set(self.sel_pts)))
            self.shapes, self.sel, self.sel_pts = self.redo.pop()
            self.dirty = True
            self.refresh_side()
            self.render_overlay()
            self.update_title()

    # ================================================================== forme
    def cur(self):
        return self.shapes[self.sel] if 0 <= self.sel < len(self.shapes) else None

    def _free_name(self, base="forma"):
        names = {s["name"] for s in self.shapes}
        n = 1
        while "%s %d" % (base, n) in names:
            n += 1
        return "%s %d" % (base, n)

    def new_shape_draw(self):
        if not self.img:
            return
        if self.drawing:
            self.finish_draw()
        self.set_tool("draw")
        self.toast.show("Clic sull'immagine per mettere i punti. Clic sul primo punto (o INVIO) per finire.", ms=3500)

    def select_shape(self, i):
        if i != self.sel:
            self.sel = i
            self.sel_pts = set()
        self.refresh_side()
        self.render_overlay()

    def rename(self):
        s = self.cur()
        if not s:
            return
        v = ui.ask_text(self.root, "Rinomina la forma", "Nome (es. pavimento, roccia grande, scalino):", s["name"])
        if v:
            self.snapshot()
            s["name"] = v
            self.refresh_side()
            self.render_overlay()

    def duplicate(self):
        s = self.cur()
        if not s:
            return
        self.snapshot()
        n = copy.deepcopy(s)
        n["name"] += " (copia)"
        d = 12 / max(self.zoom, 0.05)
        n["points"] = [[p[0] + d, p[1] + d] + p[2:] for p in n["points"]]
        self.shapes.insert(self.sel + 1, n)
        self.sel += 1
        self.sel_pts = set()
        self.refresh_side()
        self.render_overlay()

    def delete_shape(self):
        s = self.cur()
        if not s:
            return
        if len(s["points"]) > 2:
            a = ui.ask(self.root, "Elimina forma", "Elimino la forma \"%s\"?" % s["name"],
                       (("Annulla", None), ("Elimina", True)), danger=True, detail="Puoi tornare indietro con CTRL+Z.")
            if not a:
                return
        self.snapshot()
        del self.shapes[self.sel]
        self.sel = min(self.sel, len(self.shapes) - 1)
        self.sel_pts = set()
        self.refresh_side()
        self.render_overlay()

    def move_shape(self, d):
        i, j = self.sel, self.sel + d
        if i < 0 or j < 0 or j >= len(self.shapes):
            return
        self.snapshot()
        self.shapes[i], self.shapes[j] = self.shapes[j], self.shapes[i]
        self.sel = j
        self.refresh_side()
        self.render_overlay()

    def next_shape(self):
        if self.shapes:
            self.select_shape((self.sel + 1) % len(self.shapes))

    def toggle_closed(self):
        s = self.cur()
        if s:
            self.apply_closed(not s["closed"])

    def toggle_smooth(self):
        s = self.cur()
        if s:
            self.apply_smooth(not s["smooth"])

    def apply_closed(self, v):
        s = self.cur()
        if s and s["closed"] != v:
            self.snapshot()
            s["closed"] = v
            self.refresh_side()
            self.render_overlay()

    def apply_smooth(self, v):
        s = self.cur()
        if s and s["smooth"] != v:
            self.snapshot()
            s["smooth"] = v
            msg = "Bordi morbidi: la curva passa per i punti. Ne bastano pochi."
            if v and not any(geo.is_corner(p) for p in s["points"]):
                # gli angoli vivi (piu' di 70 gradi) restano spigoli, cosi' i lati dritti non si gonfiano
                k = geo.mark_corners(s["points"], s["closed"], 70.0)
                if k:
                    msg = "Bordi morbidi. %d angoli vivi restano spigoli (quadratini): doppio clic su un punto per cambiarlo." % k
            self.refresh_side()
            self.render_overlay()
            if v:
                self.toast.show(msg, ms=3600)

    def apply_name(self):
        s = self.cur()
        v = self.name_var.get().strip()
        if s and v and v != s["name"]:
            self.snapshot()
            s["name"] = v
            self.refresh_list()
            self.render_overlay()

    def apply_tag(self, e=None):
        s = self.cur()
        t = self.tag_var.get().strip() or "solido"
        if s and t != s["tag"]:
            self.snapshot()
            s["tag"] = t
            self.refresh_side()
            self.render_overlay()

    def on_note(self, e=None):
        s = self.cur()
        if s:
            t = self.note.get("1.0", "end").strip()
            if t != s["note"]:
                s["note"] = t
                self.dirty = True
                self.update_title()

    def simplify_shape(self):
        s = self.cur()
        if not s or len(s["points"]) < 4:
            return
        n0 = len(s["points"])
        pts = geo.simplify(s["points"], self.eps.get(), s["closed"])
        if len(pts) < n0:
            self.snapshot()
            s["points"] = pts
            self.sel_pts = set()
            self.refresh_side()
            self.render_overlay()
        self.toast.show("Punti: %d  ->  %d" % (n0, len(s["points"])), ms=1800)

    def round_shape(self):
        s = self.cur()
        if not s or len(s["points"]) < 3:
            return
        self.snapshot()
        s["points"] = geo.chaikin(s["points"], s["closed"], 1)
        self.sel_pts = set()
        self.refresh_side()
        self.render_overlay()
        self.toast.show("Spigoli arrotondati: %d punti. 'Meno punti' li riduce di nuovo." % len(s["points"]), ms=2400)

    # ================================================================== punti
    def select_all(self):
        s = self.cur()
        if s:
            self.sel_pts = set(range(len(s["points"])))
            self.refresh_points()
            self.render_overlay()

    def delete_points(self):
        s = self.cur()
        if not s:
            return
        if not self.sel_pts:
            if self.drawing and s["points"]:
                self.snapshot()
                s["points"].pop()
                self.render_overlay()
            return
        self.snapshot()
        s["points"] = [p for j, p in enumerate(s["points"]) if j not in self.sel_pts]
        self.sel_pts = set()
        self.refresh_side()
        self.render_overlay()

    def nudge(self, dx, dy, e):
        s = self.cur()
        if not s or not self.sel_pts:
            return
        k = 10.0 if (e.state & 0x0001) else (0.1 if (e.state & 0x20000) else 1.0)
        self.snapshot()
        for j in self.sel_pts:
            s["points"][j][0] = round(s["points"][j][0] + dx * k, 1)
            s["points"][j][1] = round(s["points"][j][1] + dy * k, 1)
        self.refresh_points()
        self.render_overlay()

    def apply_point(self, k):
        s = self.cur()
        if not s or len(self.sel_pts) != 1:
            return
        j = next(iter(self.sel_pts))
        try:
            v = float(self.pt_vars[k][0].get().replace(",", "."))
        except ValueError:
            self.refresh_points()
            return
        i = 0 if k == "x" else 1
        if abs(s["points"][j][i] - v) > 1e-6:
            self.snapshot()
            s["points"][j][i] = v
            self.render_overlay()

    # ================================================================== pannello
    def refresh_side(self):
        self.refresh_list()
        s = self.cur()
        if s:
            self.sel_title.configure(text=s["name"])
            self.sel_sub.configure(text="%d punti  ·  %s  ·  %s" % (len(s["points"]), "chiusa" if s["closed"] else "aperta",
                                                                   "bordi morbidi" if s["smooth"] else "spigoli"))
            self.name_var.set(s["name"])
            self.tag_var.set(s["tag"])
            self.closed_seg.set(s["closed"])
            self.smooth_seg.set(s["smooth"])
            self.note.delete("1.0", "end")
            self.note.insert("1.0", s["note"])
        else:
            self.sel_title.configure(text="Nessuna forma scelta")
            self.sel_sub.configure(text="Disegnane una con Disegna (P) o Contorno (T)")
            self.name_var.set("")
            self.note.delete("1.0", "end")
        self.refresh_points()

    def refresh_points(self):
        s = self.cur()
        if s and len(self.sel_pts) == 1:
            j = next(iter(self.sel_pts))
            if j < len(s["points"]):
                p = s["points"][j]
                for k, i in (("x", 0), ("y", 1)):
                    self.pt_vars[k][0].set("%.1f" % p[i])
                    self.pt_vars[k][1].state(["!disabled"])
                self.pt_info.configure(text="punto %d di %d%s" % (j + 1, len(s["points"]),
                                                               "  ·  spigolo" if geo.is_corner(p) else ""))
                self.corner_btn.state(["!disabled"])
                return
        for k in ("x", "y"):
            self.pt_vars[k][0].set("")
            self.pt_vars[k][1].state(["disabled"])
        self.corner_btn.state(["!disabled"] if (s and self.sel_pts) else ["disabled"])
        if s and self.sel_pts:
            self.pt_info.configure(text="%d punti scelti: frecce per spostarli, CANC per toglierli" % len(self.sel_pts))
        else:
            self.pt_info.configure(text="Clic su un punto per sceglierlo")

    def refresh_list(self):
        c = self.list
        c.delete("all")
        px = ui.px
        w = max(c.winfo_width(), px(200))
        rh = px(34)
        if not self.shapes:
            c.create_text(px(12), px(16), text="Ancora nessuna forma", anchor="w", fill=ui.MUTED, font=ui.F["small"])
        for i, s in enumerate(self.shapes):
            y = i * rh
            on = i == self.sel
            if on:
                c.create_rectangle(0, y, w, y + rh, fill=ui.G750, outline="")
                c.create_rectangle(0, y, px(3), y + rh, fill=ui.SELECT, outline="")
            col = ui.TAG_COL.get(s["tag"], "#ffffff")
            c.create_oval(px(12), y + rh / 2 - px(5), px(22), y + rh / 2 + px(5), fill=col, outline="")
            c.create_text(px(32), y + px(11), text=s["name"], anchor="w", fill=ui.FG if on else ui.FG2,
                          font=ui.F["bold"] if on else ui.F["base"])
            c.create_text(px(32), y + px(25), text="%s  ·  %d punti%s" % (s["tag"], len(s["points"]),
                                                                       "  ·  morbida" if s["smooth"] else ""),
                          anchor="w", fill=ui.MUTED, font=ui.F["small"])
        c.configure(scrollregion=(0, 0, w, max(len(self.shapes) * rh, 1)))
        if 0 <= self.sel < len(self.shapes) and self.shapes:
            top, bot = c.yview()
            tot = len(self.shapes) * rh
            y0, y1 = self.sel * rh / max(tot, 1), (self.sel + 1) * rh / max(tot, 1)
            if y0 < top or y1 > bot:
                c.yview_moveto(max(0, y0 - (bot - top) / 2))

    def _list_click(self, e):
        i = int(self.list.canvasy(e.y) // ui.px(34))
        if 0 <= i < len(self.shapes):
            if self.drawing:
                self.finish_draw()
            self.select_shape(i)

    # ================================================================== coordinate e vista
    def to_img(self, sx, sy):
        return self.ox + sx / self.zoom, self.oy + sy / self.zoom

    def to_scr(self, ix, iy, *_):          # (*_: il segno di punto spigolo, se c'e')
        return (ix - self.ox) * self.zoom, (iy - self.oy) * self.zoom

    def fit(self):
        if not self.img:
            return
        cw, ch = max(self.cv.winfo_width(), 50), max(self.cv.winfo_height(), 50)
        w, h = self.img.size
        self.zoom = min(cw / w, ch / h) * 0.92
        self.ox = (w - cw / self.zoom) / 2
        self.oy = (h - ch / self.zoom) / 2
        self.render()

    def set_zoom(self, z):
        cw, ch = self.cv.winfo_width(), self.cv.winfo_height()
        cx, cy = self.to_img(cw / 2, ch / 2)
        self.zoom = z
        self.ox, self.oy = cx - cw / 2 / z, cy - ch / 2 / z
        self.render()

    def zoom_at(self, sx, sy, f):
        if not self.img:
            return
        if sx is None:
            sx, sy = self.cv.winfo_width() / 2, self.cv.winfo_height() / 2
        ix, iy = self.to_img(sx, sy)
        self.zoom = max(0.02, min(48.0, self.zoom * f))
        self.ox, self.oy = ix - sx / self.zoom, iy - sy / self.zoom
        self.render()

    # ================================================================== aggancio al contorno del disegno
    def _edge_index(self):
        if self._edges is not None or self.img is None or geo.np is None:
            return self._edges
        np = geo.np
        a = np.array(self.img.getchannel("A")) >= 128
        e = a & ~(np.roll(a, 1, 0) & np.roll(a, -1, 0) & np.roll(a, 1, 1) & np.roll(a, -1, 1))
        e[0, :] &= a[0, :]
        ys, xs = np.nonzero(e)
        cell = 16
        buckets = {}
        for x, y in zip(xs.tolist(), ys.tolist()):
            buckets.setdefault((x // cell, y // cell), []).append((x + 0.5, y + 0.5))
        self._edges = (cell, buckets)
        return self._edges

    def snap_edge(self, ix, iy, state=0):
        if not self.snap.get() or (state & 0x20000) or self.img is None:
            return ix, iy, False
        idx = self._edge_index()
        if not idx:
            return ix, iy, False
        cell, buckets = idx
        r = ui.px(9) / self.zoom
        best, bd = None, r * r
        cx0, cx1 = int((ix - r) // cell), int((ix + r) // cell)
        cy0, cy1 = int((iy - r) // cell), int((iy + r) // cell)
        for gx in range(cx0, cx1 + 1):
            for gy in range(cy0, cy1 + 1):
                for (x, y) in buckets.get((gx, gy), ()):
                    d = (x - ix) ** 2 + (y - iy) ** 2
                    if d < bd:
                        best, bd = (x, y), d
        if best:
            return best[0], best[1], True
        return ix, iy, False

    def _ortho(self, ix, iy, ref, state):
        if ref is not None and (state & 0x0004):
            if abs(ix - ref[0]) > abs(iy - ref[1]):
                iy = ref[1]
            else:
                ix = ref[0]
        return ix, iy

    # ================================================================== cosa c'e' sotto il mouse
    def hit(self, sx, sy):
        pick = ui.px(9)
        best, bd = None, pick * pick
        order = ([self.sel] if self.sel >= 0 else []) + [i for i in range(len(self.shapes)) if i != self.sel]
        for i in order:
            for j, p in enumerate(self.shapes[i]["points"]):
                x, y = self.to_scr(*p)
                d = (x - sx) ** 2 + (y - sy) ** 2
                if d < bd:
                    best, bd = ("pt", i, j), d
            if best and i == self.sel:
                return best
        if best:
            return best
        s = self.cur()
        if s and len(s["points"]) >= 2 and not self.drawing:
            ix, iy = self.to_img(sx, sy)
            res = self._edge_hit(s, ix, iy)
            if res:
                k, qx, qy, d2 = res
                if d2 * self.zoom * self.zoom < ui.px(7) ** 2:
                    return ("edge", self.sel, k, qx, qy)
        ix, iy = self.to_img(sx, sy)
        for i in order:
            s2 = self.shapes[i]
            if s2["closed"] and len(s2["points"]) >= 3 and geo.point_in_poly(ix, iy, geo.outline(s2, 6.0)):
                return ("body", i)
        return None

    def _edge_hit(self, s, ix, iy):
        """lato della forma (fra il punto k e il k+1) piu' vicino: per le forme morbide si misura sulla curva."""
        pts = s["points"]
        n = len(pts)
        m = n if (s["closed"] and n >= 3) else n - 1
        best = None
        if s["smooth"] and n >= 3:
            for k in range(m):
                sub = geo.catmull([pts[(k - 1) % n], pts[k], pts[(k + 1) % n], pts[(k + 2) % n]], False, 3.0)
                # 'catmull' su 4 punti aperti: il tratto centrale e' fra il punto 1 e il 2
                seg = [q for q in sub]
                L = len(seg)
                a0, a1 = L // 3, 2 * L // 3 + 1
                part = seg[a0:a1] if L > 6 else seg
                for u in range(len(part) - 1):
                    qx, qy, _t, d = geo.seg_closest(ix, iy, part[u][0], part[u][1], part[u + 1][0], part[u + 1][1])
                    if best is None or d < best[3]:
                        best = (k, qx, qy, d)
            return best
        for k in range(m):
            a, b = pts[k], pts[(k + 1) % n]
            qx, qy, _t, d = geo.seg_closest(ix, iy, a[0], a[1], b[0], b[1])
            if best is None or d < best[3]:
                best = (k, qx, qy, d)
        return best

    def _set_hover(self, h):
        if h != self.hover:
            self.hover = h
            self.render_overlay()

    # ================================================================== mouse
    def on_motion(self, e):
        self.mouse = (e.x, e.y)
        if not self.img:
            return
        if self.tool == "edit":
            h = self.hit(e.x, e.y)
            self._set_hover(h)
            cur = "crosshair"
            if h and h[0] == "pt":
                cur = "hand2"
            elif h and h[0] == "body":
                cur = "fleur"
            if self.space:
                cur = "fleur"
            self.cv.configure(cursor=cur)
        elif self.tool == "draw":
            self.render_overlay()
        self.update_coords()

    def on_left(self, e):
        self.cv.focus_set()
        if not self.img:
            return
        if self.space:
            self.on_pan_start(e)
            return
        ix, iy = self.to_img(e.x, e.y)
        if self.tool == "trace":
            self.trace_at(ix, iy)
            return
        if self.tool == "draw":
            self.draw_click(e, ix, iy)
            return
        h = self.hit(e.x, e.y)
        shift = bool(e.state & 0x0001)
        if h and h[0] == "pt":
            _, i, j = h
            if i != self.sel:
                self.select_shape(i)
            if shift:
                self.sel_pts ^= {j}
            elif j not in self.sel_pts:
                self.sel_pts = {j}
            pts = self.shapes[i]["points"]
            self.drag = {"kind": "pts", "start": (ix, iy), "orig": {k: (pts[k][0], pts[k][1]) for k in self.sel_pts},
                         "anchor": j, "moved": False}
            self.refresh_side()
            self.render_overlay()
        elif h and h[0] == "edge":
            _, i, k, qx, qy = h
            self.snapshot()
            s = self.shapes[i]
            s["points"].insert(k + 1, [round(qx, 1), round(qy, 1)])
            self.sel_pts = {k + 1}
            self.drag = {"kind": "pts", "start": (qx, qy), "orig": {k + 1: [qx, qy]}, "anchor": k + 1, "moved": True}
            self.refresh_side()
            self.render_overlay()
        elif h and h[0] == "body":
            i = h[1]
            if i != self.sel:
                self.select_shape(i)
            self.drag = {"kind": "shape", "start": (ix, iy), "orig": copy.deepcopy(self.shapes[i]["points"]), "moved": False}
        else:
            if not shift:
                self.sel_pts = set()
                self.refresh_points()
            self.drag = {"kind": "box", "a": (e.x, e.y), "b": (e.x, e.y)}
            self.render_overlay()

    def on_double(self, e):
        if self.tool == "draw" and self.drawing:
            self.finish_draw()
            return
        if self.tool == "edit":
            h = self.hit(e.x, e.y)
            if h and h[0] == "pt" and h[1] == self.sel:
                self.sel_pts = {h[2]}
                self.drag = None
                self.toggle_corner()

    def toggle_corner(self):
        s = self.cur()
        if not s or not self.sel_pts:
            return
        self.snapshot()
        on = not all(geo.is_corner(s["points"][j]) for j in self.sel_pts if j < len(s["points"]))
        for j in self.sel_pts:
            if j < len(s["points"]):
                p = s["points"][j]
                del p[2:]
                if on:
                    p.append(1)
        if on and not s["smooth"]:
            self.toast.show("Punto spigolo: conta quando la forma ha i bordi morbidi (M)", ms=2600)
        self.refresh_points()
        self.render_overlay()

    def draw_click(self, e, ix, iy):
        s = self.cur()
        if self.drawing and s and len(s["points"]) >= 3:
            fx, fy = self.to_scr(*s["points"][0])
            if (fx - e.x) ** 2 + (fy - e.y) ** 2 < ui.px(10) ** 2:
                s["closed"] = True
                self.finish_draw()
                return
        self.snapshot()
        if not self.drawing:
            s = shape_new(self._free_name())
            if self.shapes and self.cur():
                s["tag"] = self.cur()["tag"]
            self.shapes.append(s)
            self.sel = len(self.shapes) - 1
            self.drawing = True
        s = self.cur()
        ref = s["points"][-1] if s["points"] else None
        ix, iy, _ = self.snap_edge(ix, iy, e.state)
        ix, iy = self._ortho(ix, iy, ref, e.state)
        s["points"].append([round(ix, 1), round(iy, 1)])
        j = len(s["points"]) - 1
        self.sel_pts = {j}
        self.drag = {"kind": "pts", "start": (ix, iy), "orig": {j: [ix, iy]}, "anchor": j, "moved": True}
        self.refresh_side()
        self.render_overlay()

    def finish_draw(self):
        if not self.drawing:
            return
        self.drawing = False
        s = self.cur()
        if s and len(s["points"]) < 2:
            del self.shapes[self.sel]
            self.sel = len(self.shapes) - 1
            self.toast.show("Forma troppo corta: tolta", "warn")
        elif s and len(s["points"]) == 2:
            s["closed"] = False
        self.sel_pts = set()
        self.set_tool("edit")
        self.refresh_side()
        self.render_overlay()

    def escape(self):
        if self.help_on:
            self.toggle_help()
            return
        if self.drawing:
            self.finish_draw()
            return
        if self.sel_pts:
            self.sel_pts = set()
            self.refresh_points()
            self.render_overlay()

    def on_pan_start(self, e):
        self.drag = {"kind": "pan", "a": (e.x, e.y), "o": (self.ox, self.oy)}
        self.cv.configure(cursor="fleur")

    def on_right(self, e):
        if not self.img:
            return
        if self.tool == "draw" and self.drawing:
            self.delete_points()
            return
        h = self.hit(e.x, e.y)
        if h and h[0] == "pt":
            _, i, j = h
            self.snapshot()
            s = self.shapes[i]
            if i == self.sel and j in self.sel_pts and len(self.sel_pts) > 1:
                s["points"] = [p for k, p in enumerate(s["points"]) if k not in self.sel_pts]
            else:
                del s["points"][j]
            self.sel = i
            self.sel_pts = set()
            self.hover = None
            self.refresh_side()
            self.render_overlay()
            self.drag = None
        else:
            self.on_pan_start(e)

    def on_drag(self, e):
        self.mouse = (e.x, e.y)
        d = self.drag
        if not d:
            return
        if d["kind"] == "pan":
            self.ox = d["o"][0] - (e.x - d["a"][0]) / self.zoom
            self.oy = d["o"][1] - (e.y - d["a"][1]) / self.zoom
            self.render()
        elif d["kind"] == "pts":
            s = self.cur()
            if not s:
                return
            if not d["moved"]:
                self.snapshot()
                d["moved"] = True
            ix, iy = self.to_img(e.x, e.y)
            a = d["anchor"]
            pts = s["points"]
            if len(d["orig"]) == 1:
                ref = pts[a - 1] if a > 0 else (pts[a + 1] if a + 1 < len(pts) else None)
                tx, ty, _ = self.snap_edge(ix, iy, e.state)
                tx, ty = self._ortho(tx, ty, ref, e.state)
                pts[a][0], pts[a][1] = round(tx, 1), round(ty, 1)
            else:
                ax0, ay0 = d["orig"][a]
                tx, ty, _ = self.snap_edge(ax0 + ix - d["start"][0], ay0 + iy - d["start"][1], e.state)
                dx, dy = tx - ax0, ty - ay0
                for k, (x0, y0) in d["orig"].items():
                    if k < len(pts):
                        pts[k][0], pts[k][1] = round(x0 + dx, 1), round(y0 + dy, 1)
            self.render_overlay(loupe=(ix, iy))
            self.refresh_points()
        elif d["kind"] == "shape":
            s = self.cur()
            ix, iy = self.to_img(e.x, e.y)
            dx, dy = ix - d["start"][0], iy - d["start"][1]
            if not d["moved"]:
                if abs(dx) * self.zoom < 3 and abs(dy) * self.zoom < 3:
                    return
                self.snapshot()
                d["moved"] = True
            s["points"] = [[round(p[0] + dx, 1), round(p[1] + dy, 1)] + p[2:] for p in d["orig"]]
            self.render_overlay()
        elif d["kind"] == "box":
            d["b"] = (e.x, e.y)
            self.render_overlay()
        self.update_coords()

    def on_release(self, e):
        d = self.drag
        self.drag = None
        if d and d["kind"] == "box":
            (ax, ay), (bx, by) = d["a"], d["b"]
            x0, x1 = sorted((ax, bx))
            y0, y1 = sorted((ay, by))
            if x1 - x0 > 3 and y1 - y0 > 3:
                # rettangolo: punti della forma scelta (o, se non ce n'e', della prima forma che ne ha dentro)
                order = ([self.sel] if self.sel >= 0 else []) + [i for i in range(len(self.shapes)) if i != self.sel]
                for i in order:
                    inside = {j for j, p in enumerate(self.shapes[i]["points"])
                              if x0 <= self.to_scr(*p)[0] <= x1 and y0 <= self.to_scr(*p)[1] <= y1}
                    if inside:
                        if i != self.sel:
                            self.sel = i
                            self.sel_pts = set()
                        self.sel_pts |= inside
                        break
                self.refresh_side()
        elif d and d["kind"] in ("pts", "shape"):
            self.refresh_side()
        if d and d["kind"] == "pan":
            self.cv.configure(cursor="fleur" if self.space else "crosshair")
        self.render_overlay()

    # ================================================================== contorno automatico
    def _outlines(self):
        if self._outl is None:
            try:
                self._outl = geo.alpha_outlines(self.img, eps=0.0, min_area=48)
            except Exception as ex:
                ui.info(self.root, "Contorno automatico", "Non riesco a calcolare il contorno.", str(ex))
                self._outl = []
        return self._outl

    def trace_at(self, ix, iy):
        loops = self._outlines()
        if not loops:
            self.toast.show("L'immagine non ha parti trasparenti: disegna il bordo con Disegna (P)", "warn", 3500)
            return
        hit = [lp for lp in loops if geo.point_in_poly(ix, iy, lp)]
        if not hit:
            # il piu' vicino al clic
            def dist(lp):
                return min((p[0] - ix) ** 2 + (p[1] - iy) ** 2 for p in lp[::4])
            lp = min(loops, key=dist)
        else:
            lp = min(hit, key=lambda q: abs(geo.poly_area(q)))
        pts = geo.simplify(lp, self.eps.get(), True)
        self.snapshot()
        s = shape_new(self._free_name("contorno"))
        s["points"] = [[round(p[0], 1), round(p[1], 1)] for p in pts]
        self.shapes.append(s)
        self.sel = len(self.shapes) - 1
        self.sel_pts = set()
        self.set_tool("edit")
        self.refresh_side()
        self.render_overlay()
        self.toast.show("Contorno creato con %d punti. Spostali, o cambia la precisione e premi 'Meno punti'." % len(pts), "ok", 3600)

    # ================================================================== disegno
    def render(self):
        self.render_image()
        self.render_overlay()

    def render_image(self):
        c = self.cv
        cw, ch = c.winfo_width(), c.winfo_height()
        c.delete("img")
        if not self.img:
            c.create_text(cw / 2, ch / 2 - ui.px(12), text="Apri un'immagine per cominciare", fill=ui.FG2, font=ui.F["sec"], tags="img")
            c.create_text(cw / 2, ch / 2 + ui.px(12), text="pulsante \"Apri immagine\" in alto a destra",
                          fill=ui.MUTED, font=ui.F["small"], tags="img")
            self.zoom_lbl.configure(text="")
            return
        w, h = self.img.size
        x0, y0 = max(0, int(math.floor(self.ox))), max(0, int(math.floor(self.oy)))
        x1 = min(w, int(math.ceil(self.ox + cw / self.zoom)) + 1)
        y1 = min(h, int(math.ceil(self.oy + ch / self.zoom)) + 1)
        if x1 > x0 and y1 > y0:
            lvl = 0
            while lvl + 1 < len(self._pyr) and self.zoom * (2 ** (lvl + 1)) <= 1.0:
                lvl += 1
            k = 2 ** lvl
            src = self._pyr[lvl]
            if self.fade.get():
                if self._fpyr[lvl] is None:
                    self._fpyr[lvl] = ImageEnhance.Brightness(ImageEnhance.Color(src).enhance(0.35)).enhance(0.5)
                src = self._fpyr[lvl]
            box = (x0 // k, y0 // k, min(src.size[0], -(-x1 // k)), min(src.size[1], -(-y1 // k)))
            crop = src.crop(box)
            tw = max(1, int(round((box[2] - box[0]) * k * self.zoom)))
            th = max(1, int(round((box[3] - box[1]) * k * self.zoom)))
            crop = crop.resize((tw, th), Image.NEAREST if self.zoom >= 2 else Image.BILINEAR)
            bg = ui.checker(tw, th, cell=ui.px(8)).convert("RGBA") if tw * th < 9e6 else Image.new("RGBA", (tw, th), (20, 32, 27, 255))
            bg.alpha_composite(crop)
            self._tkimg = ImageTk.PhotoImage(bg)
            sx, sy = self.to_scr(box[0] * k, box[1] * k)
            c.create_image(sx, sy, image=self._tkimg, anchor="nw", tags="img")
        bx0, by0 = self.to_scr(0, 0)
        bx1, by1 = self.to_scr(w, h)
        c.create_rectangle(bx0 - 1, by0 - 1, bx1 + 1, by1 + 1, outline=ui.G600, tags="img")
        c.tag_lower("img")
        self.zoom_lbl.configure(text="%d%%" % round(self.zoom * 100))

    def render_overlay(self, loupe=None):
        c = self.cv
        c.delete("ov")
        if not self.img:
            return
        px = ui.px
        for i, s in enumerate(self.shapes):
            if i != self.sel:
                self._draw_shape(i, s, False)
        if 0 <= self.sel < len(self.shapes):
            self._draw_shape(self.sel, self.shapes[self.sel], True)
        h = self.hover
        if self.tool == "edit" and h and h[0] == "edge" and not self.drag:
            x, y = self.to_scr(h[3], h[4])
            c.create_oval(x - px(6), y - px(6), x + px(6), y + px(6), fill=ui.CANVAS_BG, outline=ui.SELECT, width=2, tags="ov")
            c.create_line(x - px(3), y, x + px(4), y, fill=ui.SELECT, width=2, tags="ov")
            c.create_line(x, y - px(3), x, y + px(4), fill=ui.SELECT, width=2, tags="ov")
        if self.tool == "draw":
            s = self.cur()
            mx, my = self.mouse
            if self.drawing and s and s["points"] and not self.drag:
                lx, ly = self.to_scr(*s["points"][-1])
                ix, iy = self.to_img(mx, my)
                ix, iy, snapped = self.snap_edge(ix, iy)
                ix, iy = self._ortho(ix, iy, s["points"][-1], 0)
                tx, ty = self.to_scr(ix, iy)
                c.create_line(lx, ly, tx, ty, fill=ui.SELECT, dash=(4, 4), width=2, tags="ov")
                if len(s["points"]) >= 3:
                    fx, fy = self.to_scr(*s["points"][0])
                    near = (fx - mx) ** 2 + (fy - my) ** 2 < px(10) ** 2
                    r = px(9) if near else px(7)
                    c.create_oval(fx - r, fy - r, fx + r, fy + r, outline=ui.ACCENT, width=2, tags="ov")
            else:
                ix, iy = self.to_img(mx, my)
                ix, iy, snapped = self.snap_edge(ix, iy)
                tx, ty = self.to_scr(ix, iy)
            if snapped:
                c.create_rectangle(tx - px(5), ty - px(5), tx + px(5), ty + px(5), outline=ui.ACCENT, width=2, tags="ov")
        d = self.drag
        if d and d["kind"] == "box":
            (ax, ay), (bx, by) = d["a"], d["b"]
            c.create_rectangle(ax, ay, bx, by, outline=ui.SELECT, dash=(4, 3), tags="ov")
        if loupe is not None:
            self._draw_loupe(*loupe)
        if self.help_on:
            self._draw_help()
        self.update_status()

    def _draw_shape(self, i, s, selected):
        c = self.cv
        px = ui.px
        col = ui.TAG_COL.get(s["tag"], "#ffffff")
        pts_img = geo.outline(s, max(1.5, 3.0 / max(self.zoom, 0.05)))
        pts = [self.to_scr(*p) for p in pts_img]
        flat = [v for p in pts for v in p]
        w = 3 if selected else 2
        if s["closed"] and len(pts) >= 3:
            if self.fill.get():
                c.create_polygon(*flat, fill=col, stipple="gray25" if selected else "gray12", outline="", tags="ov")
            c.create_polygon(*flat, fill="", outline=col, width=w, joinstyle="round", tags="ov")
        elif len(pts) >= 2:
            c.create_line(*flat, fill=col, width=w + 1, capstyle="round", joinstyle="round", tags="ov")
        ctrl = [self.to_scr(*p) for p in s["points"]]
        if s["smooth"] and selected and len(ctrl) >= 2:
            cf = [v for p in ctrl for v in p]
            if s["closed"] and len(ctrl) >= 3:
                cf += list(ctrl[0])
            c.create_line(*cf, fill=ui.G300, dash=(2, 4), tags="ov")
        hov = self.hover
        for j, (x, y) in enumerate(ctrl):
            if selected:
                on = j in self.sel_pts
                hv = hov is not None and hov[0] == "pt" and hov[1] == i and hov[2] == j
                r = px(6) if (on or hv) else px(4.5)
                shape_fn = c.create_rectangle if geo.is_corner(s["points"][j]) else c.create_oval
                if on:
                    shape_fn(x - r, y - r, x + r, y + r, fill=ui.SELECT, outline="#000000", tags="ov")
                else:
                    shape_fn(x - r, y - r, x + r, y + r, fill=ui.CANVAS_BG, outline=ui.SELECT if hv else col,
                             width=2, tags="ov")
                if j == 0 and len(ctrl) > 1:
                    c.create_text(x + px(10), y - px(10), text="1", fill=ui.FG, font=ui.F["cap"], tags="ov")
            else:
                c.create_oval(x - px(2.5), y - px(2.5), x + px(2.5), y + px(2.5), fill=col, outline="", tags="ov")
        if pts:
            bx = sum(p[0] for p in pts) / len(pts)
            by = min(p[1] for p in pts) - px(14)
            t = c.create_text(bx, by, text=s["name"], fill=ui.FG if selected else ui.FG2,
                              font=ui.F["smallb"] if selected else ui.F["small"], tags="ov")
            bb = c.bbox(t)
            if bb:
                r = c.create_rectangle(bb[0] - px(6), bb[1] - px(2), bb[2] + px(6), bb[3] + px(2),
                                       fill=ui.G800 if not selected else ui.G700, outline=col if selected else "",
                                       tags="ov")
                c.tag_lower(r, t)

    def _draw_loupe(self, ix, iy):
        r = 14
        x0, y0 = int(ix) - r, int(iy) - r
        crop = Image.new("RGBA", (2 * r + 1, 2 * r + 1), (20, 32, 27, 255))
        src = self.img.crop((x0, y0, x0 + 2 * r + 1, y0 + 2 * r + 1))
        crop.alpha_composite(src)
        S = ui.px(174)
        big = crop.resize((S, S), Image.NEAREST)
        d = ImageDraw.Draw(big)
        k = S / (2 * r + 1)
        s = self.cur()
        if s:
            pts = [((p[0] - x0) * k, (p[1] - y0) * k) for p in geo.outline(s, 1.0)]
            if len(pts) >= 2:
                if s["closed"] and len(pts) >= 3:
                    pts = pts + [pts[0]]
                d.line(pts, fill=ui.TAG_COL.get(s["tag"], "#fff"), width=2)
        cx = (ix - x0) * k
        cy = (iy - y0) * k
        d.line((cx - 10, cy, cx + 10, cy), fill=ui.SELECT, width=1)
        d.line((cx, cy - 10, cx, cy + 10), fill=ui.SELECT, width=1)
        mask = Image.new("L", (S, S), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, S - 1, S - 1), fill=255)
        out = Image.new("RGBA", (S + 6, S + 6), (0, 0, 0, 0))
        ImageDraw.Draw(out).ellipse((0, 0, S + 5, S + 5), fill=ui.G600)
        out.paste(big, (3, 3), mask)
        self._loupe = ImageTk.PhotoImage(out)
        cw = self.cv.winfo_width()
        self.cv.create_image(cw - ui.px(16), ui.px(16), image=self._loupe, anchor="ne", tags="ov")

    def _draw_help(self):
        c = self.cv
        px = ui.px
        lines = HELP.split("\n")
        w, h = px(860), px(22) + len(lines) * px(17) + px(20)
        if self._help_img is None or self._help_img.width() != w:
            self._help_img = ImageTk.PhotoImage(ui.rr_image(w, h, px(12), ui.G850, outline=ui.G600))
        x, y = px(16), px(16)
        c.create_image(x, y, image=self._help_img, anchor="nw", tags="ov")
        c.create_text(x + px(18), y + px(14), text="COMANDI  ·  H per chiudere", anchor="nw", fill=ui.ACCENT,
                      font=ui.F["cap"], tags="ov")
        c.create_text(x + px(18), y + px(34), text="\n".join(l.rstrip() for l in lines), anchor="nw", fill=ui.FG2,
                      font=ui.F["mono"], tags="ov")

    def toggle_help(self):
        self.help_on = not self.help_on
        self.render_overlay()

    def update_status(self):
        txt = TOOL_HINT.get(self.tool, "")
        if self.img is None:
            txt = "Apri un'immagine: il file delle collisioni si salva accanto, con lo stesso nome"
        self.status.configure(text=txt)

    def update_coords(self):
        if not self.img:
            self.coords.configure(text="")
            return
        ix, iy = self.to_img(*self.mouse)
        self.coords.configure(text="x %7.1f   y %7.1f" % (ix, iy))


def main():
    ui.enable_dpi_awareness()
    root = tk.Tk()
    ui.init(root)
    args = list(sys.argv[1:])
    img = args[0] if args else None
    js = args[1] if len(args) > 1 else None
    if img and img.lower().endswith(".json"):
        js, img = img, None
        try:
            d = json.load(open(js, encoding="utf-8"))
            img = os.path.join(os.path.dirname(js), d.get("image", ""))
        except Exception:
            img = None
    Editor(root, img, js)
    root.mainloop()


if __name__ == "__main__":
    main()
