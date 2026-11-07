# -*- coding: utf-8 -*-
"""
EDITOR DELLE COLLISIONI - Space Exploration (KAIMAN)

Disegni a mano i contorni delle collisioni sopra un'immagine qualsiasi e li salvi in un file JSON
(<nome immagine>.collisioni.json, accanto all'immagine) che Claude legge e trasforma nelle collisioni del gioco.

Avvio:   python editor_collisioni.py [immagine] [file.collisioni.json]
         (oppure doppio clic su "Editor collisioni.bat"; senza argomenti chiede l'immagine)
Serve:   Python 3 con Pillow  ->  pip install pillow

COMANDI

  clic sinistro sul vuoto ....... aggiunge un punto alla forma selezionata (in fondo)
  MAIUSC + clic ................. inserisce il punto nel lato piu' vicino della forma selezionata
  trascina un punto ............. lo sposta (seleziona anche la sua forma)
  CTRL tenuto premuto ........... punto in orizzontale o in verticale rispetto al precedente
  clic destro su un punto ....... lo cancella
  rotellina ..................... zoom sul cursore    |  trascina col tasto centrale o col destro sul vuoto: sposta la vista
  N nuova forma   C chiusa/aperta   TAB forma successiva   CANC punto selezionato   0 adatta alla finestra
  CTRL+Z annulla  CTRL+Y ripeti     CTRL+S salva          F riempimento   G sbiadisci immagine   H aiuto
"""
import sys, os, json, copy, math, time

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, simpledialog
except ImportError:
    print("Manca tkinter: reinstalla Python da python.org (con l'opzione tcl/tk).")
    sys.exit(1)
try:
    from PIL import Image, ImageTk, ImageEnhance
except ImportError:
    try:
        r = tk.Tk(); r.withdraw()
        messagebox.showerror("Editor collisioni", "Manca Pillow.\nApri il prompt dei comandi e scrivi:\n\npip install pillow")
    except Exception:
        print("Manca Pillow: pip install pillow")
    sys.exit(1)

FORMAT = "kaiman-collisioni"
VERSION = 1
TAGS = ["solido", "pavimento", "piattaforma", "parete", "soffitto", "acqua", "pericolo", "zona", "altro"]
COLORS = ["#ff3b30", "#34c759", "#0a84ff", "#ff9f0a", "#bf5af2", "#64d2ff", "#ffd60a", "#ff375f", "#30d158", "#5e5ce6"]
HANDLE = 5          # raggio dei pallini dei punti (pixel dello schermo)
PICK = 9            # distanza per prendere un punto con il mouse
HELP = __doc__.split("COMANDI")[1].strip("\n").rstrip()


class Editor:
    def __init__(self, root, img_path=None, json_path=None):
        self.root = root
        self.img = None
        self.img_path = None
        self.json_path = None
        self.shapes = []
        self.sel = -1            # forma selezionata
        self.sel_pt = -1         # punto selezionato
        self.zoom = 1.0
        self.ox = 0.0            # pixel dell'immagine nell'angolo in alto a sinistra della vista
        self.oy = 0.0
        self.undo = []
        self.redo = []
        self.dirty = False
        self.drag = None         # ("pt", forma, punto) | ("pan", x, y, ox, oy)
        self.fill = True
        self.faded = False
        self.show_help = False
        self.mouse = (0, 0)
        self._tkimg = None
        self._render_job = None
        self._build_ui()
        if img_path:
            self.open_image(img_path, json_path)
        else:
            self.root.after(100, self.ask_image)

    # ------------------------------------------------------------------ interfaccia
    def _build_ui(self):
        r = self.root
        r.title("Editor collisioni - Space Exploration")
        r.geometry("1400x860")
        r.minsize(900, 560)
        r.protocol("WM_DELETE_WINDOW", self.on_close)
        st = ttk.Style()
        try:
            st.theme_use("clam")
        except Exception:
            pass
        main = ttk.Frame(r)
        main.pack(fill="both", expand=True)
        side = ttk.Frame(main, width=330, padding=8)
        side.pack(side="right", fill="y")
        side.pack_propagate(False)
        self.cv = tk.Canvas(main, bg="#20232a", highlightthickness=0, cursor="crosshair")
        self.cv.pack(side="left", fill="both", expand=True)

        ttk.Label(side, text="FILE", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        row = ttk.Frame(side); row.pack(fill="x", pady=(2, 8))
        ttk.Button(row, text="Apri immagine", command=self.ask_image).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="Apri JSON", command=self.ask_json).pack(side="left", expand=True, fill="x", padx=(4, 0))
        row = ttk.Frame(side); row.pack(fill="x", pady=(0, 10))
        ttk.Button(row, text="Salva (CTRL+S)", command=self.save).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="Salva come...", command=self.save_as).pack(side="left", expand=True, fill="x", padx=(4, 0))

        ttk.Label(side, text="FORME", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.lb = tk.Listbox(side, height=12, activestyle="none", exportselection=False, font=("Segoe UI", 10))
        self.lb.pack(fill="both", expand=True, pady=(2, 4))
        self.lb.bind("<<ListboxSelect>>", self.on_list)
        self.lb.bind("<Double-Button-1>", lambda e: self.rename())
        row = ttk.Frame(side); row.pack(fill="x")
        ttk.Button(row, text="Nuova (N)", command=self.new_shape).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="Rinomina", command=self.rename).pack(side="left", expand=True, fill="x", padx=(4, 0))
        row = ttk.Frame(side); row.pack(fill="x", pady=(4, 0))
        ttk.Button(row, text="Duplica", command=self.duplicate).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="Elimina forma", command=self.delete_shape).pack(side="left", expand=True, fill="x", padx=(4, 0))
        row = ttk.Frame(side); row.pack(fill="x", pady=(4, 10))
        ttk.Button(row, text="Su", command=lambda: self.move_shape(-1)).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="Giu'", command=lambda: self.move_shape(1)).pack(side="left", expand=True, fill="x", padx=(4, 0))

        ttk.Label(side, text="FORMA SELEZIONATA", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.closed_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(side, text="Chiusa (poligono)  -  tasto C", variable=self.closed_var,
                        command=self.on_closed).pack(anchor="w", pady=(2, 2))
        row = ttk.Frame(side); row.pack(fill="x", pady=(2, 2))
        ttk.Label(row, text="Tipo:").pack(side="left")
        self.tag_var = tk.StringVar(value=TAGS[0])
        self.tag_cb = ttk.Combobox(row, textvariable=self.tag_var, values=TAGS, width=16)
        self.tag_cb.pack(side="left", padx=(6, 0), fill="x", expand=True)
        self.tag_cb.bind("<<ComboboxSelected>>", self.on_tag)
        self.tag_cb.bind("<Return>", self.on_tag)
        self.tag_cb.bind("<FocusOut>", self.on_tag)
        ttk.Label(side, text="Nota per Claude (facoltativa):").pack(anchor="w", pady=(6, 0))
        self.note = tk.Text(side, height=3, wrap="word", font=("Segoe UI", 9))
        self.note.pack(fill="x", pady=(2, 10))
        self.note.bind("<KeyRelease>", self.on_note)

        ttk.Label(side, text="VISTA", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        row = ttk.Frame(side); row.pack(fill="x", pady=(2, 2))
        ttk.Button(row, text="Adatta (0)", command=self.fit).pack(side="left", expand=True, fill="x")
        ttk.Button(row, text="1:1", command=lambda: self.set_zoom(1.0)).pack(side="left", expand=True, fill="x", padx=(4, 0))
        ttk.Button(row, text="Aiuto (H)", command=self.toggle_help).pack(side="left", expand=True, fill="x", padx=(4, 0))
        self.fill_var = tk.BooleanVar(value=True)
        self.fade_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(side, text="Riempimento delle forme (F)", variable=self.fill_var,
                        command=lambda: self._set_flag("fill", self.fill_var.get())).pack(anchor="w")
        ttk.Checkbutton(side, text="Sbiadisci l'immagine (G)", variable=self.fade_var,
                        command=lambda: self._set_flag("faded", self.fade_var.get())).pack(anchor="w")

        self.status = ttk.Label(r, text="", anchor="w", padding=(8, 3))
        self.status.pack(side="bottom", fill="x")

        c = self.cv
        c.bind("<Configure>", lambda e: self.render())
        c.bind("<Motion>", self.on_motion)
        c.bind("<ButtonPress-1>", self.on_left)
        c.bind("<B1-Motion>", self.on_drag)
        c.bind("<ButtonRelease-1>", self.on_release)
        c.bind("<ButtonPress-2>", self.on_pan_start)
        c.bind("<B2-Motion>", self.on_drag)
        c.bind("<ButtonRelease-2>", self.on_release)
        c.bind("<ButtonPress-3>", self.on_right)
        c.bind("<B3-Motion>", self.on_drag)
        c.bind("<ButtonRelease-3>", self.on_release)
        c.bind("<MouseWheel>", self.on_wheel)                       # Windows / Mac
        c.bind("<Button-4>", lambda e: self.zoom_at(e.x, e.y, 1.2))  # Linux
        c.bind("<Button-5>", lambda e: self.zoom_at(e.x, e.y, 1 / 1.2))
        for k, f in (("n", self.new_shape), ("c", self.toggle_closed), ("h", self.toggle_help), ("0", self.fit),
                     ("f", lambda: self._toggle("fill")), ("g", lambda: self._toggle("faded")),
                     ("plus", lambda: self.zoom_at(None, None, 1.25)), ("minus", lambda: self.zoom_at(None, None, 0.8))):
            r.bind("<KeyPress-%s>" % k, lambda e, f=f: None if self._typing(e) else f())
            if len(k) == 1:
                r.bind("<KeyPress-%s>" % k.upper(), lambda e, f=f: None if self._typing(e) else f())
        r.bind("<Tab>", lambda e: None if self._typing(e) else (self.next_shape(), "break")[1])
        r.bind("<Delete>", lambda e: None if self._typing(e) else self.delete_point())
        r.bind("<BackSpace>", lambda e: None if self._typing(e) else self.delete_point())
        r.bind("<Control-z>", lambda e: self.do_undo())
        r.bind("<Control-Z>", lambda e: self.do_undo())
        r.bind("<Control-y>", lambda e: self.do_redo())
        r.bind("<Control-Y>", lambda e: self.do_redo())
        r.bind("<Control-s>", lambda e: self.save())
        r.bind("<Control-S>", lambda e: self.save())
        r.bind("<Escape>", lambda e: self._deselect_point())

    def _typing(self, e):
        return isinstance(e.widget, (tk.Text, tk.Entry, ttk.Entry, ttk.Combobox))

    # ------------------------------------------------------------------ file
    def ask_image(self):
        if not self.confirm_discard():
            return
        p = filedialog.askopenfilename(title="Scegli l'immagine",
                                       filetypes=[("Immagini", "*.png *.jpg *.jpeg *.webp *.bmp"), ("Tutti i file", "*.*")])
        if p:
            self.open_image(p)

    def ask_json(self):
        if not self.confirm_discard():
            return
        p = filedialog.askopenfilename(title="Scegli il file delle collisioni",
                                       filetypes=[("Collisioni", "*.json"), ("Tutti i file", "*.*")])
        if not p:
            return
        try:
            d = json.load(open(p, encoding="utf-8"))
        except Exception as ex:
            messagebox.showerror("Editor collisioni", "Non riesco a leggere il file:\n%s" % ex)
            return
        img = d.get("image", "")
        cand = os.path.join(os.path.dirname(p), img) if img else ""
        if not cand or not os.path.exists(cand):
            messagebox.showinfo("Editor collisioni", "Scegli l'immagine di questo file (%s)" % (img or "?"))
            cand = filedialog.askopenfilename(title="Immagine di %s" % os.path.basename(p))
            if not cand:
                return
        self.open_image(cand, p)

    def open_image(self, path, json_path=None):
        try:
            im = Image.open(path)
            im.load()
        except Exception as ex:
            messagebox.showerror("Editor collisioni", "Non riesco ad aprire l'immagine:\n%s" % ex)
            return
        self.img = im.convert("RGBA")
        self.img_path = os.path.abspath(path)
        self._faded_img = None
        self.shapes = []
        self.undo = []; self.redo = []
        self.sel = -1; self.sel_pt = -1
        jp = json_path or self.default_json()
        self.json_path = jp
        if os.path.exists(jp):
            try:
                d = json.load(open(jp, encoding="utf-8"))
                for s in d.get("shapes", []):
                    self.shapes.append({"name": str(s.get("name", "forma")),
                                        "closed": bool(s.get("closed", s.get("type") == "poligono")),
                                        "tag": str(s.get("tag", "solido")), "note": str(s.get("note", "")),
                                        "points": [[float(p[0]), float(p[1])] for p in s.get("points", [])]})
            except Exception as ex:
                messagebox.showwarning("Editor collisioni", "File delle collisioni illeggibile, parto da zero:\n%s" % ex)
        self.sel = 0 if self.shapes else -1
        self.dirty = False
        self.root.after(50, self.fit)
        self.refresh_list()
        self.update_title()

    def default_json(self):
        base, _ = os.path.splitext(self.img_path)
        return base + ".collisioni.json"

    def data(self):
        w, h = self.img.size
        shapes = []
        for s in self.shapes:
            pts = [[round(p[0], 1), round(p[1], 1)] for p in s["points"]]
            shapes.append({"name": s["name"], "type": "poligono" if s["closed"] else "linea", "closed": s["closed"],
                           "tag": s["tag"], "note": s["note"], "points": pts})
        return {"format": FORMAT, "version": VERSION, "image": os.path.basename(self.img_path),
                "image_size": [w, h],
                "units": "pixel dell'immagine originale, origine in alto a sinistra, x verso destra, y verso il basso",
                "saved": time.strftime("%Y-%m-%d %H:%M"), "shapes": shapes}

    def save(self):
        if not self.img:
            return
        if not self.json_path:
            self.json_path = self.default_json()
        try:
            with open(self.json_path, "w", encoding="utf-8") as f:
                json.dump(self.data(), f, ensure_ascii=False, indent=1)
        except Exception as ex:
            messagebox.showerror("Editor collisioni", "Salvataggio non riuscito:\n%s" % ex)
            return
        self.dirty = False
        self.update_title()
        self.flash("Salvato: %s" % self.json_path)

    def save_as(self):
        if not self.img:
            return
        p = filedialog.asksaveasfilename(title="Salva le collisioni", defaultextension=".json",
                                         initialfile=os.path.basename(self.default_json()),
                                         initialdir=os.path.dirname(self.img_path),
                                         filetypes=[("Collisioni", "*.json")])
        if p:
            self.json_path = p
            self.save()

    def confirm_discard(self):
        if not self.dirty:
            return True
        a = messagebox.askyesnocancel("Editor collisioni", "Ci sono modifiche non salvate. Salvo prima?")
        if a is None:
            return False
        if a:
            self.save()
        return True

    def on_close(self):
        if self.confirm_discard():
            self.root.destroy()

    def update_title(self):
        n = os.path.basename(self.img_path) if self.img_path else "nessuna immagine"
        self.root.title("%s%s - Editor collisioni" % ("* " if self.dirty else "", n))

    def flash(self, msg):
        self._flash = (msg, time.time() + 3)
        self.update_status()

    # ------------------------------------------------------------------ forme
    def snapshot(self):
        self.undo.append((copy.deepcopy(self.shapes), self.sel))
        if len(self.undo) > 200:
            self.undo.pop(0)
        self.redo = []
        self.dirty = True
        self.update_title()

    def do_undo(self):
        if self.undo:
            self.redo.append((copy.deepcopy(self.shapes), self.sel))
            self.shapes, self.sel = self.undo.pop()
            self.sel_pt = -1
            self.dirty = True
            self.refresh_list(); self.render()

    def do_redo(self):
        if self.redo:
            self.undo.append((copy.deepcopy(self.shapes), self.sel))
            self.shapes, self.sel = self.redo.pop()
            self.sel_pt = -1
            self.dirty = True
            self.refresh_list(); self.render()

    def new_shape(self, name=None):
        if not self.img:
            return
        self.snapshot()
        n = 1
        names = {s["name"] for s in self.shapes}
        while "forma %d" % n in names:
            n += 1
        tag = "solido"
        self.shapes.append({"name": name or "forma %d" % n, "closed": True, "tag": tag, "note": "", "points": []})
        self.sel = len(self.shapes) - 1
        self.sel_pt = -1
        self.refresh_list(); self.render()
        self.flash("Nuova forma: clicca sull'immagine per mettere i punti")

    def rename(self):
        if self.sel < 0:
            return
        s = self.shapes[self.sel]
        v = simpledialog.askstring("Rinomina", "Nome della forma (es. pavimento, roccia grande, scalino):",
                                   initialvalue=s["name"], parent=self.root)
        if v and v.strip():
            self.snapshot()
            s["name"] = v.strip()
            self.refresh_list(); self.render()

    def duplicate(self):
        if self.sel < 0:
            return
        self.snapshot()
        s = copy.deepcopy(self.shapes[self.sel])
        s["name"] += " (copia)"
        s["points"] = [[p[0] + 10, p[1] + 10] for p in s["points"]]
        self.shapes.insert(self.sel + 1, s)
        self.sel += 1
        self.refresh_list(); self.render()

    def delete_shape(self):
        if self.sel < 0:
            return
        if self.shapes[self.sel]["points"] and not messagebox.askyesno(
                "Elimina", "Elimino la forma \"%s\"?" % self.shapes[self.sel]["name"]):
            return
        self.snapshot()
        del self.shapes[self.sel]
        self.sel = min(self.sel, len(self.shapes) - 1)
        self.sel_pt = -1
        self.refresh_list(); self.render()

    def move_shape(self, d):
        i = self.sel
        j = i + d
        if i < 0 or j < 0 or j >= len(self.shapes):
            return
        self.snapshot()
        self.shapes[i], self.shapes[j] = self.shapes[j], self.shapes[i]
        self.sel = j
        self.refresh_list(); self.render()

    def next_shape(self):
        if self.shapes:
            self.sel = (self.sel + 1) % len(self.shapes)
            self.sel_pt = -1
            self.refresh_list(); self.render()

    def toggle_closed(self):
        if self.sel >= 0:
            self.snapshot()
            self.shapes[self.sel]["closed"] = not self.shapes[self.sel]["closed"]
            self.refresh_list(); self.render()

    def on_closed(self):
        if self.sel >= 0:
            self.snapshot()
            self.shapes[self.sel]["closed"] = self.closed_var.get()
            self.refresh_list(); self.render()

    def on_tag(self, e=None):
        if self.sel >= 0:
            t = self.tag_var.get().strip() or "solido"
            if t != self.shapes[self.sel]["tag"]:
                self.snapshot()
                self.shapes[self.sel]["tag"] = t
                self.refresh_list(); self.render()

    def on_note(self, e=None):
        if self.sel >= 0:
            t = self.note.get("1.0", "end").strip()
            if t != self.shapes[self.sel]["note"]:
                self.shapes[self.sel]["note"] = t
                self.dirty = True
                self.update_title()

    def on_list(self, e=None):
        cur = self.lb.curselection()
        if cur:
            self.sel = cur[0]
            self.sel_pt = -1
            self.refresh_side(); self.render()

    def refresh_list(self):
        self.lb.delete(0, "end")
        for i, s in enumerate(self.shapes):
            self.lb.insert("end", "  %s   [%s, %s, %d punti]" % (s["name"], s["tag"], "chiusa" if s["closed"] else "aperta",
                                                                 len(s["points"])))
            self.lb.itemconfig(i, foreground=COLORS[i % len(COLORS)])
        if 0 <= self.sel < len(self.shapes):
            self.lb.selection_clear(0, "end")
            self.lb.selection_set(self.sel)
            self.lb.see(self.sel)
        self.refresh_side()
        self.update_title()

    def refresh_side(self):
        if 0 <= self.sel < len(self.shapes):
            s = self.shapes[self.sel]
            self.closed_var.set(s["closed"])
            self.tag_var.set(s["tag"])
            self.note.delete("1.0", "end")
            self.note.insert("1.0", s["note"])

    # ------------------------------------------------------------------ coordinate
    def to_img(self, sx, sy):
        return self.ox + sx / self.zoom, self.oy + sy / self.zoom

    def to_scr(self, ix, iy):
        return (ix - self.ox) * self.zoom, (iy - self.oy) * self.zoom

    def fit(self):
        if not self.img:
            return
        cw, ch = max(self.cv.winfo_width(), 50), max(self.cv.winfo_height(), 50)
        w, h = self.img.size
        self.zoom = min(cw / w, ch / h) * 0.96
        self.ox = (w - cw / self.zoom) / 2
        self.oy = (h - ch / self.zoom) / 2
        self.render()

    def set_zoom(self, z):
        cw, ch = self.cv.winfo_width(), self.cv.winfo_height()
        cx, cy = self.to_img(cw / 2, ch / 2)
        self.zoom = z
        self.ox = cx - cw / 2 / z
        self.oy = cy - ch / 2 / z
        self.render()

    def zoom_at(self, sx, sy, f):
        if not self.img:
            return
        if sx is None:
            sx, sy = self.cv.winfo_width() / 2, self.cv.winfo_height() / 2
        ix, iy = self.to_img(sx, sy)
        self.zoom = max(0.02, min(40.0, self.zoom * f))
        self.ox = ix - sx / self.zoom
        self.oy = iy - sy / self.zoom
        self.render()

    def on_wheel(self, e):
        self.zoom_at(e.x, e.y, 1.2 if e.delta > 0 else 1 / 1.2)

    # ------------------------------------------------------------------ mouse
    def find_point(self, sx, sy):
        best, bd = None, PICK
        order = ([self.sel] if self.sel >= 0 else []) + [i for i in range(len(self.shapes)) if i != self.sel]
        for i in order:
            for j, p in enumerate(self.shapes[i]["points"]):
                x, y = self.to_scr(*p)
                d = math.hypot(x - sx, y - sy)
                if d < bd:
                    best, bd = (i, j), d
        return best

    def snap(self, ix, iy, ref, state):
        if ref is not None and (state & 0x0004):          # CTRL: orizzontale o verticale
            if abs(ix - ref[0]) > abs(iy - ref[1]):
                iy = ref[1]
            else:
                ix = ref[0]
        return round(ix, 1), round(iy, 1)

    def on_left(self, e):
        self.cv.focus_set()
        if not self.img:
            return
        hit = self.find_point(e.x, e.y)
        if hit:
            i, j = hit
            self.snapshot()
            self.sel, self.sel_pt = i, j
            self.drag = ("pt", i, j)
            self.refresh_list(); self.render()
            return
        if self.sel < 0:
            self.new_shape()
        s = self.shapes[self.sel]
        ix, iy = self.to_img(e.x, e.y)
        self.snapshot()
        if (e.state & 0x0001) and len(s["points"]) >= 2:          # MAIUSC: inserisce nel lato piu' vicino
            k = self.nearest_edge(s, ix, iy)
            ref = s["points"][k]
            ix, iy = self.snap(ix, iy, ref, e.state)
            s["points"].insert(k + 1, [ix, iy])
            self.sel_pt = k + 1
        else:
            ref = s["points"][-1] if s["points"] else None
            ix, iy = self.snap(ix, iy, ref, e.state)
            s["points"].append([ix, iy])
            self.sel_pt = len(s["points"]) - 1
        self.drag = ("pt", self.sel, self.sel_pt)
        self.refresh_list(); self.render()

    def nearest_edge(self, s, ix, iy):
        pts = s["points"]
        n = len(pts)
        m = n if s["closed"] else n - 1
        best, bd = 0, 1e18
        for k in range(m):
            a, b = pts[k], pts[(k + 1) % n]
            dx, dy = b[0] - a[0], b[1] - a[1]
            L = dx * dx + dy * dy
            t = 0 if L == 0 else max(0, min(1, ((ix - a[0]) * dx + (iy - a[1]) * dy) / L))
            px, py = a[0] + t * dx, a[1] + t * dy
            d = (px - ix) ** 2 + (py - iy) ** 2
            if d < bd:
                best, bd = k, d
        return best

    def on_pan_start(self, e):
        self.drag = ("pan", e.x, e.y, self.ox, self.oy)

    def on_right(self, e):
        hit = self.find_point(e.x, e.y)
        if hit:
            i, j = hit
            self.snapshot()
            del self.shapes[i]["points"][j]
            self.sel, self.sel_pt = i, -1
            self.refresh_list(); self.render()
            self.drag = None
        else:
            self.on_pan_start(e)

    def on_drag(self, e):
        self.mouse = (e.x, e.y)
        if not self.drag:
            return
        if self.drag[0] == "pan":
            _, x0, y0, ox, oy = self.drag
            self.ox = ox - (e.x - x0) / self.zoom
            self.oy = oy - (e.y - y0) / self.zoom
            self.render()
        elif self.drag[0] == "pt":
            _, i, j = self.drag
            pts = self.shapes[i]["points"]
            ref = pts[j - 1] if j > 0 else (pts[j + 1] if j + 1 < len(pts) else None)
            ix, iy = self.to_img(e.x, e.y)
            pts[j] = list(self.snap(ix, iy, ref, e.state))
            self.render(fast=True)
        self.update_status()

    def on_release(self, e):
        if self.drag and self.drag[0] == "pt":
            self.refresh_list()
        self.drag = None
        self.render()

    def on_motion(self, e):
        self.mouse = (e.x, e.y)
        self.update_status()

    def delete_point(self):
        if self.sel >= 0 and 0 <= self.sel_pt < len(self.shapes[self.sel]["points"]):
            self.snapshot()
            del self.shapes[self.sel]["points"][self.sel_pt]
            self.sel_pt = min(self.sel_pt, len(self.shapes[self.sel]["points"]) - 1)
            self.refresh_list(); self.render()

    def _deselect_point(self):
        self.sel_pt = -1
        self.render()

    def _set_flag(self, name, v):
        setattr(self, name, v)
        self.render()

    def _toggle(self, name):
        v = not getattr(self, name)
        setattr(self, name, v)
        (self.fill_var if name == "fill" else self.fade_var).set(v)
        self.render()

    def toggle_help(self):
        self.show_help = not self.show_help
        self.render()

    # ------------------------------------------------------------------ disegno
    def render(self, fast=False):
        c = self.cv
        c.delete("all")
        if not self.img:
            c.create_text(c.winfo_width() / 2, c.winfo_height() / 2, fill="#9aa5b1", font=("Segoe UI", 14),
                          text="Apri un'immagine (pulsante a destra)")
            return
        cw, ch = c.winfo_width(), c.winfo_height()
        w, h = self.img.size
        # solo la parte visibile dell'immagine, ingrandita alla vista
        x0, y0 = max(0, int(math.floor(self.ox))), max(0, int(math.floor(self.oy)))
        x1, y1 = min(w, int(math.ceil(self.ox + cw / self.zoom)) + 1), min(h, int(math.ceil(self.oy + ch / self.zoom)) + 1)
        if x1 > x0 and y1 > y0:
            src = self.img
            if self.faded:
                if getattr(self, "_faded_img", None) is None:
                    self._faded_img = ImageEnhance.Brightness(ImageEnhance.Color(self.img).enhance(0.35)).enhance(0.55)
                src = self._faded_img
            crop = src.crop((x0, y0, x1, y1))
            tw, th = max(1, int(round((x1 - x0) * self.zoom))), max(1, int(round((y1 - y0) * self.zoom)))
            rs = Image.NEAREST if (self.zoom >= 2 or fast) else Image.BILINEAR
            crop = crop.resize((tw, th), rs)
            bg = Image.new("RGBA", crop.size, (52, 56, 66, 255))
            # scacchiera per le parti trasparenti
            bg.alpha_composite(crop)
            self._tkimg = ImageTk.PhotoImage(bg)
            sx, sy = self.to_scr(x0, y0)
            c.create_image(sx, sy, image=self._tkimg, anchor="nw")
        bx0, by0 = self.to_scr(0, 0)
        bx1, by1 = self.to_scr(w, h)
        c.create_rectangle(bx0, by0, bx1, by1, outline="#5b6573")
        for i, s in enumerate(self.shapes):
            self.draw_shape(i, s)
        if self.show_help:
            c.create_rectangle(16, 16, 1040, 200, fill="#11141a", outline="#c08a00")
            c.create_text(32, 30, anchor="nw", fill="#e8edf2", font=("Consolas", 10), text="COMANDI\n" + HELP)
        self.update_status()

    def draw_shape(self, i, s):
        c = self.cv
        col = COLORS[i % len(COLORS)]
        selected = i == self.sel
        pts = [self.to_scr(*p) for p in s["points"]]
        flat = [v for p in pts for v in p]
        if s["closed"] and len(pts) >= 3:
            if self.fill:
                c.create_polygon(*flat, fill=col, stipple="gray25", outline="")
            c.create_polygon(*flat, fill="", outline=col, width=3 if selected else 2)
        elif len(pts) >= 2:
            c.create_line(*flat, fill=col, width=3 if selected else 2)
        if selected and pts:
            # prossimo lato: dall'ultimo punto al mouse (tratteggiato)
            mx, my = self.mouse
            if not self.drag:
                c.create_line(pts[-1][0], pts[-1][1], mx, my, fill=col, dash=(4, 4))
        for j, (x, y) in enumerate(pts):
            r = HANDLE + (2 if (selected and j == self.sel_pt) else 0)
            if selected:
                c.create_oval(x - r, y - r, x + r, y + r, fill="#ffffff" if j == self.sel_pt else col, outline="#000000")
                if j == 0:
                    c.create_text(x + 9, y - 9, text="1", fill="#ffffff", font=("Segoe UI", 8, "bold"))
            else:
                c.create_oval(x - 3, y - 3, x + 3, y + 3, fill=col, outline="")
        if pts:
            cx = sum(p[0] for p in pts) / len(pts)
            cy = min(p[1] for p in pts) - 14
            c.create_text(cx, cy, text=s["name"], fill=col, font=("Segoe UI", 9, "bold" if selected else "normal"))

    def update_status(self):
        if not self.img:
            self.status.config(text="")
            return
        ix, iy = self.to_img(*self.mouse)
        sname = self.shapes[self.sel]["name"] if 0 <= self.sel < len(self.shapes) else "-"
        npt = len(self.shapes[self.sel]["points"]) if 0 <= self.sel < len(self.shapes) else 0
        pt = ""
        if 0 <= self.sel < len(self.shapes) and 0 <= self.sel_pt < npt:
            p = self.shapes[self.sel]["points"][self.sel_pt]
            pt = "   punto %d: (%.1f, %.1f)" % (self.sel_pt + 1, p[0], p[1])
        txt = "x %.1f   y %.1f     zoom %d%%     immagine %d x %d     forma: %s (%d punti)%s" % (
            ix, iy, round(self.zoom * 100), self.img.size[0], self.img.size[1], sname, npt, pt)
        fl = getattr(self, "_flash", None)
        if fl and time.time() < fl[1]:
            txt += "      >>> " + fl[0]
        self.status.config(text=txt)


def main():
    root = tk.Tk()
    args = [a for a in sys.argv[1:]]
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
