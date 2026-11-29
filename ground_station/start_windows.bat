@echo off
chcp 65001 >nul
cd /d "%~dp0\.."
python ground_station\server.py --open
if errorlevel 1 (
  echo.
  echo Не удалось запустить НСУ. Проверьте установку Python и свободные порты 8765/14550.
  pause
)
