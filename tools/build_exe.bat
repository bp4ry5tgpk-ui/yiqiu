@echo off
setlocal
cd /d "%~dp0.."
title Build yiqiu.exe

echo ===== build yiqiu.exe =====
echo.

if not exist "python.exe" (
  where python.exe >nul 2>nul
  if errorlevel 1 (
    echo   [!] python not found in PATH
    pause
    exit /b 1
  )
)

echo [1/3] cleaning old build...
if exist "_build" rmdir /s /q "_build"
if exist "dist\exe" rmdir /s /q "dist\exe"

echo [2/3] running PyInstaller (this takes 1-3 minutes)...
python -m PyInstaller --noconfirm --clean --windowed --onedir --name yiqiu ^
  --icon "%CD%\assets\app.ico" ^
  --version-file "%CD%\assets\version_info.txt" ^
  --distpath "dist\exe" --workpath "_build" --specpath "_build" main.py
if errorlevel 1 (
  echo.
  echo   [!] build failed, see errors above
  pause
  exit /b 1
)

echo [3/3] done.
echo Output: dist\exe\yiqiu\yiqiu.exe
echo.
pause
