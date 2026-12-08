@echo off
setlocal
cd /d "%~dp0"
title YiQiu debug launcher

echo ===== YiQiu debug launcher =====
echo.

echo [1] python location:
where python.exe
where pythonw.exe
echo.

echo [2] python version and PySide6:
python -c "import sys; print('python', sys.version.split()[0]); print('exe', sys.executable)"
python -c "import PySide6; print('PySide6', PySide6.__version__)"
if errorlevel 1 (
  echo.
  echo   [!] PySide6 missing. Fix:  python -m pip install PySide6
  echo.
  pause
  exit /b 1
)
echo.

set "ENTRY="
for %%F in ("%~dp0*.py") do if not defined ENTRY set "ENTRY=%%~fF"
echo [3] entry: %ENTRY%
echo.

echo [4] starting app in console mode ^(errors show below^)...
python "%ENTRY%"
echo.
echo ===== app exited, code %errorlevel% =====
echo.
echo ---- logs ----
type *.log 2>nul
echo.
pause
