@echo off
setlocal
"%LOCALAPPDATA%\SiriusRobot\d435i-recorder-2591\Scripts\python.exe" "%~dp0record_d435i.py" %*
exit /b %errorlevel%
