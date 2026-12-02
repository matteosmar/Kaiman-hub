# -*- coding: utf-8 -*-
"""
Grafica comune degli strumenti KAIMAN (Editor livelli, Editor collisioni).

Stesso sistema di Workspace Manager (tkinter + Pillow: angoli arrotondati antialias, pulsanti ttk a 9 parti, DPI nitido,
barra del titolo scura) con i colori del logo KAIMAN: verde palude quasi nero, accento verde coccodrillo, giallo
dell'occhio SOLO per la selezione (punti e oggetti scelti).
Icone: carattere "Segoe Fluent Icons" di Windows 11 (riserva: Segoe MDL2 Assets, poi testo).
"""
import ctypes
import os
import sys
import tkinter as tk
from tkinter import ttk
from tkinter import font as tkfont

from PIL import Image, ImageDraw, ImageTk

HERE = os.path.dirname(os.path.abspath(__file__))
def _res(name):
    """logo e icona: accanto ai programmi o nella cartella assets (dove li mette GitQuick quando riordina il progetto)"""
    for p in (os.path.join(HERE, name), os.path.join(HERE, "assets", name)):
        if os.path.exists(p):
            return p
    return os.path.join(HERE, name)


ICO_PATH = _res("kaiman.ico")
LOGO_PATH = _res("kaiman.png")

# ------------------------------------------------------------------ colori ---
# scala di grigi tinti di verde (dal fondo del logo) + accento (il coccodrillo) + selezione (l'occhio)
G950, G900, G850, G800 = "#0a1210", "#0e1915", "#13211c", "#192a24"
G750, G700, G600, G500 = "#1f332c", "#26403a", "#33554b", "#4a6e63"
G400, G300, G200, G50 = "#6f8f83", "#93ada3", "#bfd3ca", "#eef6f1"
BG, PANEL, PANEL2, FIELD, LINE = G900, G850, G800, G950, G700
FG, FG2, MUTED = G50, G200, G400
ACCENT, ACCENT_HI, ACCENT_TX = "#4cc97c", "#6fdc98", "#04140b"
ACCENT_SOFT = "#1d4a33"
SELECT = "#f5c518"            # occhio del logo: solo cose selezionate
SELECT_SOFT = "#5a4a12"
OK, WARN, BAD = "#4cc97c", "#f0a43a", "#ff6b6b"
BAD_SOFT = "#3d1f22"
CANVAS_BG = "#08100d"

# colori delle forme di collisione per tipo (leggibili sopra qualsiasi immagine)
TAG_COL = {"solido": "#ff5a4f", "pavimento": "#ffd23f", "piattaforma": "#4cc97c", "parete": "#ff9f43",
           "soffitto": "#c58bff", "acqua": "#4aa8ff", "pericolo": "#ff3d7f", "zona": "#5fe0e6", "altro": "#d0d6d3"}
TAGS = list(TAG_COL.keys())

FAM, FAM_D, MONO = "Segoe UI", "Segoe UI", "Consolas"
ICON_FAM = None
F = {}
SC = 1.0


def px(n):
    return max(1, int(round(n * SC)))


def enable_dpi_awareness():
    """Senza questo Windows ingrandisce la finestra come un'immagine: tutto sgranato. Va chiamata PRIMA di tk.Tk()."""
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def init(root):
    """Fattore di scala, caratteri, stile ttk, icona della finestra. Da chiamare subito dopo tk.Tk()."""
    global SC, FAM, FAM_D, MONO, ICON_FAM
    try:
        SC = max(1.0, root.winfo_fpixels("1i") / 96.0)
    except Exception:
        SC = 1.0
    root.tk.call("tk", "scaling", SC * 96.0 / 72.0)
    fams = set(tkfont.families(root))
    FAM = "Segoe UI Variable Text" if "Segoe UI Variable Text" in fams else "Segoe UI"
    FAM_D = "Segoe UI Variable Display" if "Segoe UI Variable Display" in fams else FAM
    MONO = "Cascadia Mono" if "Cascadia Mono" in fams else "Consolas"
    ICON_FAM = next((f for f in ("Segoe Fluent Icons", "Segoe MDL2 Assets") if f in fams), None)
    F.update({
        "base": (FAM, 10), "bold": (FAM, 10, "bold"), "small": (FAM, 9), "smallb": (FAM, 9, "bold"),
        "cap": (FAM, 8, "bold"), "sec": (FAM, 11, "bold"), "title": (FAM_D, 13, "bold"), "big": (FAM_D, 17, "bold"),
        "mono": (MONO, 9), "monob": (MONO, 9, "bold"), "icon": (ICON_FAM or FAM, 11), "icon_s": (ICON_FAM or FAM, 9),
        "icon_l": (ICON_FAM or FAM, 14),
    })
    root.configure(bg=BG)
    try:
        root.iconbitmap(ICO_PATH)
    except Exception:
        pass
    apply_style(root)


# icone (Segoe Fluent Icons): nome -> carattere; riserva testuale se il carattere manca
_ICONS = {"add": "", "close": "", "delete": "", "copy": "", "edit": "",
          "undo": "", "redo": "", "save": "", "open": "", "eye": "", "eye_off": "",
          "lock": "", "unlock": "", "zoom": "", "zoom_in": "", "zoom_out": "",
          "fit": "", "layers": "", "link": "", "import": "", "export": "",
          "info": "", "warn": "", "check": "", "rotate": "", "pointer": "",
          "move": "", "pen": "", "nodes": "", "grid": "", "trace": "",
          "fade": "", "person": "", "sliders": "", "flip": "", "magnet": "",
          "game": "", "package": "", "map": "", "help": "", "folder": "",
          "send": "", "chev_r": "", "chev_d": "", "chev_u": "", "fill": "", "home": ""}
_FALLBACK = {"add": "+", "close": "x", "delete": "x", "undo": "<", "redo": ">", "eye": "o", "eye_off": "-",
             "lock": "#", "unlock": "o", "check": "v", "chev_r": ">", "chev_d": "v"}


def icon(name):
    if ICON_FAM:
        return _ICONS.get(name, "")
    return _FALLBACK.get(name, "")


# ------------------------------------------------------------------ colori: utilita' ---
def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    ra, rb = _rgb(a), _rgb(b)
    return "#%02x%02x%02x" % tuple(int(ra[i] + (rb[i] - ra[i]) * t) for i in range(3))


def rgba(h, a):
    r, g, b = _rgb(h)
    return (r, g, b, int(a))


def dark_titlebar(win):
    """Barra del titolo scura (Windows 10/11)."""
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        val = ctypes.c_int(1)
        for attr in (20, 19):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), 4)
        # bordo e didascalia del colore del fondo (Windows 11; ignorato altrove)
        col = ctypes.c_int(int(BG[5:7] + BG[3:5] + BG[1:3], 16))
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(col), 4)
    except Exception:
        pass


# ------------------------------------------------------------------ disegno arrotondato ---
_SS = 3


def rr_image(w, h, r, c1, c2=None, outline=None, width=1):
    """Rettangolo arrotondato antialias (con sfumatura verticale c1->c2) come immagine PIL."""
    ss = _SS
    W, H = max(1, w * ss), max(1, h * ss)
    if c2 and c2 != c1:
        top, bot = Image.new("RGBA", (W, H), c1), Image.new("RGBA", (W, H), c2)
        base = Image.composite(bot, top, Image.linear_gradient("L").resize((W, H)))
    else:
        base = Image.new("RGBA", (W, H), c1)
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, W - 1, H - 1), radius=r * ss, fill=255)
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.paste(base, (0, 0), mask)
    if outline:
        ImageDraw.Draw(out).rounded_rectangle((0, 0, W - 1, H - 1), radius=r * ss, outline=outline, width=width * ss)
    return out.resize((max(1, w), max(1, h)), Image.LANCZOS)


class Panel(tk.Frame):
    """Riquadro con angoli arrotondati ridisegnato a ogni ridimensionamento. I widget vanno in `.body`."""

    def __init__(self, parent, fill=PANEL, outer=BG, radius=14, pad=12, outline=None, **kw):
        super().__init__(parent, bg=outer, **kw)
        self.fill, self.outer, self.radius, self.outline = fill, outer, px(radius), outline
        self.cv = tk.Canvas(self, bg=outer, highlightthickness=0, bd=0)
        self.cv.place(x=0, y=0, relwidth=1, relheight=1)
        p = px(pad)
        self.body = tk.Frame(self, bg=fill)
        self.body.place(x=p, y=p, relwidth=1, relheight=1, width=-2 * p, height=-2 * p)
        self._img = None
        self._job = None
        self._size = (0, 0)
        self.bind("<Configure>", self._on_cfg)

    def _on_cfg(self, e):
        if (e.width, e.height) == self._size or e.width < 4 or e.height < 4:
            return
        self._size = (e.width, e.height)
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(20, self._draw)

    def _draw(self):
        self._job = None
        w, h = self._size
        self._img = ImageTk.PhotoImage(rr_image(w, h, self.radius, self.fill, outline=self.outline))
        self.cv.delete("all")
        self.cv.create_image(0, 0, anchor="nw", image=self._img)


# ------------------------------------------------------------------ stile ttk ---
def apply_style(root):
    s = ttk.Style(root)
    s.theme_use("clam")
    root.option_add("*TCombobox*Listbox.background", PANEL2)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    root.option_add("*TCombobox*Listbox.selectBackground", G600)
    root.option_add("*TCombobox*Listbox.selectForeground", FG)
    root.option_add("*TCombobox*Listbox.font", F["base"])
    root.option_add("*TCombobox*Listbox.borderWidth", 0)
    s.configure(".", background=PANEL, foreground=FG, fieldbackground=FIELD, font=F["base"], bordercolor=LINE,
                lightcolor=FIELD, darkcolor=FIELD, troughcolor=PANEL, focuscolor=PANEL, selectbackground=G600,
                selectforeground=FG, insertcolor=FG)
    s.configure("TFrame", background=PANEL)
    s.configure("Bg.TFrame", background=BG)
    s.configure("TLabel", background=PANEL, foreground=FG)
    s.configure("Muted.TLabel", background=PANEL, foreground=MUTED, font=F["small"])
    s.configure("Cap.TLabel", background=PANEL, foreground=MUTED, font=F["cap"])
    s.configure("Sec.TLabel", background=PANEL, foreground=FG, font=F["sec"])
    s.configure("Bg.TLabel", background=BG, foreground=FG)
    s.configure("BgMuted.TLabel", background=BG, foreground=MUTED, font=F["small"])
    s.configure("Title.TLabel", background=BG, foreground=FG, font=F["title"])
    s.configure("TEntry", fieldbackground=FIELD, foreground=FG, insertcolor=FG, padding=(px(7), px(4)),
                bordercolor=LINE, lightcolor=LINE, darkcolor=LINE)
    s.map("TEntry", bordercolor=[("focus", ACCENT)], lightcolor=[("focus", ACCENT)], darkcolor=[("focus", ACCENT)],
          fieldbackground=[("disabled", PANEL)], foreground=[("disabled", MUTED)])
    s.configure("Num.TEntry", font=F["mono"])
    s.configure("TCombobox", fieldbackground=FIELD, background=LINE, foreground=FG, arrowcolor=MUTED,
                padding=(px(7), px(3)), bordercolor=LINE, lightcolor=LINE, darkcolor=LINE, selectbackground=FIELD,
                selectforeground=FG)
    s.map("TCombobox", fieldbackground=[("readonly", FIELD), ("disabled", PANEL)],
          foreground=[("readonly", FG), ("disabled", MUTED)],
          bordercolor=[("focus", ACCENT)], arrowcolor=[("active", ACCENT_HI)])
    for st in ("TCheckbutton", "TRadiobutton"):
        s.configure(st, background=PANEL, foreground=FG, focuscolor=PANEL, indicatorbackground=FIELD,
                    bordercolor=LINE, indicatormargin=(0, 0, px(6), 0))
        s.map(st, background=[("active", PANEL)], indicatorcolor=[("selected", ACCENT), ("!selected", FIELD)],
              foreground=[("disabled", MUTED)])
    s.layout("Vertical.TScrollbar", [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
        ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
    s.configure("Vertical.TScrollbar", width=px(8), background=G600, troughcolor=PANEL, borderwidth=0,
                bordercolor=PANEL, lightcolor=G600, darkcolor=G600)
    s.map("Vertical.TScrollbar", background=[("active", G500)])
    s.configure("Horizontal.TScale", background=ACCENT, troughcolor=G700, bordercolor=PANEL, lightcolor=ACCENT,
                darkcolor=ACCENT, sliderthickness=px(12))

    size, r = px(22), px(8)
    keep = []

    def img(color, outline=None):
        if color is None:
            ph = ImageTk.PhotoImage(Image.new("RGBA", (size, size), (0, 0, 0, 0)))
        else:
            ph = ImageTk.PhotoImage(rr_image(size, size, r, color, outline=outline))
        keep.append(ph)
        return ph

    def make(style, normal, hover, behind, fg=FG, font=None, pad=(10, 4), press=None, outline=None, fg_hover=None):
        a, b = img(normal, outline), img(hover, outline)
        c = img(press or hover, outline)
        d = img(mix(normal, behind, 0.55) if normal else None)
        el = "%s.bg" % style
        s.element_create(el, "image", a, ("disabled", d), ("pressed", c), ("active", b), border=r, sticky="nswe")
        s.layout(style, [(el, {"sticky": "nswe", "children": [
            ("Button.padding", {"sticky": "nswe", "children": [("Button.label", {"sticky": "nswe"})]})]})])
        s.configure(style, background=behind, foreground=fg, font=font or F["small"],
                    padding=(px(pad[0]), px(pad[1])), borderwidth=0, focuscolor=behind, width=0, anchor="center")
        s.map(style, background=[("active", behind), ("pressed", behind), ("disabled", behind)],
              foreground=[("disabled", G500)] + ([("active", fg_hover)] if fg_hover else []))

    soft, soft_h = G750, G700
    make("TButton", soft, soft_h, PANEL, FG, F["small"], (10, 4), press=G600)
    make("Accent.TButton", ACCENT, ACCENT_HI, PANEL, ACCENT_TX, F["smallb"], (12, 4))
    make("Danger.TButton", BAD_SOFT, "#4d2629", PANEL, "#ff9a9a", F["small"], (10, 4))
    make("Ghost.TButton", None, G750, PANEL, FG2, F["small"], (8, 4), press=G700, fg_hover=FG)
    make("Icon.TButton", None, G750, PANEL, FG2, F["icon"], (6, 4), press=G700, fg_hover=FG)
    make("IconOn.TButton", ACCENT_SOFT, "#24583d", PANEL, ACCENT_HI, F["icon"], (6, 4))
    make("Seg.TButton", None, G750, PANEL2, MUTED, F["small"], (10, 4), press=G700, fg_hover=FG)
    make("SegOn.TButton", G600, G600, PANEL2, FG, F["smallb"], (10, 4))
    make("Top.TButton", PANEL2, G750, BG, FG, F["small"], (11, 5), press=G700)
    make("TopIcon.TButton", None, PANEL2, BG, FG2, F["icon"], (7, 5), press=G750, fg_hover=FG)
    make("TopAccent.TButton", ACCENT, ACCENT_HI, BG, ACCENT_TX, F["smallb"], (12, 5))
    make("TopWarn.TButton", "#5a3c10", "#6b4814", BG, "#ffd08a", F["smallb"], (12, 5))
    make("Row.TButton", None, G700, PANEL2, FG2, F["icon_s"], (4, 2), press=G600, fg_hover=FG)
    root._kaiman_style_keep = keep
    return s


def dark_menu(parent):
    return tk.Menu(parent, tearoff=0, bg=PANEL2, fg=FG, activebackground=G600, activeforeground=FG, bd=0,
                   font=F["base"], activeborderwidth=0, relief="flat")


# ------------------------------------------------------------------ piccoli widget ---
def section(parent, text, bg=PANEL, pady=(0, 6)):
    """Titoletto di sezione: maiuscolo piccolo e grigio (le etichette non devono competere con i valori)."""
    lb = tk.Label(parent, text=text.upper(), bg=bg, fg=MUTED, font=F["cap"], anchor="w")
    lb.pack(fill="x", pady=pady)
    return lb


def hline(parent, bg=PANEL, color=LINE, pady=8):
    f = tk.Frame(parent, bg=color, height=1)
    f.pack(fill="x", pady=px(pady))
    return f


class Tip:
    """Suggerimento che compare passando sopra un widget (dopo mezzo secondo)."""

    def __init__(self, widget, text):
        self.w, self.text, self.tw, self.job = widget, text, None, None
        widget.bind("<Enter>", self._enter, add="+")
        widget.bind("<Leave>", self._leave, add="+")
        widget.bind("<ButtonPress>", self._leave, add="+")

    def _enter(self, _e):
        self.job = self.w.after(450, self._show)

    def _leave(self, _e=None):
        if self.job:
            self.w.after_cancel(self.job)
            self.job = None
        if self.tw:
            self.tw.destroy()
            self.tw = None

    def _show(self):
        if self.tw or not self.text:
            return
        x = self.w.winfo_rootx() + self.w.winfo_width() // 2
        y = self.w.winfo_rooty() + self.w.winfo_height() + px(6)
        self.tw = tw = tk.Toplevel(self.w)
        tw.wm_overrideredirect(True)
        tw.configure(bg=G600)
        tk.Label(tw, text=self.text, bg=G800, fg=FG, font=F["small"], padx=px(8), pady=px(4), justify="left",
                 wraplength=px(320)).pack(padx=1, pady=1)
        tw.update_idletasks()
        x -= tw.winfo_width() // 2
        tw.geometry("+%d+%d" % (max(0, x), y))


def icon_button(parent, name, cmd, tip=None, style="Icon.TButton", text=None):
    t = icon(name) if ICON_FAM else (text or name)
    b = ttk.Button(parent, text=t, command=cmd, style=style)
    if tip:
        Tip(b, tip)
    return b


def button(parent, text, cmd, style="TButton", ico=None, tip=None):
    """Pulsante con icona (carattere dei simboli) + testo: l'icona va in un'etichetta separata del pulsante non si puo',
    quindi si usa il testo semplice; l'icona solo nei pulsanti-icona."""
    b = ttk.Button(parent, text=text, command=cmd, style=style)
    if tip:
        Tip(b, tip)
    return b


class Segmented(tk.Frame):
    """Scelta fra pochi valori (es. strumenti): pulsanti attaccati, quello scelto acceso."""

    def __init__(self, parent, items, command, bg=PANEL2, value=None):
        super().__init__(parent, bg=bg)
        self.command, self.buttons, self.value = command, {}, value
        for key, label, tip in items:
            b = ttk.Button(self, text=label, style="Seg.TButton", command=lambda k=key: self.set(k, True))
            b.pack(side="left", padx=(0, px(2)))
            if tip:
                Tip(b, tip)
            self.buttons[key] = b
        if value is not None:
            self.set(value)

    def set(self, key, call=False):
        self.value = key
        for k, b in self.buttons.items():
            b.configure(style="SegOn.TButton" if k == key else "Seg.TButton")
        if call and self.command:
            self.command(key)


class Toggle(tk.Canvas):
    """Interruttore a pillola (on/off) disegnato con Pillow, con etichetta a destra."""

    _cache = {}

    def __init__(self, parent, text, variable, command=None, bg=PANEL):
        w, h = px(30), px(16)
        super().__init__(parent, width=w + px(8) + tkfont.Font(font=F["small"]).measure(text), height=max(h, px(18)),
                         bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self.var, self.command, self.w, self.h = variable, command, w, h
        self.img = None
        self.create_text(w + px(8), max(h, px(18)) // 2, text=text, anchor="w", fill=FG2, font=F["small"])
        self.knob = None
        self.bind("<Button-1>", self._click)
        variable.trace_add("write", lambda *_: self._draw())
        self._draw()

    def _pill(self, on):
        key = (self.w, self.h, on)
        if key not in Toggle._cache:
            ss = 4
            W, H = self.w * ss, self.h * ss
            im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H // 2, fill=ACCENT if on else G700)
            m = 2 * ss
            k = H - 2 * m
            x0 = W - m - k if on else m
            d.ellipse((x0, m, x0 + k, m + k), fill=ACCENT_TX if on else G300)
            Toggle._cache[key] = ImageTk.PhotoImage(im.resize((self.w, self.h), Image.LANCZOS))
        return Toggle._cache[key]

    def _draw(self):
        if self.knob is None:
            self.knob = self.create_image(0, max(self.h, px(18)) // 2, anchor="w", image=self._pill(bool(self.var.get())))
        else:
            self.itemconfigure(self.knob, image=self._pill(bool(self.var.get())))

    def _click(self, _e):
        self.var.set(not bool(self.var.get()))
        if self.command:
            self.command()


class Slider(tk.Canvas):
    """Cursore orizzontale: binario arrotondato, parte piena nel colore d'accento, pomello chiaro."""

    def __init__(self, parent, variable, from_, to, command=None, bg=PANEL, width=200):
        super().__init__(parent, height=px(20), width=px(width), bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self.var, self.a, self.b, self.command = variable, float(from_), float(to), command
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Button-1>", self._set)
        self.bind("<B1-Motion>", self._set)
        variable.trace_add("write", lambda *_: self._draw())

    def _draw(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        m = px(8)
        y = h // 2
        t = (float(self.var.get()) - self.a) / (self.b - self.a)
        t = max(0.0, min(1.0, t))
        x = m + t * (w - 2 * m)
        self.create_line(m, y, w - m, y, fill=G700, width=px(4), capstyle="round")
        self.create_line(m, y, x, y, fill=ACCENT, width=px(4), capstyle="round")
        r = px(7)
        self.create_oval(x - r, y - r, x + r, y + r, fill=FG, outline=G900)

    def _set(self, e):
        w = self.winfo_width()
        m = px(8)
        t = max(0.0, min(1.0, (e.x - m) / max(1, w - 2 * m)))
        self.var.set(round(self.a + t * (self.b - self.a), 1))
        if self.command:
            self.command(self.var.get())


class Toast:
    """Avviso breve in basso al centro di un widget (sparisce da solo)."""

    def __init__(self, host):
        self.host, self.win, self.job = host, None, None

    def show(self, text, kind="info", ms=2600):
        self.hide()
        col = {"info": G600, "ok": ACCENT, "warn": WARN, "bad": BAD}.get(kind, G600)
        self.win = f = tk.Frame(self.host, bg=col)
        inner = tk.Frame(f, bg=G800)
        inner.pack(padx=(px(3), 1), pady=1)
        tk.Label(inner, text=text, bg=G800, fg=FG, font=F["small"], padx=px(12), pady=px(6), wraplength=px(560),
                 justify="left").pack()
        f.place(relx=0.5, rely=1.0, y=-px(16), anchor="s")
        f.lift()
        self.job = self.host.after(ms, self.hide)

    def hide(self):
        if self.job:
            try:
                self.host.after_cancel(self.job)
            except Exception:
                pass
            self.job = None
        if self.win is not None:
            self.win.destroy()
            self.win = None


# ------------------------------------------------------------------ finestre di dialogo ---
class Dialog(tk.Toplevel):
    def __init__(self, parent, title):
        super().__init__(parent, bg=PANEL)
        self.withdraw()
        self.title(title)
        self.resizable(False, False)
        self.transient(parent.winfo_toplevel())
        try:
            self.iconbitmap(ICO_PATH)
        except tk.TclError:
            pass
        self.result = None
        self.body = tk.Frame(self, bg=PANEL)
        self.body.pack(fill="both", expand=True, padx=px(22), pady=(px(18), px(16)))
        self.bind("<Escape>", lambda _e: self.destroy())

    def buttons(self, items):
        row = tk.Frame(self.body, bg=PANEL)
        row.pack(fill="x", pady=(px(16), 0))
        for text, style, cmd in reversed(items):
            ttk.Button(row, text=text, style=style, command=cmd).pack(side="right", padx=(px(6), 0))
        return row

    def show(self):
        dark_titlebar(self)
        self.update_idletasks()
        p = self.master.winfo_toplevel()
        x = p.winfo_rootx() + (p.winfo_width() - self.winfo_reqwidth()) // 2
        y = p.winfo_rooty() + (p.winfo_height() - self.winfo_reqheight()) // 3
        self.geometry("+%d+%d" % (max(0, x), max(0, y)))
        self.deiconify()
        self.grab_set()
        self.wait_window()
        return self.result


def ask(parent, title, text, buttons=(("Annulla", None), ("OK", True)), danger=False, detail=None):
    """Domanda con pulsanti; restituisce il valore del pulsante premuto (None con ESC o chiudendo)."""
    d = Dialog(parent, title)
    tk.Label(d.body, text=title, bg=PANEL, fg=FG, font=F["sec"], anchor="w", justify="left").pack(fill="x")
    tk.Label(d.body, text=text, bg=PANEL, fg=FG2, font=F["base"], anchor="w", justify="left",
             wraplength=px(420)).pack(fill="x", pady=(px(6), 0))
    if detail:
        tk.Label(d.body, text=detail, bg=PANEL, fg=MUTED, font=F["small"], anchor="w", justify="left",
                 wraplength=px(420)).pack(fill="x", pady=(px(8), 0))

    def done(v):
        d.result = v
        d.destroy()
    items = []
    for i, (label, val) in enumerate(buttons):
        last = i == len(buttons) - 1
        style = ("Danger.TButton" if danger else "Accent.TButton") if last else "TButton"
        items.append((label, style, lambda v=val: done(v)))
    d.buttons(items)
    d.bind("<Return>", lambda _e: done(buttons[-1][1]))
    return d.show()


def info(parent, title, text, detail=None):
    return ask(parent, title, text, (("OK", True),), detail=detail)


def ask_text(parent, title, prompt, initial=""):
    d = Dialog(parent, title)
    tk.Label(d.body, text=prompt, bg=PANEL, fg=FG2, font=F["base"], anchor="w").pack(fill="x", pady=(0, px(8)))
    v = tk.StringVar(value=initial)
    e = ttk.Entry(d.body, textvariable=v, width=44)
    e.pack(fill="x")
    e.focus_set()
    e.select_range(0, "end")

    def ok():
        d.result = v.get().strip()
        d.destroy()
    d.buttons([("Annulla", "TButton", d.destroy), ("OK", "Accent.TButton", ok)])
    d.bind("<Return>", lambda _e: ok())
    return d.show()


# ------------------------------------------------------------------ immagini ---
def checker(w, h, a=(20, 32, 27), b=(26, 40, 34), cell=8):
    """Scacchiera per le parti trasparenti."""
    im = Image.new("RGB", (w, h), a)
    d = ImageDraw.Draw(im)
    for y in range(0, h, cell):
        for x in range((y // cell) % 2 * cell, w, cell * 2):
            d.rectangle((x, y, x + cell - 1, y + cell - 1), fill=b)
    return im


def logo_image(size):
    try:
        im = Image.open(LOGO_PATH).convert("RGBA")
        return ImageTk.PhotoImage(im.resize((size, size), Image.LANCZOS))
    except Exception:
        return None


def header(parent, title, subtitle=""):
    """Barra alta delle finestre: logo, nome del programma, sottotitolo (file aperto). Restituisce (frame, sottotitolo, destra)."""
    bar = tk.Frame(parent, bg=BG)
    bar.pack(side="top", fill="x", padx=px(12), pady=(px(10), px(8)))
    lg = logo_image(px(30))
    if lg:
        l = tk.Label(bar, image=lg, bg=BG)
        l.image = lg
        l.pack(side="left", padx=(0, px(10)))
    box = tk.Frame(bar, bg=BG)
    box.pack(side="left")
    tk.Label(box, text=title, bg=BG, fg=FG, font=F["title"], anchor="w").pack(anchor="w")
    sub = tk.Label(box, text=subtitle, bg=BG, fg=MUTED, font=F["small"], anchor="w")
    sub.pack(anchor="w")
    right = tk.Frame(bar, bg=BG)
    right.pack(side="right")
    return bar, sub, right
