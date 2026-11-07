@echo off
cd /d "%~dp0"
python -c "import PIL" 2>nul || python -m pip install pillow
python editor_livelli.py %*
if errorlevel 1 pause
