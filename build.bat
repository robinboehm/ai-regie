@echo off
cls

echo ========================================
echo Building AI-Regie.exe
echo ========================================

pyinstaller build.spec

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo FEHLER: PyInstaller Build fehlgeschlagen!
    pause
    exit /b %ERRORLEVEL%
)

echo.
echo ========================================
echo Kopiere Data und Models...
echo ========================================

python post_build.py

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo FEHLER beim Post-Build!
    pause
    exit /b %ERRORLEVEL%
)

echo.
echo ========================================
echo BUILD ERFOLGREICH
echo ========================================
echo.
echo Ausgabe:
echo dist\AI-Regie\
echo.
pause
