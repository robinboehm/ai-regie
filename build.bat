@echo off
echo ========================================
echo Building main.exe with PyInstaller...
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
echo Kopiere Data und Models Ordner...
echo ========================================
python post_build.py

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo WARNUNG: Post-Build fehlgeschlagen!
    pause
    exit /b %ERRORLEVEL%
)

echo.
echo ========================================
echo Build abgeschlossen!
echo ========================================
echo.
echo Die main.exe befindet sich in: dist\main.exe
echo Data- und Models-Ordner wurden neben die .exe kopiert.
echo.
pause
