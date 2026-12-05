# pitwall

[![CI](https://github.com/Hugororo2003/pitwall/actions/workflows/ci.yml/badge.svg)](https://github.com/Hugororo2003/pitwall/actions/workflows/ci.yml) [![Última release](https://img.shields.io/github/v/release/Hugororo2003/pitwall)](https://github.com/Hugororo2003/pitwall/releases/latest) [![Licencia MIT](https://img.shields.io/badge/licencia-MIT-green)](LICENSE) [![Demo](https://img.shields.io/badge/demo-abrir-E10600)](https://pitwall-f1-es.vercel.app)

Tu ingeniero de carrera de F1, en tu PC: tiempos en directo y avisos de estrategia.

- **Demo:** [pitwall-f1-es.vercel.app](https://pitwall-f1-es.vercel.app)
- **Descargar para Windows:** [pitwall-setup.exe](https://github.com/Hugororo2003/pitwall/releases/latest/download/pitwall-setup.exe) y **para Linux:** [pitwall-linux-amd64.deb](https://github.com/Hugororo2003/pitwall/releases/latest/download/pitwall-linux-amd64.deb) (todas las versiones en la [última release](https://github.com/Hugororo2003/pitwall/releases/latest))
- **Vídeo:** [pitwall en 54 segundos](https://pitwall-f1-es.vercel.app/#video)

![Panel de pitwall](docs/panel.png)

## Qué hace

- **Torre de tiempos en vivo:** posiciones, gaps e intervalos, última vuelta y mejor, neumático, edad y paradas de cada piloto. Marca tus favoritos y sigue solo lo que te importa.
- **Modo replay:** reproduce carreras pasadas a 1x, 10x, 30x o a máxima velocidad. Ideal para probarlo sin esperar a un fin de semana de carrera.
- **Avisos de estrategia:**
  - **Ventana de parada:** cuándo te toca entrar a boxes.
  - **Amenaza de undercut:** el de atrás puede pasarte parando antes.
  - **Parada barata:** con coche de seguridad o virtual.
  - **Diferencia que se cierra:** quién se acerca y a qué ritmo.
  - **Caída del neumático:** tus vueltas empiezan a empeorar.
  - **Lluvia:** cambios en la pista que cambian la estrategia.
  - **Dirección de carrera:** banderas, sanciones e incidentes.
- **Avisos con sonido o voz de radio** (es-ES), como prefieras. Las notificaciones del navegador solo están disponibles al usar pitwall en el navegador (no en la aplicación de escritorio).

## Instalación

**¿Es tu primera vez?** Sigue la [guía paso a paso](https://pitwall-f1-es.vercel.app/instalar.html).

### Windows (recomendado)

1. Descarga [`pitwall-setup.exe`](https://github.com/Hugororo2003/pitwall/releases/latest/download/pitwall-setup.exe) (el enlace siempre apunta a la última versión; el resto de versiones están en la [página de releases](https://github.com/Hugororo2003/pitwall/releases/latest)).
2. Haz doble clic y sigue el asistente. Se instala solo para tu usuario en `%LOCALAPPDATA%\Programs\pitwall`, sin permisos de administrador y sin necesidad de tener Python. Crea una entrada en el menú Inicio y, si dejas marcada la casilla, un acceso directo en el escritorio.
3. Abre **pitwall** desde el menú Inicio o el escritorio. Se abre en su propia ventana (sin navegador ni ventana negra).

Requisitos: Windows 10 u 11 de 64 bits y Microsoft Edge WebView2, que ya viene en Windows 11 y en Windows 10 actualizado. Si falta, el instalador te avisa y te enlaza la [descarga](https://go.microsoft.com/fwlink/p/?LinkId=2124703).

Como el instalador no está firmado, Windows puede mostrar «Windows protegió su PC»: pulsa «Más información» > «Ejecutar de todas formas».

- **Actualizar:** ejecuta el instalador nuevo encima del anterior. Si pitwall está abierto, te pedirá cerrarlo.
- **Desinstalar:** Configuración > Aplicaciones. Tus datos se conservan.
- **Tus datos:** carreras descargadas (caché), grabaciones del directo, preferencias y el registro (`logs\pitwall.log`) están en `%LOCALAPPDATA%\pitwall\`.
- **Cómo pararlo:** cierra la ventana. Si abres pitwall estando ya abierto, solo trae la ventana al frente.

### Linux (paquete .deb)

1. Descarga [`pitwall-linux-amd64.deb`](https://github.com/Hugororo2003/pitwall/releases/latest/download/pitwall-linux-amd64.deb) (el enlace siempre apunta a la última versión).
2. Haz doble clic en el archivo: se abre el centro de software, pulsa **Instalar**. También puedes hacerlo desde una terminal: `sudo apt install ./pitwall-linux-amd64.deb`.
3. Abre **pitwall** desde el menú de aplicaciones. Arranca un servidor local y abre el panel en tu navegador.

Requisitos: Ubuntu 22.04 o posterior, Debian 12 o posterior, Linux Mint 21 o posterior (y derivadas), de 64 bits. No necesitas Python.

- **Cómo pararlo:** cierra la pestaña del panel; pitwall se cierra solo unos 2 minutos después de cerrar la última pestaña. Si lo abres estando ya en marcha, solo abre el panel.
- **Tus datos:** carreras descargadas (caché), grabaciones del directo, preferencias y el registro (`logs/pitwall.log`) están en `~/.local/share/pitwall`.
- **Actualizar:** instala el `.deb` nuevo encima del anterior.
- **Desinstalar:** `sudo apt remove pitwall` o desde el centro de software. Tus datos se conservan.

### macOS y el zip (alternativa avanzada)

Aquí solo necesitas **Python 3.11 o superior** (en Windows el lanzador te ofrece instalarlo).

1. Descarga `pitwall-<versión>.zip` de la [última versión](https://github.com/Hugororo2003/pitwall/releases/latest) y descomprímelo (en Windows: clic derecho > Extraer todo; no lo abras desde dentro del zip).
2. En Windows, haz doble clic en **`iniciar.bat`**. En macOS (o en Linux, si no usas el `.deb`), abre una terminal en la carpeta `pitwall` y ejecuta `./iniciar.sh`.
3. Se abrirá el panel en tu navegador, en **http://127.0.0.1:8000**.

**Qué pasa la primera vez:** el lanzador crea un entorno virtual (`.venv`) e instala las dependencias de Python. Tarda **un par de minutos** y necesita internet. Las veces siguientes arranca en segundos.

**Cómo pararlo:** pulsa `Ctrl+C` en la ventana del lanzador o simplemente ciérrala. En Windows, deja abierta la ventana negra mientras uses pitwall.

### Si algo falla

Con el instalador de Windows:

- **Windows protege el equipo (SmartScreen) o el antivirus avisa:** pulsa «Más información» > «Ejecutar de todas formas». El instalador no está firmado digitalmente.
- **El instalador avisa de WebView2, o «No se pudo abrir la ventana de pitwall»:** instala [Microsoft Edge WebView2 Runtime](https://go.microsoft.com/fwlink/p/?LinkId=2124703) y vuelve a abrir pitwall.
- **«No se pudo arrancar pitwall.»:** el mensaje indica la ruta del registro (`%LOCALAPPDATA%\pitwall\logs\pitwall.log`). Abre una [incidencia](https://github.com/Hugororo2003/pitwall/issues/new/choose) con las últimas líneas.
- **Abres pitwall y no sale otra ventana:** ya estaba abierto; solo se trae la ventana al frente.

Con el paquete de Linux (.deb):

- **No se abre el navegador:** abre a mano **http://127.0.0.1:8000** (o el puerto que se imprime si lanzas `pitwall` desde una terminal).
- **No pasa nada al abrirlo:** mira el registro en `~/.local/share/pitwall/logs/pitwall.log` y abre una [incidencia](https://github.com/Hugororo2003/pitwall/issues/new/choose) con las últimas líneas.
- **Tu distribución es demasiado antigua** (el `.deb` pide glibc 2.35 o superior): usa el zip con `./iniciar.sh`.

Con el zip (`iniciar.bat` / `iniciar.sh`):

- **«No se encontró Python»:** instálalo desde [python.org](https://www.python.org/downloads/) marcando «Add python.exe to PATH» (en Windows, `iniciar.bat` puede instalarlo por ti con winget; después ciérralo y ábrelo de nuevo).
- **«El puerto 8000 está ocupado»:** hay otro programa usando ese puerto. Ciérralo y vuelve a ejecutar el lanzador. Si es el propio pitwall, el lanzador solo abre el navegador.
- **Windows protege el equipo (SmartScreen) o el antivirus avisa:** pulsa «Más información» > «Ejecutar de todas formas». El archivo es un script de texto que puedes revisar antes.
- **Falta `web/dist`:** si has clonado el repositorio en vez de bajar el zip, `iniciar.bat` compila el panel por sí mismo siempre que tengas Node.js 22 instalado. Si no, descarga el zip de la release, que ya trae el panel compilado.
- **«Parece que has abierto iniciar.bat desde dentro del zip»:** extrae primero el zip (clic derecho > Extraer todo) y ejecuta `iniciar.bat` desde la carpeta extraída.

## Para desarrolladores

```bash
git clone https://github.com/Hugororo2003/pitwall.git
cd pitwall
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt   # en macOS/Linux: .venv/bin/python -m pip install -r requirements-dev.txt

cd web
npm ci
npm run build
cd ..

.venv\Scripts\python -m backend.server                    # en macOS/Linux: .venv/bin/python -m backend.server
```

Para probar la ventana de escritorio sin empaquetar: `.venv\Scripts\python pitwall.py`.

Requisitos: Python 3.11 o superior y Node.js 22.19 o superior (solo para compilar el panel). Para desarrollar con recarga en caliente y los tests, mira la sección [Desarrollo](#desarrollo).

## Uso

### Panel web

1. Elige año y carrera.
2. Elige la velocidad (1x, 10x, 30x o max) y pulsa **Iniciar**. La primera vez que se usa una carrera, se descarga y se guarda en caché.

Durante una repetición puedes pausar, reanudar y cambiar la velocidad. Los favoritos (★) se guardan en el navegador. Para seguir una sesión en vivo, cambia a **Directo** y pulsa **Conectar** (marca «Grabar sesión» si quieres guardarla para repetirla después). Si no hay sesión en curso, el feed muestra la última sesión disputada.

### Consola

Tres comandos, todos desde la carpeta del proyecto con el entorno virtual activo (o con `.venv\Scripts\python`):

```bash
# Repetir una carrera pasada: torre cada 10 vueltas y mensajes de carrera
python -m backend.cli replay --year 2024 --country Canada --speed 10x
python -m backend.cli replay --year 2024 --country Bahrain --session Race --speed max --every 10

# Conectar con el cronometraje oficial en directo, guardando los mensajes en bruto
python -m backend.cli live --record
python -m backend.cli live --from-recording data/live_recordings/<fecha>.jsonl --speed 10x

# Ejecutar el motor de alertas sobre una carrera completa
python -m backend.cli alerts --year 2024 --country Canada --fav 1,16
python -m backend.cli alerts --year 2024 --country Canada --laps 70 --fav 1,16 --only-favs
```

Ayuda de cada comando: `python -m backend.cli <comando> --help`.

## Cómo funciona

**Stack:** FastAPI · Python · WebSocket · Vite · TypeScript · OpenF1

El pipeline va de los datos brutos al panel:

1. **Feed** (`backend/feed/`): lee la sesión (OpenF1 para carreras pasadas, cronometraje oficial de F1 en directo) y la convierte en eventos normalizados.
2. **Estado** (`backend/state/`): reconstruye la carrera vuelta a vuelta.
3. **Estrategia** (`backend/strategy/`): calcula pérdida por parada, ritmos, gaps, proyecciones y amenazas de undercut.
4. **Alertas** (`backend/alerts/`): decide qué merece un aviso, con prioridad, cooldowns y filtro de favoritos.
5. **Panel** (`backend/server/` y `web/`): el servidor FastAPI envía el estado por WebSocket a un panel en TypeScript con Vite.

Las demás piezas: `backend/tools/` (exportar una carrera como demo estática), `backend/tests/` (tests y datos de prueba) y la aplicación de escritorio: `pitwall.py` (punto de entrada), `backend/desktop.py` (ventana propia con pywebview, instancia única y registro), `backend/paths.py` (carpetas de datos y registro) y `backend/version.py` (versión). `packaging/` contiene los scripts que generan el ejecutable y el instalador.

## Desarrollo

Tests:

```bash
python -m pytest -q
```

Panel con recarga en caliente: arranca el backend y, en otra terminal:

```bash
cd web
npm run dev        # http://127.0.0.1:5173 (Vite redirige /api y /ws al puerto 8000)
```

Demo estática (sin backend, la que se publica en Vercel):

```bash
cd web
npm run build:demo   # genera web/dist-demo; el panel real sigue en web/dist
cd ..
python -m backend.tools.export_demo --year 2024 --country Canada
```

`export_demo` genera `web/public/demo/<año>-<país>.json` por defecto (`--out` para cambiar la ruta).

Empaquetado para Windows (ejecutable con PyInstaller e instalador con Inno Setup 6):

```bash
.venv\Scripts\python -m pip install -r requirements-build.txt
.venv\Scripts\python packaging\build_exe.py
winget install JRSoftware.InnoSetup          # solo la primera vez
.venv\Scripts\python packaging\build_installer.py
```

Paquete `.deb` para Linux (hay que ejecutarlo en Linux; usa PyInstaller y `dpkg-deb`, y deja el resultado en `build/linux/paquetes/`):

```bash
.venv/bin/python -m pip install -r requirements-build.txt
.venv/bin/python packaging/build_deb.py
```

CI y releases (GitHub Actions):

- **CI** (`.github/workflows/ci.yml`): en cada push y pull request ejecuta los tests de Python, compila el panel y la demo, construye el instalador de Windows y el paquete `.deb` de Linux (Ubuntu 22.04) y prueba que ambos arrancan.
- **Release** (`.github/workflows/release.yml`): al subir una etiqueta `v*` compila el panel (Node 22, `npm run build`), construye `pitwall-<etiqueta>.zip` (carpeta `pitwall/` con backend, `web/dist`, `requirements.txt` y los lanzadores) el instalador `pitwall-setup.exe` y el paquete `pitwall-linux-amd64.deb`, y crea la release de GitHub con los tres.

## Limitaciones conocidas

- El modo directo está probado poco con sesiones reales. Funciona contra el feed público, pero conviene tomarlo como versión temprana.
- Durante una sesión de F1 en directo, OpenF1 no deja descargar repeticiones nuevas hasta que termina. Las carreras que ya habías visto siguen funcionando y el modo directo también.
- Los datos de telemetría del coche (`CarData`) y la posición GPS (`Position`) requieren F1 TV, así que no se usan.
- Al entrar a mitad de sesión solo se recupera el estado actual: el historial de vueltas no está disponible y los números de vuelta de las paradas anteriores aparecen como desconocidos.
- Algunos avisos todavía se están calibrando.
- El instalador de Windows no está firmado: SmartScreen y algunos antivirus avisan la primera vez.
- El instalador solo existe para Windows 10/11 de 64 bits y necesita Microsoft Edge WebView2. Para Linux hay un paquete `.deb` (Ubuntu 22.04+, Debian 12+, Mint 21+, 64 bits) y para macOS se usa el zip.
- En la aplicación de escritorio no hay notificaciones del sistema (solo sonido y voz de radio); las notificaciones funcionan en el navegador.

## Aviso legal

Proyecto personal no oficial, sin relación con la Formula 1, la FIA ni sus equipos. Datos de OpenF1 y del cronometraje público de F1, solo para uso personal y no comercial. F1 y Formula 1 son marcas de Formula One Licensing B.V.

## Créditos

El vídeo de presentación usa la música «Misuse», de Kevin MacLeod ([incompetech.com](https://incompetech.com)), con licencia [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es). Se usa un fragmento editado. Los efectos de sonido son de [Pixabay](https://pixabay.com) ([licencia de contenido de Pixabay](https://pixabay.com/service/license-summary/)).

El instalador incluye componentes de código abierto (Python, FastAPI, uvicorn, httpx, websockets, pywebview); consulta `THIRD-PARTY-NOTICES.txt`.

## Licencia

[MIT](LICENSE). Copyright (c) 2026 Hugo Rodríguez.

## Autor

**Hugo Rodríguez**, desarrollador full-stack en Granada.

- Portafolio: [hugorodriguez.vercel.app/es](https://hugorodriguez.vercel.app/es)
- GitHub: [Hugororo2003](https://github.com/Hugororo2003)
- LinkedIn: [hugo-rodriguez-rodriguez](https://www.linkedin.com/in/hugo-rodriguez-rodriguez)

## In English

pitwall is a personal, local race engineer for Formula 1. It replays past sessions or follows the official live timing feed, rebuilds the race lap by lap, and raises strategy alerts such as pit windows, undercut threats and cheap stops. On Windows 10/11 (64-bit) just download and run [`pitwall-setup.exe`](https://github.com/Hugororo2003/pitwall/releases/latest/download/pitwall-setup.exe): it installs per user (no admin rights, no Python needed) and opens pitwall in its own window (it requires Microsoft Edge WebView2, already included in Windows 11 and up-to-date Windows 10; the installer is unsigned, so SmartScreen may warn). On Linux (Ubuntu 22.04+, Debian 12+, Linux Mint 21+, 64-bit) download [`pitwall-linux-amd64.deb`](https://github.com/Hugororo2003/pitwall/releases/latest/download/pitwall-linux-amd64.deb), open it with a double click (or run `sudo apt install ./pitwall-linux-amd64.deb`) and launch pitwall from the app menu: it opens the panel in your browser and closes by itself a couple of minutes after you close the tab. On macOS, use the zip from the releases page and run `./iniciar.sh`; the panel then opens in your browser at http://127.0.0.1:8000. Everything runs on your own PC. It is an unofficial personal project, not affiliated with Formula 1 or the FIA, and is licensed under MIT. F1 and OpenF1 data are for personal, non-commercial use only.
