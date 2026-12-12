@echo off
cd /d "%~dp0"
python -c "import PIL, customtkinter" 2>nul || python -m pip install pillow customtkinter tkinterdnd2
python taglia_immagini\taglia_immagini.pyw
if errorlevel 1 pause
