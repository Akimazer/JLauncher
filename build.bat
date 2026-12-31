@echo off
rem Сборка JLauncher.exe (onefile, без консоли)
cd /d %~dp0
py -m PyInstaller --noconfirm --onefile --windowed --name JLauncher ^
  --icon favicon.ico ^
  --add-data "favicon.ico;." ^
  --collect-all customtkinter ^
  --collect-all minecraft_launcher_lib ^
  JLauncher.py
if errorlevel 1 (
  echo ОШИБКА СБОРКИ
  exit /b 1
)
echo Готово: dist\JLauncher.exe
