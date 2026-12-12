# Kaiman-hub

Strumenti dello studio KAIMAN per costruire i livelli di *Space Exploration* (Godot 4.6).

- **Editor livelli** (`editor_livelli.py`): apre i *pacchetti* (pezzi del gioco esportati dal progetto Godot), sposta gli
  oggetti con le loro collisioni e riporta gli spostamenti nel codice del gioco (`riporta_nel_gioco.py`, con copia di
  sicurezza). Fa anche livelli nuovi con immagini e segnaposto, ed esporta uno zip per Claude.
- **Editor collisioni** (`editor_collisioni.py`): bordi delle collisioni su un'immagine, con contorno automatico, bordi
  morbidi (Catmull-Rom con punti spigolo), aggancio al disegno, lente d'ingrandimento.
- **Taglia Immagini** (`taglia_immagini/`): taglio senza perdita per gli sfondi del gioco. Tiene la parte destra,
  la sinistra o entrambe, e unisce l'immagine vecchia con quella nuova togliendo la striscia ripetuta.
  Si avvia con `Taglia Immagini.bat`.
- **Pacchetti**: `crea_pacchetti_patus.py` lancia il gioco con `tests/pacchetto_livello.tscn` (APPDATA di prova), che
  fotografa ogni pezzo del mondo e salva collisioni e costanti; poi unisce i pezzi in oggetti e li collega al codice.

Avvio: `Editor livelli.bat` / `Editor collisioni.bat` (installano Pillow e numpy se mancano), oppure
`python editor_livelli.py [pacchetto.livelli.json]`. Istruzioni in italiano in `LEGGIMI.txt`.
