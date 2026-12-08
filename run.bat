@echo off
setlocal
cd /d "%~dp0"
title Interview Copilot

rem --- "run.bat stop": quit the copy running in the background --------------
if /i "%~1"=="stop" (
  if exist ".venv\Scripts\python.exe" (".venv\Scripts\python.exe" -m app.server --stop) else (echo Interview Copilot isn't set up yet.)
  exit /b
)

rem --- find Python -----------------------------------------------------------
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (where python >nul 2>nul && set "PY=python")
if not defined PY (
  echo.
  echo  Python was not found. Install Python 3.12 from https://www.python.org/downloads/
  echo  and tick "Add python.exe to PATH" during setup. Then run this file again.
  echo.
  pause
  exit /b 1
)

rem --- first run: create a private environment and install packages ---------
if not exist ".venv\Scripts\python.exe" (
  echo Setting up for the first time. This takes a minute or two...
  %PY% -m venv .venv || goto :fail
)
rem installed.flag is a copy of the requirements last installed, so an update installs what it adds
fc /b requirements.txt ".venv\installed.flag" >nul 2>nul || (
  echo Installing what this version needs. This takes a minute or two, please keep this window open...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip -q
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt -q || goto :fail
  copy /y requirements.txt ".venv\installed.flag" >nul
)

if not exist ".env" copy ".env.example" ".env" >nul

rem --- start the app in the background (your browser opens automatically) ----
rem It keeps running after this window closes. Quit it in the app's Settings, or with: run.bat stop
".venv\Scripts\python.exe" -m app.server --background || (pause & exit /b 1)
exit /b 0

:fail
echo.
echo  Setup failed. Scroll up for the error. If it mentions PyAudioWPatch,
echo  install Python 3.12 (64-bit) and delete the .venv folder, then try again.
echo.
pause
exit /b 1
