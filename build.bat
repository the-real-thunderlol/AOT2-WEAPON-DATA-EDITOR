@echo off
setlocal
cd /d "%~dp0"

set VENV=.venv
set PY=%VENV%\Scripts\python.exe

echo Installing/updating PyInstaller and Pillow in the venv...
"%PY%" -m pip install --upgrade pyinstaller pillow

echo Converting icon\icon.png to icon\icon.ico...
"%PY%" -c "from PIL import Image; Image.open('icon/icon.png').save('icon/icon.ico', sizes=[(16,16),(32,32),(48,48),(256,256)])"

echo Building AOT2 Weapon Data Editor...
"%PY%" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onedir ^
    --contents-directory "lib" ^
    --noconsole ^
    --name "AOT2 Weapon Data Editor" ^
    --icon "icon\icon.ico" ^
    --add-data "icon\icon.png;icon" ^
    gui.pyw

echo.
echo Done. App is in dist\AOT2 Weapon Data Editor\ (exe + lib\ folder).
pause
