@echo off
cd /d "%~dp0"
py -3.12 -m venv .venv || goto err
call .venv\Scripts\activate.bat
python -m pip install pywebview winotify pyinstaller || goto err
pyinstaller --noconfirm --clean --onefile --windowed --name Avtosteklo40 --icon icon.ico --add-data "ui;ui" --add-data "schema.sql;." app.py || goto err
echo OK: dist\Avtosteklo40.exe
pause
exit /b 0
:err
echo BUILD FAILED
pause
exit /b 1
