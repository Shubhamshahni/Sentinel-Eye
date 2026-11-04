@echo off
rem ============================================================================
rem   Sentinel Eye (P-Senti) - Windows System Launcher
rem   Final Year Major Project Demonstration Suite | Milestone v1.0
rem ============================================================================
setlocal enabledelayedexpansion

cd /d "%~dp0"

echo [Sentinel Eye] Initializing demonstration environment...

if exist ".venv\Scripts\python.exe" (
    echo [Sentinel Eye] Using active virtual environment: .venv\Scripts\python.exe
    ".venv\Scripts\python.exe" run_demo.py %*
) else (
    echo [Sentinel Eye] Virtual environment not found at .venv. Falling back to system python...
    python run_demo.py %*
)

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [Sentinel Eye] System launcher exited with error code %ERRORLEVEL%.
    pause
)
