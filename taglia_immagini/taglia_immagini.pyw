"""Taglia Immagini - taglio senza perdita per gli sfondi del gioco.

Taglia: tieni la parte destra, la sinistra o ENTRAMBE (due file separati),
        trascinando i bordi direttamente sull'anteprima. Puo' creare anche la
        "tela" per Nano Banana Pro (striscia sul bordo, resto vuoto).
Unisci: affianca l'immagine vecchia e quella nuova togliendo la striscia ripetuta.

Tutto viene salvato in PNG: i pixel tagliati restano identici all'originale.
"""
import os
import tkinter as tk
from tkinter import filedialog

import customtkinter as ctk
from PIL import Image, ImageEnhance, ImageTk

try:
    from tkinterdnd2 import DND_FILES, TkinterDnD
    DND = True
except Exception:  # il trascinamento e' un extra: senza, si usa il clic
    DND = False

# ---------- palette presa dallo sfondo del gioco ----------
BG = "#1E2A23"       # pineta in ombra
PANEL = "#26362D"
PANEL_2 = "#2F4237"
LINE = "#3D5246"
TEXT = "#EEF1EA"     # neve
MUTED = "#A3B3A7"
HONEY = "#E8B04A"    # luce del tramonto -> parte DESTRA
HONEY_HOVER = "#F2C468"
HONEY_INK = "#2A1E08"
SKY = "#7FB0E0"      # cielo -> parte SINISTRA
SKY_HOVER = "#9CC3EA"
SKY_INK = "#0F2236"

QUI = os.path.dirname(os.path.abspath(__file__))
LOGO = os.path.join(QUI, "logo.ico")
SALVATE = os.path.join(QUI, "Immagini salvate")
RECENTI = os.path.join(SALVATE, "Ultimi 2 giorni")
ARCHIVIO = os.path.join(SALVATE, "Archivio")
GIORNI_RECENTI = 2

TIPI = [("Immagini", "*.png *.jpg *.jpeg *.webp *.bmp"), ("Tutti i file", "*.*")]
VUOTO = {"Bianco": (255, 255, 255), "Grigio": (128, 128, 128), "Nero": (0, 0, 0),
         "Trasparente": None}


def font(size, weight="normal", display=False):
    fam = "Segoe UI Variable Display" if display else "Segoe UI Variable Text"
    return ctk.CTkFont(family=fam, size=size, weight=weight)


def salva_png(img, percorso, sorgente=None):
    extra = {}
    if sorgente is not None:
        for k in ("icc_profile", "dpi"):
            if sorgente.info.get(k):
                extra[k] = sorgente.info[k]
    img.save(percorso, "PNG", optimize=True, **extra)


def nome_libero(percorso):
    base, ext = os.path.splitext(percorso)
    n, finale = 2, percorso
    while os.path.exists(finale):
        finale = f"{base}_{n}{ext}"
        n += 1
    return finale


def riordina_salvate():
    """Crea le cartelle e sposta in Archivio i file piu' vecchi di 2 giorni.
    Ritorna quanti file sono stati spostati."""
    import shutil
    import time
    os.makedirs(RECENTI, exist_ok=True)
    os.makedirs(ARCHIVIO, exist_ok=True)
    limite = time.time() - GIORNI_RECENTI * 24 * 3600
    spostati = 0
    for nome in os.listdir(RECENTI):
        p = os.path.join(RECENTI, nome)
        try:
            if os.path.isfile(p) and os.path.getmtime(p) < limite:
                shutil.move(p, nome_libero(os.path.join(ARCHIVIO, nome)))
                spostati += 1
        except OSError:
            pass  # file aperto in un altro programma: ci riprova al prossimo avvio
    return spostati


def apri_immagine(p):
    img = Image.open(p)
    img.load()
    return img


class Base(ctk.CTk, *( (TkinterDnD.DnDWrapper,) if DND else () )):
    def __init__(self):
        super().__init__()
        if DND:
            try:
                self.TkdndVersion = TkinterDnD._require(self)
            except Exception:
                pass


# =====================================================================
class LatoCard(ctk.CTkFrame):
    """Controlli per una parte (destra o sinistra): barra, % e pixel."""

    def __init__(self, master, titolo, colore, hover, on_change):
        super().__init__(master, fg_color=PANEL_2, corner_radius=10)
        self.on_change = on_change
        self.larghezza_img = 0
        self.px = 0

        testa = ctk.CTkFrame(self, fg_color="transparent")
        testa.pack(fill="x", padx=14, pady=(12, 4))
        ctk.CTkFrame(testa, width=10, height=10, corner_radius=5,
                     fg_color=colore).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(testa, text=titolo, font=font(14, "bold"),
                     text_color=TEXT).pack(side="left")
        self.lbl_dim = ctk.CTkLabel(testa, text="", font=font(12), text_color=MUTED)
        self.lbl_dim.pack(side="right")

        self.slider = ctk.CTkSlider(self, from_=1, to=99, number_of_steps=196,
                                    progress_color=colore, button_color=colore,
                                    button_hover_color=hover, fg_color=LINE,
                                    command=self._da_slider)
        self.slider.pack(fill="x", padx=10, pady=(4, 8))

        riga = ctk.CTkFrame(self, fg_color="transparent")
        riga.pack(fill="x", padx=14, pady=(0, 12))
        self.e_perc = self._campo(riga, "%")
        self.e_px = self._campo(riga, "px")
        self.e_perc.bind("<Return>", lambda e: self._da_perc())
        self.e_perc.bind("<FocusOut>", lambda e: self._da_perc())
        self.e_px.bind("<Return>", lambda e: self._da_px())
        self.e_px.bind("<FocusOut>", lambda e: self._da_px())

    def _campo(self, master, unita):
        box = ctk.CTkFrame(master, fg_color="transparent")
        box.pack(side="left", padx=(0, 14))
        e = ctk.CTkEntry(box, width=72, height=30, font=font(13), justify="right",
                         fg_color=BG, border_color=LINE, text_color=TEXT)
        e.pack(side="left")
        ctk.CTkLabel(box, text=unita, font=font(12), text_color=MUTED).pack(
            side="left", padx=(6, 0))
        return e

    def imposta_immagine(self, larghezza, perc):
        self.larghezza_img = larghezza
        self.set_px(round(larghezza * perc / 100))

    def set_px(self, px, avvisa=True):
        if not self.larghezza_img:
            return
        self.px = max(1, min(self.larghezza_img - 1, int(px)))
        perc = self.px * 100 / self.larghezza_img
        self.slider.set(perc)
        for e, v in ((self.e_perc, f"{perc:.1f}"), (self.e_px, str(self.px))):
            e.delete(0, "end")
            e.insert(0, v)
        if avvisa:
            self.on_change()

    def _da_slider(self, v):
        self.set_px(round(self.larghezza_img * float(v) / 100))

    def _da_perc(self):
        try:
            self.set_px(round(self.larghezza_img * float(self.e_perc.get().replace(",", ".")) / 100))
        except ValueError:
            self.set_px(self.px)

    def _da_px(self):
        try:
            self.set_px(int(float(self.e_px.get())))
        except ValueError:
            self.set_px(self.px)

    def aggiorna_altezza(self, h):
        self.lbl_dim.configure(text=f"{self.px} × {h} px")


# =====================================================================
class VistaTaglia(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.img = None
        self.path = None
        self._cache = None       # (w, h, base, scura)
        self._tk = None
        self._geo = None         # (ox, oy, pw, ph, k)
        self._trascino = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # ---- anteprima ----
        cornice = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=12)
        cornice.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        self.canvas = tk.Canvas(cornice, bg=PANEL, highlightthickness=0, cursor="hand2")
        self.canvas.pack(fill="both", expand=True, padx=12, pady=12)
        self.canvas.bind("<Configure>", lambda e: self.disegna())
        self.canvas.bind("<ButtonPress-1>", self._premi)
        self.canvas.bind("<B1-Motion>", self._trascina)
        self.canvas.bind("<ButtonRelease-1>", lambda e: setattr(self, "_trascino", None))
        self.canvas.bind("<Motion>", self._cursore)
        app.abilita_drop(self.canvas, self.carica)

        # ---- pannello laterale ----
        lato = ctk.CTkFrame(self, width=330, fg_color="transparent")
        lato.grid(row=0, column=1, sticky="ns")

        ctk.CTkLabel(lato, text="Cosa tenere", font=font(13), text_color=MUTED,
                     anchor="w").pack(fill="x", pady=(0, 6))
        self.modo = ctk.CTkSegmentedButton(
            lato, values=["Sinistra", "Entrambe", "Destra"], command=lambda v: self.cambio_modo(),
            font=font(13, "bold"), height=36, fg_color=PANEL, unselected_color=PANEL,
            unselected_hover_color=PANEL_2, selected_color=LINE,
            selected_hover_color=LINE, text_color=TEXT)
        self.modo.set("Destra")
        self.modo.pack(fill="x", pady=(0, 14))

        self.zona_card = ctk.CTkFrame(lato, fg_color="transparent")
        self.zona_card.pack(fill="x")
        self.card_sx = LatoCard(self.zona_card, "Parte sinistra", SKY, SKY_HOVER, self.disegna)
        self.card_dx = LatoCard(self.zona_card, "Parte destra", HONEY, HONEY_HOVER, self.disegna)

        # tela per Nano Banana
        tela = ctk.CTkFrame(lato, fg_color=PANEL_2, corner_radius=10)
        tela.pack(fill="x", pady=(14, 0))
        self.sw_tela = ctk.CTkSwitch(tela, text="Crea anche la tela per Nano Banana",
                                     font=font(13, "bold"), text_color=TEXT,
                                     progress_color=HONEY, button_color=TEXT,
                                     fg_color=LINE, command=self._tela_cambiata)
        self.sw_tela.pack(anchor="w", padx=14, pady=(12, 2))
        ctk.CTkLabel(tela, text=("Stessa misura dell'originale: la striscia va sul bordo\n"
                                 "da cui continuare, il resto resta vuoto da riempire."),
                     font=font(12), text_color=MUTED, justify="left", anchor="w").pack(
            fill="x", padx=14)
        self.colore = ctk.CTkSegmentedButton(
            tela, values=list(VUOTO), font=font(12), height=28, fg_color=PANEL,
            unselected_color=PANEL, unselected_hover_color=LINE, selected_color=LINE,
            selected_hover_color=LINE, text_color=TEXT)
        self.colore.set("Bianco")
        self.colore.pack(fill="x", padx=14, pady=(8, 14))
        self._tela_cambiata()

        self.btn_salva = ctk.CTkButton(
            lato, text="Apri un'immagine per iniziare", height=46, corner_radius=10,
            font=font(15, "bold"), fg_color=HONEY, hover_color=HONEY_HOVER,
            text_color=HONEY_INK, text_color_disabled="#6B5A33", state="disabled",
            command=self.salva)
        self.btn_salva.pack(fill="x", pady=(18, 6))
        ctk.CTkLabel(lato, text="PNG senza perdita, in Immagini salvate.",
                     font=font(12), text_color=MUTED).pack()

        self.cambio_modo()

    # ---------- stato ----------
    def lati(self):
        m = self.modo.get()
        return {"Destra": ["dx"], "Sinistra": ["sx"], "Entrambe": ["sx", "dx"]}[m]

    def cambio_modo(self):
        for c in (self.card_sx, self.card_dx):
            c.pack_forget()
        for l in self.lati():
            (self.card_sx if l == "sx" else self.card_dx).pack(fill="x", pady=(0, 10))
        self.disegna()

    def _tela_cambiata(self):
        self.colore.configure(state="normal" if self.sw_tela.get() else "disabled")
        self.disegna()

    def carica(self, p):
        try:
            img = apri_immagine(p)
        except Exception as e:
            self.app.stato(f"Impossibile aprire {os.path.basename(p)}: {e}", errore=True)
            return
        self.img, self.path, self._cache = img, p, None
        self.card_sx.imposta_immagine(img.width, 20)
        self.card_dx.imposta_immagine(img.width, 20)
        self.app.stato(f"{os.path.basename(p)}  —  {img.width} × {img.height} px")
        self.disegna()

    # ---------- anteprima ----------
    def disegna(self):
        c = self.canvas
        c.delete("all")
        W, H = c.winfo_width(), c.winfo_height()
        if W < 20 or H < 20:
            return
        if not self.img:
            self._vuoto(W, H)
            self._aggiorna_bottone()
            return
        k = min(W / self.img.width, H / self.img.height)
        pw, ph = max(1, int(self.img.width * k)), max(1, int(self.img.height * k))
        if not self._cache or self._cache[:2] != (pw, ph):
            base = self.img.convert("RGB").resize((pw, ph), Image.LANCZOS)
            scura = ImageEnhance.Brightness(base).enhance(0.28)
            self._cache = (pw, ph, base, scura)
        _, _, base, scura = self._cache
        ox, oy = (W - pw) // 2, (H - ph) // 2
        self._geo = (ox, oy, pw, ph, k)

        lati = self.lati()
        tenute = []
        if "sx" in lati:
            tenute.append((0, self.card_sx.px))
        if "dx" in lati:
            tenute.append((self.img.width - self.card_dx.px, self.img.width))
        comp = scura.copy()
        for x0, x1 in tenute:
            a, b = int(x0 * k), int(x1 * k)
            comp.paste(base.crop((a, 0, b, ph)), (a, 0))
        self._tk = ImageTk.PhotoImage(comp)
        c.create_image(ox, oy, image=self._tk, anchor="nw")

        if "sx" in lati:
            self._cornice(ox, oy, ph, 0, self.card_sx.px * k, SKY, SKY_INK,
                          self.card_sx, maniglia_x=ox + self.card_sx.px * k)
        if "dx" in lati:
            x0 = (self.img.width - self.card_dx.px) * k
            self._cornice(ox, oy, ph, x0, pw, HONEY, HONEY_INK, self.card_dx,
                          maniglia_x=ox + x0)
        for card in (self.card_sx, self.card_dx):
            card.aggiorna_altezza(self.img.height)
        self._aggiorna_bottone()

    def _cornice(self, ox, oy, ph, x0, x1, col, ink, card, maniglia_x):
        c = self.canvas
        c.create_rectangle(ox + x0 + 1, oy + 1, ox + x1 - 1, oy + ph - 1, outline=col, width=2)
        # maniglia da trascinare sul bordo interno
        my = oy + ph / 2
        c.create_line(maniglia_x, oy, maniglia_x, oy + ph, fill=col, width=3)
        c.create_oval(maniglia_x - 9, my - 22, maniglia_x + 9, my + 22, fill=col, outline="")
        for d in (-6, 0, 6):
            c.create_line(maniglia_x - 3, my + d, maniglia_x + 3, my + d, fill=ink, width=2)
        # etichetta con la misura
        perc = card.px * 100 / self.img.width
        testo = f"{card.px} px · {perc:.0f}%"
        tx = (ox + x0 + ox + x1) / 2
        t = c.create_text(tx, oy + 18, text=testo, fill=ink, font=("Segoe UI Variable Text", 10, "bold"))
        bx = c.bbox(t)
        r = c.create_rectangle(bx[0] - 8, bx[1] - 3, bx[2] + 8, bx[3] + 3, fill=col, outline="")
        c.tag_raise(t, r)

    def _vuoto(self, W, H):
        c = self.canvas
        m = 30
        c.create_rectangle(m, m, W - m, H - m, outline=LINE, width=2, dash=(8, 6))
        c.create_text(W / 2, H / 2 - 14, text="Trascina qui un'immagine" if DND else
                      "Clicca per scegliere un'immagine", fill=TEXT,
                      font=("Segoe UI Variable Display", 18, "bold"))
        c.create_text(W / 2, H / 2 + 18, text="oppure clicca per sceglierla dal computer"
                      if DND else "PNG, JPG o WEBP", fill=MUTED,
                      font=("Segoe UI Variable Text", 11))

    def _aggiorna_bottone(self):
        if not self.img:
            self.btn_salva.configure(text="Apri un'immagine per iniziare", state="disabled",
                                     fg_color=PANEL_2, text_color_disabled=MUTED)
            return
        n = len(self.lati()) * (2 if self.sw_tela.get() else 1)
        self.btn_salva.configure(text="Salva il taglio" if n == 1 else f"Salva {n} file",
                                 state="normal", fg_color=HONEY)

    # ---------- trascinamento dei bordi ----------
    def _maniglie(self):
        if not self.img or not self._geo:
            return {}
        ox, _, _, _, k = self._geo
        m = {}
        if "sx" in self.lati():
            m["sx"] = ox + self.card_sx.px * k
        if "dx" in self.lati():
            m["dx"] = ox + (self.img.width - self.card_dx.px) * k
        return m

    def _vicina(self, x):
        m = self._maniglie()
        if not m:
            return None
        lato, mx = min(m.items(), key=lambda kv: abs(kv[1] - x))
        return lato if abs(mx - x) <= 14 else None

    def _cursore(self, e):
        if not self.img:
            self.canvas.configure(cursor="hand2")
        else:
            self.canvas.configure(cursor="sb_h_double_arrow" if self._vicina(e.x) else "")

    def _premi(self, e):
        if not self.img:
            self.app.scegli_file(self.carica)
            return
        self._trascino = self._vicina(e.x)

    def _trascina(self, e):
        if not self._trascino:
            return
        ox, _, _, _, k = self._geo
        x_img = (e.x - ox) / k
        if self._trascino == "sx":
            self.card_sx.set_px(round(x_img))
        else:
            self.card_dx.set_px(round(self.img.width - x_img))

    # ---------- salvataggio ----------
    def salva(self):
        if not self.img:
            return
        cartella = RECENTI
        os.makedirs(cartella, exist_ok=True)
        nome = os.path.splitext(os.path.basename(self.path))[0]
        salvati = []
        for l in self.lati():
            card = self.card_sx if l == "sx" else self.card_dx
            w = card.px
            box = (0, 0, w, self.img.height) if l == "sx" else \
                (self.img.width - w, 0, self.img.width, self.img.height)
            pezzo = self.img.crop(box)  # taglio puro, nessun ricampionamento
            parola = "sinistra" if l == "sx" else "destra"
            perc = round(w * 100 / self.img.width)
            out = nome_libero(os.path.join(cartella, f"{nome}_{parola}_{perc}pct.png"))
            salva_png(pezzo, out, self.img)
            salvati.append(out)
            if self.sw_tela.get():
                rgb = VUOTO[self.colore.get()]
                if rgb is None:
                    tela, pz = Image.new("RGBA", self.img.size, (0, 0, 0, 0)), pezzo.convert("RGBA")
                else:
                    tela, pz = Image.new("RGB", self.img.size, rgb), pezzo.convert("RGB")
                # destra tenuta -> va a sinistra e si continua verso destra (e viceversa)
                tela.paste(pz, (0 if l == "dx" else self.img.width - w, 0))
                out2 = nome_libero(os.path.join(cartella, f"{nome}_tela_{parola}_{perc}pct.png"))
                salva_png(tela, out2, self.img)
                salvati.append(out2)
        self.app.stato(f"Salvati {len(salvati)} file: " +
                       ", ".join(os.path.basename(s) for s in salvati), cartella=cartella)


# =====================================================================
class Slot(ctk.CTkFrame):
    def __init__(self, master, app, titolo, colore, on_change):
        super().__init__(master, fg_color=PANEL, corner_radius=12)
        self.app, self.colore, self.on_change = app, colore, on_change
        self.img = self.path = None
        self._tk = None
        testa = ctk.CTkFrame(self, fg_color="transparent")
        testa.pack(fill="x", padx=14, pady=(12, 0))
        ctk.CTkFrame(testa, width=10, height=10, corner_radius=5,
                     fg_color=colore).pack(side="left", padx=(0, 8))
        ctk.CTkLabel(testa, text=titolo, font=font(14, "bold"), text_color=TEXT).pack(side="left")
        self.lbl = ctk.CTkLabel(testa, text="", font=font(12), text_color=MUTED)
        self.lbl.pack(side="right")
        self.canvas = tk.Canvas(self, bg=PANEL, highlightthickness=0, height=170, cursor="hand2")
        self.canvas.pack(fill="both", expand=True, padx=12, pady=12)
        self.canvas.bind("<Configure>", lambda e: self.disegna())
        self.canvas.bind("<Button-1>", lambda e: app.scegli_file(self.carica))
        app.abilita_drop(self.canvas, self.carica)

    def carica(self, p):
        try:
            self.img, self.path = apri_immagine(p), p
        except Exception as e:
            self.app.stato(f"Impossibile aprire {os.path.basename(p)}: {e}", errore=True)
            return
        self.lbl.configure(text=f"{self.img.width} × {self.img.height} px")
        self.disegna()
        self.on_change()

    def disegna(self):
        c = self.canvas
        c.delete("all")
        W, H = c.winfo_width(), c.winfo_height()
        if W < 20 or H < 20:
            return
        if not self.img:
            c.create_rectangle(4, 4, W - 4, H - 4, outline=LINE, width=2, dash=(8, 6))
            c.create_text(W / 2, H / 2, text="Trascina qui o clicca per scegliere",
                          fill=MUTED, font=("Segoe UI Variable Text", 11))
            return
        k = min(W / self.img.width, H / self.img.height)
        prev = self.img.convert("RGB").resize((max(1, int(self.img.width * k)),
                                               max(1, int(self.img.height * k))), Image.LANCZOS)
        self._tk = ImageTk.PhotoImage(prev)
        c.create_image(W / 2, H / 2, image=self._tk)


class VistaUnisci(ctk.CTkFrame):
    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self._tk = None
        self.grid_columnconfigure((0, 1), weight=1)
        self.grid_rowconfigure(1, weight=1)

        self.a = Slot(self, app, "Vecchia, va a sinistra", SKY, self.disegna)
        self.b = Slot(self, app, "Nuova, va a destra", HONEY, self.disegna)
        self.a.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        self.b.grid(row=0, column=1, sticky="nsew", padx=(7, 0))

        ris = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=12)
        ris.grid(row=1, column=0, columnspan=2, sticky="nsew", pady=(14, 0))
        self.canvas = tk.Canvas(ris, bg=PANEL, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, padx=12, pady=12)
        self.canvas.bind("<Configure>", lambda e: self.disegna())

        barra = ctk.CTkFrame(self, fg_color="transparent")
        barra.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(14, 0))
        ctk.CTkLabel(barra, text="Striscia ripetuta da togliere dalla nuova",
                     font=font(13), text_color=TEXT).pack(side="left")
        self.sov = ctk.CTkSlider(barra, from_=0, to=60, number_of_steps=120, width=260,
                                 progress_color=HONEY, button_color=HONEY,
                                 button_hover_color=HONEY_HOVER, fg_color=LINE,
                                 command=lambda v: self._slider(v))
        self.sov.set(20)
        self.sov.pack(side="left", padx=12)
        self.e_sov = ctk.CTkEntry(barra, width=64, height=30, justify="right", font=font(13),
                                  fg_color=BG, border_color=LINE, text_color=TEXT)
        self.e_sov.pack(side="left")
        self.e_sov.insert(0, "20.0")
        self.e_sov.bind("<Return>", lambda e: self._entry())
        self.e_sov.bind("<FocusOut>", lambda e: self._entry())
        ctk.CTkLabel(barra, text="%", font=font(12), text_color=MUTED).pack(side="left", padx=6)
        self.btn = ctk.CTkButton(barra, text="Unisci e salva", height=42, width=200,
                                 corner_radius=10, font=font(15, "bold"), fg_color=HONEY,
                                 hover_color=HONEY_HOVER, text_color=HONEY_INK,
                                 text_color_disabled="#6B5A33", state="disabled",
                                 command=self.salva)
        self.btn.pack(side="right")

    def _slider(self, v):
        self.e_sov.delete(0, "end")
        self.e_sov.insert(0, f"{float(v):.1f}")
        self.disegna()

    def _entry(self):
        try:
            v = max(0.0, min(90.0, float(self.e_sov.get().replace(",", "."))))
        except ValueError:
            v = self.sov.get()
        self.sov.set(v)
        self._slider(v)

    def unita(self):
        a, b = self.a.img, self.b.img
        if b.height != a.height:  # porta la nuova alla stessa altezza
            b = b.resize((round(b.width * a.height / b.height), a.height), Image.LANCZOS)
        taglio = round(b.width * self.sov.get() / 100)
        b = b.crop((taglio, 0, b.width, b.height))
        modo = "RGBA" if "A" in (a.mode + b.mode) else "RGB"
        out = Image.new(modo, (a.width + b.width, a.height))
        out.paste(a.convert(modo), (0, 0))
        out.paste(b.convert(modo), (a.width, 0))
        return out

    def disegna(self):
        c = self.canvas
        c.delete("all")
        W, H = c.winfo_width(), c.winfo_height()
        pronto = self.a.img is not None and self.b.img is not None
        self.btn.configure(state="normal" if pronto else "disabled")
        if W < 20 or H < 20:
            return
        if not pronto:
            c.create_text(W / 2, H / 2, text="Qui vedrai il risultato unito",
                          fill=MUTED, font=("Segoe UI Variable Text", 12))
            return
        a = self.a.img
        b_h = a.height
        b_w = round(self.b.img.width * a.height / self.b.img.height)
        tot_w = a.width + b_w - round(b_w * self.sov.get() / 100)
        k = min(W / tot_w, H / b_h)
        pa = a.convert("RGB").resize((max(1, int(a.width * k)), max(1, int(b_h * k))), Image.LANCZOS)
        bb = self.b.img.convert("RGB").resize((max(1, int(b_w * k)), max(1, int(b_h * k))),
                                              Image.LANCZOS)
        bb = bb.crop((int(round(b_w * self.sov.get() / 100) * k), 0, bb.width, bb.height))
        prev = Image.new("RGB", (pa.width + bb.width, pa.height))
        prev.paste(pa, (0, 0))
        prev.paste(bb, (pa.width, 0))
        self._tk = ImageTk.PhotoImage(prev)
        ox, oy = (W - prev.width) / 2, (H - prev.height) / 2
        c.create_image(ox, oy, image=self._tk, anchor="nw")
        # segno della giunta, per controllare a occhio che combaci
        jx = ox + pa.width
        c.create_line(jx, oy - 6, jx, oy + 6, fill=HONEY, width=2)
        c.create_line(jx, oy + prev.height - 6, jx, oy + prev.height + 6, fill=HONEY, width=2)
        if self.b.img.height != a.height:
            c.create_text(W / 2, H - 10, fill=MUTED, font=("Segoe UI Variable Text", 10),
                          text="La nuova ha un'altezza diversa: verrà riscalata per combaciare.")

    def salva(self):
        out = self.unita()
        nome = os.path.splitext(os.path.basename(self.a.path))[0]
        cartella = RECENTI
        os.makedirs(cartella, exist_ok=True)
        dest = nome_libero(os.path.join(cartella, f"{nome}_unita.png"))
        salva_png(out, dest, self.a.img)
        self.app.stato(f"Salvato {os.path.basename(dest)}  —  {out.width} × {out.height} px",
                       cartella=cartella)


# =====================================================================
class App(Base):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title("Taglia Immagini")
        self.geometry("1280x760")
        self.minsize(1040, 620)
        self.configure(fg_color=BG)
        self._cartella = None
        if os.path.exists(LOGO):
            try:
                self.iconbitmap(LOGO)
            except tk.TclError:
                pass

        testa = ctk.CTkFrame(self, fg_color="transparent")
        testa.pack(fill="x", padx=22, pady=(16, 12))
        ctk.CTkLabel(testa, text="Taglia Immagini", font=font(24, "bold", display=True),
                     text_color=TEXT).pack(side="left")
        self.schede = ctk.CTkSegmentedButton(
            testa, values=["Taglia", "Unisci"], command=self.mostra, font=font(13, "bold"),
            height=34, width=220, fg_color=PANEL, unselected_color=PANEL,
            unselected_hover_color=PANEL_2, selected_color=LINE, selected_hover_color=LINE,
            text_color=TEXT)
        self.schede.pack(side="left", padx=24)
        self.btn_apri = ctk.CTkButton(testa, text="Apri immagine", height=34, corner_radius=8,
                                      font=font(13, "bold"), fg_color=PANEL_2, hover_color=LINE,
                                      text_color=TEXT, border_width=1, border_color=LINE,
                                      command=lambda: self.scegli_file(self.taglia.carica))
        self.btn_apri.pack(side="right")
        self.btn_salvate = ctk.CTkButton(testa, text="Immagini salvate", height=34,
                                         corner_radius=8, font=font(13), fg_color="transparent",
                                         hover_color=PANEL_2, text_color=MUTED,
                                         command=lambda: os.startfile(SALVATE))
        self.btn_salvate.pack(side="right", padx=(0, 10))

        corpo = ctk.CTkFrame(self, fg_color="transparent")
        corpo.pack(fill="both", expand=True, padx=22)
        self.taglia = VistaTaglia(corpo, self)
        self.unisci = VistaUnisci(corpo, self)

        piede = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=0, height=40)
        piede.pack(fill="x", pady=(14, 0))
        self.lbl_stato = ctk.CTkLabel(piede, text="Nessuna immagine aperta", font=font(12),
                                      text_color=MUTED, anchor="w")
        self.lbl_stato.pack(side="left", fill="x", expand=True, padx=22, pady=8)
        self.btn_cartella = ctk.CTkButton(piede, text="Apri cartella", height=26, width=110,
                                          corner_radius=6, font=font(12), fg_color=PANEL_2,
                                          hover_color=LINE, text_color=TEXT,
                                          command=lambda: os.startfile(self._cartella))

        self.schede.set("Taglia")
        self.mostra("Taglia")
        spostati = riordina_salvate()
        if spostati:
            self.stato(f"{spostati} file più vecchi di {GIORNI_RECENTI} giorni spostati in Archivio.")

    def mostra(self, quale):
        self.taglia.pack_forget()
        self.unisci.pack_forget()
        (self.taglia if quale == "Taglia" else self.unisci).pack(fill="both", expand=True)
        self.btn_salvate.pack_forget()
        if quale == "Taglia":
            self.btn_apri.pack(side="right")
        else:
            self.btn_apri.pack_forget()
        self.btn_salvate.pack(side="right", padx=(0, 10))

    def scegli_file(self, callback):
        p = filedialog.askopenfilename(title="Scegli l'immagine", filetypes=TIPI)
        if p:
            callback(p)

    def abilita_drop(self, widget, callback):
        if not DND:
            return
        try:
            widget.drop_target_register(DND_FILES)
            widget.dnd_bind("<<Drop>>", lambda e: callback(self.tk.splitlist(e.data)[0]))
        except Exception:
            pass

    def stato(self, testo, errore=False, cartella=None):
        self.lbl_stato.configure(text=testo, text_color="#F08A7A" if errore else
                                 (TEXT if cartella else MUTED))
        self._cartella = cartella
        if cartella:
            self.btn_cartella.pack(side="right", padx=22)
        else:
            self.btn_cartella.pack_forget()


if __name__ == "__main__":
    try:  # icona propria nella barra delle applicazioni, non quella di Python
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TagliaImmagini.App")
    except Exception:
        pass
    App().mainloop()
