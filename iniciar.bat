@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"
title pitwall
set "URL=http://127.0.0.1:8000"
set "RELEASES=https://github.com/Hugororo2003/pitwall/releases/latest"

echo.
echo === pitwall ===
echo.

rem --- 00. Comprobar que no se ejecuta desde dentro del zip ---
rem Al abrirlo desde el zip, Windows lo copia a una carpeta temporal "...\algo.zip\..."
rem que se borra sola: o falta backend\, o la ruta contiene ".zip\".
set "HERE=%~dp0"
if /i not "%HERE:.zip\=%"=="%HERE%" goto :from_zip
if exist "%~dp0backend\" goto :backend_ok
:from_zip
echo Parece que has abierto iniciar.bat desde dentro del zip, o falta la carpeta "backend".
echo Primero extrae el zip: clic derecho sobre el archivo .zip ^> "Extraer todo" ^> "Extraer".
echo Luego abre la carpeta extraida y haz doble clic en iniciar.bat.
echo Guia paso a paso: https://pitwall-f1-es.vercel.app/instalar.html
echo.
pause
exit /b 1

:backend_ok
rem --- 0. Si pitwall ya esta funcionando, solo abrimos el navegador ---
call :probe
if not errorlevel 1 goto :already_running
rem Puerto 8000 ocupado por otro programa
netstat -ano | findstr /R /C:":8000 .*LISTENING" >nul 2>&1
if not errorlevel 1 goto :port_busy

rem --- 1. Python 3.11 o superior (primero el lanzador py, luego python) ---
set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if not errorlevel 1 set "PY=py -3"
if defined PY goto :python_ok
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if not errorlevel 1 set "PY=python"
if defined PY goto :python_ok

echo No se ha encontrado Python 3.11 o superior en este equipo.
echo.
echo Consejo: el instalador de Windows no necesita Python. Descargalo aqui:
echo https://github.com/Hugororo2003/pitwall/releases/latest/download/pitwall-setup.exe
echo.
where winget >nul 2>&1
if errorlevel 1 goto :python_manual
echo Puedo instalarlo ahora mismo con winget (el instalador oficial de Windows).
choice /c SN /n /m "Quieres instalar Python 3.12? [S/N] "
if errorlevel 2 goto :python_manual
echo.
echo Instalando Python 3.12 (puede pedirte permiso) ...
winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
if errorlevel 1 goto :python_manual
echo.
echo Python se ha instalado correctamente.
echo CIERRA esta ventana y vuelve a hacer doble clic en iniciar.bat
echo (hace falta reabrirla para que Windows reconozca Python).
echo.
pause
exit /b 0

:python_manual
echo.
echo Instala Python 3.11 o superior desde https://www.python.org/downloads/
echo Durante la instalacion marca la casilla "Add python.exe to PATH".
echo Despues vuelve a hacer doble clic en iniciar.bat.
echo Guia paso a paso: https://pitwall-f1-es.vercel.app/instalar.html
echo.
pause
exit /b 1

:python_ok
echo Python encontrado: %PY%

rem --- 2. Entorno virtual .venv (se recrea si esta roto o se movio de sitio) ---
set "VPY=.venv\Scripts\python.exe"
if exist "%VPY%" "%VPY%" -c "import sys" >nul 2>&1
if exist "%VPY%" if not errorlevel 1 goto :venv_ok
if exist ".venv" rmdir /s /q ".venv" >nul 2>&1
echo Creando el entorno virtual (solo la primera vez) ...
%PY% -m venv .venv
if errorlevel 1 goto :fail_venv

:venv_ok
rem --- 3. Dependencias: solo se reinstalan si requirements.txt ha cambiado ---
if exist ".venv\requirements.instalado.txt" fc /b requirements.txt ".venv\requirements.instalado.txt" >nul 2>&1
if exist ".venv\requirements.instalado.txt" if not errorlevel 1 goto :deps_ok
echo Instalando dependencias de Python. Tarda un par de minutos la primera vez ...
"%VPY%" -m pip install --disable-pip-version-check --progress-bar off -r requirements.txt
if errorlevel 1 goto :fail_pip
copy /y requirements.txt ".venv\requirements.instalado.txt" >nul

:deps_ok
rem --- 4. Panel web compilado (web\dist) ---
if exist "web\dist\app.html" goto :panel_ok
echo El panel web no esta compilado todavia (falta web\dist).
where npm >nul 2>&1
if errorlevel 1 goto :no_npm
echo Compilando el panel con Node.js (solo la primera vez) ...
pushd "%~dp0web"
call npm ci
if errorlevel 1 goto :fail_npm
call npm run build
if errorlevel 1 goto :fail_npm
popd
if exist "web\dist\app.html" goto :panel_ok

:no_npm
echo.
echo No se puede compilar el panel: falta Node.js (o no se ha generado web\dist).
echo Lo mas facil: descarga el zip de la ultima version, que ya lo trae compilado:
echo   %RELEASES%
echo (Si prefieres compilarlo tu, instala Node.js 22 desde https://nodejs.org/)
echo.
pause
exit /b 1

:fail_npm
popd
echo.
echo Error al compilar el panel con npm. Revisa los mensajes anteriores.
echo Alternativa: descarga el zip ya compilado: %RELEASES%
echo.
pause
exit /b 1

:panel_ok
rem --- 5. Abrir el navegador solo cuando el servidor ya responde ---
start "" /min powershell -NoProfile -WindowStyle Hidden -Command "for($i=0;$i -lt 60;$i++){try{Invoke-WebRequest '%URL%/api/state' -UseBasicParsing -TimeoutSec 1 | Out-Null; Start-Process '%URL%'; exit}catch{Start-Sleep -Milliseconds 500}}"

rem --- 6. Servidor en primer plano ---
echo.
echo Arrancando pitwall en %URL%
echo Se abrira el navegador en unos segundos.
echo PARA PARARLO: pulsa Ctrl+C o cierra esta ventana.
echo.
"%VPY%" -m backend.server
echo.
echo El servidor se ha detenido. Si no fue a proposito, revisa los mensajes de arriba.
pause
exit /b 0

:already_running
echo pitwall ya esta funcionando. Abriendo %URL% en el navegador ...
start "" "%URL%"
timeout /t 3 >nul
exit /b 0

:port_busy
echo El puerto 8000 esta ocupado por otro programa, asi que pitwall no puede arrancar.
echo Cierra ese programa (o reinicia el equipo) y vuelve a ejecutar iniciar.bat.
echo Para ver cual es: netstat -ano ^| findstr :8000
echo Guia paso a paso: https://pitwall-f1-es.vercel.app/instalar.html
echo.
pause
exit /b 1

:probe
powershell -NoProfile -Command "try{Invoke-WebRequest '%URL%/api/state' -UseBasicParsing -TimeoutSec 2 | Out-Null; exit 0}catch{exit 1}" >nul 2>&1
exit /b %errorlevel%

:fail_venv
echo.
echo No se pudo crear el entorno virtual (.venv).
echo Comprueba que Python este bien instalado y vuelve a intentarlo.
echo.
pause
exit /b 1

:fail_pip
echo.
echo No se pudieron instalar las dependencias de Python.
echo Comprueba tu conexion a internet y vuelve a intentarlo.
echo Guia paso a paso: https://pitwall-f1-es.vercel.app/instalar.html
echo.
pause
exit /b 1
