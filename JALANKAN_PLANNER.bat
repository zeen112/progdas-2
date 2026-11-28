@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo   Planner Pencahayaan SNI - Windows
echo ============================================
echo.

where py >nul 2>nul
if not errorlevel 1 (
    py -3 run.py %*
    set "APP_EXIT=%ERRORLEVEL%"
    goto selesai
)

where python >nul 2>nul
if not errorlevel 1 (
    python run.py %*
    set "APP_EXIT=%ERRORLEVEL%"
    goto selesai
)

echo Python 3 tidak ditemukan di laptop ini.
echo Pasang Python 3.10 atau lebih baru dari https://www.python.org/downloads/
echo Saat memasang, centang "Add Python to PATH", lalu jalankan file ini lagi.
set "APP_EXIT=1"

:selesai
echo.
if not "%APP_EXIT%"=="0" (
    echo Aplikasi berhenti dengan kode %APP_EXIT%.
    echo Baca pesan di atas untuk mengetahui penyebabnya.
)
echo Tekan tombol apa saja untuk menutup jendela ini.
pause >nul
exit /b %APP_EXIT%
