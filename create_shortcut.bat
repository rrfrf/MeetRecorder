@echo off
REM Create Desktop Shortcut for Meet Recorder
REM Run this after building to create a desktop shortcut

setlocal enabledelayedexpansion

echo Creating desktop shortcut for Meet Recorder...

REM Find the executable (prefer dist\ for PyInstaller build)
set EXE_PATH=""
if exist "dist\MeetRecorder.exe" set EXE_PATH=dist\MeetRecorder.exe
if exist "..\MeetRecorder.exe" set EXE_PATH=..\MeetRecorder.exe

if "%EXE_PATH%"=="" (
    echo ERROR: MeetRecorder.exe not found!
    echo Build first with: build.bat
    pause
    exit /b 1
)

echo Found: %EXE_PATH%

REM Get absolute paths
for %%f in ("%EXE_PATH%") do set EXE_FULL=%%~ff
for %%f in ("%EXE_PATH%") do set EXE_DIR=%%~dpf

echo Creating shortcut...

REM Use OneDrive Desktop path
powershell -Command "$WshShell = New-Object -ComObject WScript.Shell; $Shortcut = $WshShell.CreateShortcut('C:\Users\djibu\OneDrive\Desktop\Meet Recorder.lnk'); $Shortcut.TargetPath = '%EXE_FULL%'; $Shortcut.WorkingDirectory = '%EXE_DIR%'; $Shortcut.IconLocation = '%EXE_FULL%,0'; $Shortcut.Description = 'Google Meet Recorder & Summarizer - Record meetings with AI summaries'; $Shortcut.Save()"

if errorlevel 1 (
    echo ERROR: Failed to create shortcut.
    echo Try running as Administrator, or create manually:
    echo   Right-click %EXE_FULL% -> Send to -> Desktop (create shortcut)
    pause
    exit /b 1
)

echo.
echo SUCCESS! Desktop shortcut created: "Meet Recorder.lnk"
echo You can now launch Meet Recorder from your desktop.
echo.
pause