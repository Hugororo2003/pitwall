@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"
title pitwall

echo.
echo === pitwall ===
echo.

rem --- 1. Python 3.11 o superior (primero el lanzador py, luego python) ---
set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if not errorlevel 1 set "PY=py -3"
if defined PY goto :python_ok
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if not errorlevel 1 set "PY=python"
if defined PY goto :python_ok

echo No se encontro Python 3.11 o superior.
echo Descargalo e instalalo desde https://www.python.org/downloads/
echo Durante la instalacion marca la opcion "Add python.exe to PATH".
echo.
pause
exit /b 1

:python_ok
echo Usando Python: %PY%

rem --- 2. Entorno virtual .venv ---
if exist ".venv\Scripts\python.exe" goto :venv_ok
echo Creando entorno virtual en .venv ...
%PY% -m venv .venv
if errorlevel 1 goto :fail_venv

:venv_ok
set "VPY=.venv\Scripts\python.exe"

rem --- 3. Dependencias de Python (instala o actualiza, en silencio) ---
echo Comprobando dependencias de Python ...
"%VPY%" -m pip install -q --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto :fail_pip

rem --- 4. Panel web compilado (web\dist) ---
if exist "web\dist\index.html" goto :panel_ok
echo El panel web no esta compilado todavia (falta web\dist).
where npm >nul 2>&1
if errorlevel 1 goto :no_npm

echo Instalando dependencias del panel y compilandolo (solo la primera vez) ...
cd /d "%~dp0web"
call npm ci
if errorlevel 1 goto :fail_npm
call npm run build
if errorlevel 1 goto :fail_npm
cd /d "%~dp0"
goto :panel_ok

:fail_npm
cd /d "%~dp0"
echo.
echo Error al compilar el panel web con npm.
echo Revisa los mensajes anteriores o descarga el zip de la release:
echo https://github.com/Hugororo2003/pitwall/releases/latest
echo.
pause
exit /b 1

:no_npm
echo.
echo AVISO: no se encontro npm (Node.js), asi que no se puede compilar el panel.
echo Opcion 1: instala Node.js desde https://nodejs.org/ y vuelve a ejecutar este archivo.
echo Opcion 2: descarga el zip de la ultima release, descomprimelo en esta carpeta
echo          y comprueba que exista web\dist\index.html.
echo         https://github.com/Hugororo2003/pitwall/releases/latest
echo.

:panel_ok
rem --- 5. Abrir el navegador cuando el servidor ya este arrancando ---
echo Abriendo http://127.0.0.1:8000 en el navegador ...
start "" /min cmd /c "ping -n 4 127.0.0.1 >nul & start "" "http://127.0.0.1:8000""

rem --- 6. Servidor en primer plano (Ctrl+C para parar) ---
echo Servidor en http://127.0.0.1:8000 (Ctrl+C para parar)
echo.
"%VPY%" -m backend.server
echo.
echo El servidor se ha detenido.
pause
exit /b 0

:fail_venv
echo.
echo No se pudo crear el entorno virtual .venv.
echo Comprueba que Python este bien instalado y vuelve a intentarlo.
echo.
pause
exit /b 1

:fail_pip
echo.
echo No se pudieron instalar las dependencias de Python (requirements.txt).
echo Comprueba tu conexion a internet y vuelve a intentarlo.
echo.
pause
exit /b 1
