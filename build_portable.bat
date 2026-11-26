@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "result=1"
pushd "%~dp0" || goto :finish
call :build
set "result=%errorlevel%"
popd

:finish
if not "%result%"=="0" echo Portable build failed. 1>&2
if not defined CI pause
exit /b %result%

:build
set "build_python=.venv\Scripts\python.exe"
set "app_name=chatgpt-to-ob-canvas"
if not exist "%build_python%" (
    echo Missing .venv\Scripts\python.exe. Create the project virtual environment first. 1>&2
    exit /b 1
)
"%build_python%" -c "import sys, sysconfig; sys.exit(0 if sys.platform == 'win32' and sysconfig.get_platform() == 'win-amd64' else 'A Windows x64 Python interpreter is required.')" || exit /b 1
"%build_python%" -m PyInstaller --version >nul 2>&1 || (
    echo PyInstaller is unavailable. Run .venv\Scripts\python.exe -m pip install -r requirements-build.txt 1>&2
    exit /b 1
)

set "PYINSTALLER_CONFIG_DIR=%CD%\build\portable\cache"
"%build_python%" -m PyInstaller --onedir --console --noconfirm --clean ^
    --name "%app_name%" --paths src ^
    --specpath build\portable --workpath build\portable\work --distpath dist ^
    portable_entry.py || exit /b 1
copy /b /y README.md "dist\%app_name%\README.md" >nul || exit /b 1
"%build_python%" -m zipfile -c "build\portable\%app_name%-x64.zip" "dist\%app_name%" || exit /b 1
move /y "build\portable\%app_name%-x64.zip" "dist\%app_name%-x64.zip" >nul || exit /b 1
echo Created dist\%app_name%-x64.zip
exit /b 0
