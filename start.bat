@echo off
setlocal
cd /d "%~dp0"

set "LOG=%~dp0launcher.log"
>>"%LOG%" echo [launcher] start in %CD%

set "ENTRY="
for %%F in ("%~dp0*.py") do if not defined ENTRY set "ENTRY=%%~fF"
if not defined ENTRY goto noentry

set "PYW="
for /f "delims=" %%P in ('where pythonw.exe 2^>nul') do if not defined PYW set "PYW=%%~fP"
if not defined PYW goto nopython

>>"%LOG%" echo [launcher] pythonw=%PYW% entry=%ENTRY%
start "" "%PYW%" "%ENTRY%"
exit /b 0

:nopython
>>"%LOG%" echo [launcher] pythonw NOT FOUND
echo.
echo   [!] pythonw.exe not found in PATH
echo       Install Python 3 + PySide6, or run the debug launcher.
echo.
pause
exit /b 1

:noentry
>>"%LOG%" echo [launcher] no py entry found
echo   [!] Cannot find the app entry (.py) in this folder.
pause
exit /b 1
