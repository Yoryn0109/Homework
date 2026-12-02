@echo off
rem ===================================================================
rem  Two's Complement Calculator - launcher
rem
rem  Double-click this file to start the program.
rem  1) tries "python" and "py" from PATH,
rem  2) then looks in the usual install folders (installed without PATH),
rem  3) only accepts a candidate that can really import tkinter,
rem     so the Microsoft Store stub (exit code 9009) is skipped.
rem ===================================================================
title Two's Complement Calculator
cd /d "%~dp0"

set "PY="

call :probe python
call :probe py

if not defined PY for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do call :probe "%%D\python.exe"
if not defined PY for /d %%D in ("%ProgramFiles%\Python3*") do call :probe "%%D\python.exe"

if defined PY goto :run
goto :nopython

rem ---------------------------------------------------------------
rem  :probe <command or full path>
rem ---------------------------------------------------------------
:probe
if defined PY goto :eof
if "%~1"=="python" goto :probe_run
if "%~1"=="py" goto :probe_run
if not exist "%~1" goto :eof
:probe_run
"%~1" -c "import tkinter" >nul 2>nul
if errorlevel 1 goto :eof
set "PY=%~1"
goto :eof

:run
echo Launching with: %PY%
echo.
"%PY%" "%~dp0main.py"
if errorlevel 1 (
    echo.
    echo The program exited with an error. See the message above.
    pause
)
goto :eof

:nopython
echo.
echo  ==========================================================
echo    Python 3 was not found on this computer
echo  ==========================================================
echo.
echo  The "python" command here is only the Microsoft Store stub,
echo  it opens the Store instead of running Python.
echo.
echo  Install Python first (either way works):
echo    1. https://www.python.org/downloads/
echo       During setup, tick  "Add python.exe to PATH"
echo    2. or run this in a terminal:
echo       winget install -e --id Python.Python.3.12
echo.
echo  Then double-click this file again.
echo.
pause
