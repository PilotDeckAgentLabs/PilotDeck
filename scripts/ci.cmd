@echo off
setlocal
set "PYTHONUTF8=1"
if not defined PILOTDECK_PYTHON set "PILOTDECK_PYTHON=python"
"%PILOTDECK_PYTHON%" -B "%~dp0ci.py" %*
exit /b %errorlevel%
