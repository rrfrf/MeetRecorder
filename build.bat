@echo off
REM ==========================================
REM Meet Recorder Build Script
REM Builds a standalone Windows executable using PyInstaller
REM Creates MeetRecorder.exe in root folder
REM ==========================================

setlocal enabledelayedexpansion

echo ==========================================
echo Meet Recorder Build Script
echo ==========================================
echo.

REM Check if we're in the right directory
if not exist "main.py" (
    echo ERROR: main.py not found. Run this script from the meet_recorder directory.
    pause
    exit /b 1
)

REM Check for Python
python --version >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found in PATH
    echo Please install Python 3.10+ from https://python.org
    pause
    exit /b 1
)

echo [1/8] Checking Python version...
python -c "import sys; print(f'Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}')"

echo [2/8] Installing/updating build dependencies...
pip install --upgrade pip setuptools wheel pyinstaller >nul 2>&1
if errorlevel 1 (
    echo WARNING: Could not upgrade pip/setuptools/pyinstaller
)

echo [3/8] Installing project dependencies...
pip install -r requirements.txt --quiet
if errorlevel 1 (
    echo ERROR: Failed to install requirements
    pause
    exit /b 1
)

echo [4/8] Checking ffmpeg...
where ffmpeg >nul 2>&1
if errorlevel 1 (
    echo WARNING: ffmpeg not found in PATH.
    echo The executable will require ffmpeg installed on target machine.
    echo You can install with: winget install --id Gyan.FFmpeg -e
    echo.
    echo Checking for bundled ffmpeg in assets\ffmpeg...
    if exist "assets\ffmpeg\ffmpeg.exe" (
        echo Found bundled ffmpeg at assets\ffmpeg\ffmpeg.exe
    ) else (
        echo No bundled ffmpeg found. Consider adding ffmpeg.exe to assets\ffmpeg\ for offline builds.
    )
) else (
    echo ffmpeg found:
    ffmpeg -version 2>&1 | findstr /R /C:"^ffmpeg version"
)

echo [5/8] Checking for icon...
if exist "assets\icon.ico" (
    echo Icon found: assets\icon.ico
) else (
    echo WARNING: Icon not found at assets\icon.ico
)

echo [6/8] Cleaning previous builds...
if exist "build" rmdir /s /q "build" >nul 2>&1
if exist "dist" rmdir /s /q "dist" >nul 2>&1
if exist "*.spec.bak" del "*.spec.bak" >nul 2>&1

echo [7/8] Building executable with PyInstaller...
echo This may take a few minutes...
echo.

REM Run PyInstaller with the spec file
pyinstaller meet_recorder.spec --clean --noconfirm
if errorlevel 1 (
    echo.
    echo ERROR: PyInstaller build failed
    echo Check the output above for details
    pause
    exit /b 1
)

echo.
echo [8/8] Verifying build...
if exist "dist\MeetRecorder.exe" (
    echo Build successful!
    echo.
    echo Executable: dist\MeetRecorder.exe
    echo Size:
    for %%f in (dist\MeetRecorder.exe) do echo %%~zf bytes
) else (
    echo ERROR: Executable not found in dist\
    pause
    exit /b 1
)

echo.
echo Copying to root folder...
if exist "..\MeetRecorder.exe" del "..\MeetRecorder.exe"
copy "dist\MeetRecorder.exe" "..\MeetRecorder.exe" >nul
if errorlevel 1 (
    echo WARNING: Could not copy to root folder
) else (
    echo Copied to ..\MeetRecorder.exe
)

echo.
echo Creating desktop shortcut...
powershell -Command ^
    "$WshShell = New-Object -ComObject WScript.Shell; ^
    $Shortcut = $WshShell.CreateShortcut('%USERPROFILE%\Desktop\Meet Recorder.lnk'); ^
    $Shortcut.TargetPath = '%CD%\..\MeetRecorder.exe'; ^
    $Shortcut.WorkingDirectory = '%CD%\..'; ^
    $Shortcut.IconLocation = '%CD%\..\MeetRecorder.exe,0'; ^
    $Shortcut.Description = 'Google Meet Recorder & Summarizer'; ^
    $Shortcut.Save()" 2>nul

if errorlevel 1 (
    echo WARNING: Could not create desktop shortcut automatically.
    echo You can create it manually: Right-click MeetRecorder.exe -> Send to -> Desktop (create shortcut)
) else (
    echo Desktop shortcut created: Meet Recorder.lnk
)

echo.
echo ==========================================
echo BUILD COMPLETE!
echo ==========================================
echo.
echo Executable: ..\MeetRecorder.exe
echo Desktop shortcut: Meet Recorder.lnk
echo To distribute: copy the entire dist\MeetRecorder folder
echo ==========================================
echo.

pause