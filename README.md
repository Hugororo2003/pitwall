# pitwall

[![CI](https://github.com/Hugororo2003/pitwall/actions/workflows/ci.yml/badge.svg)](https://github.com/Hugororo2003/pitwall/actions/workflows/ci.yml) [![Última release](https://img.shields.io/github/v/release/Hugororo2003/pitwall)](https://github.com/Hugororo2003/pitwall/releases/latest) [![Licencia MIT](https://img.shields.io/badge/licencia-MIT-green)](LICENSE) [![Demo](https://img.shields.io/badge/demo-abrir-E10600)](https://pitwall-f1-es.vercel.app)

Tu ingeniero de carrera de F1, en tu PC: tiempos en directo y avisos de estrategia.

- **Demo:** [pitwall-f1-es.vercel.app](https://pitwall-f1-es.vercel.app)
- **Descargar:** [última release](https://github.com/Hugororo2003/pitwall/releases/latest)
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
- **Avisos con notificación del navegador, sonido o voz de radio** (es-ES), como prefieras.

## Instalación

Solo necesitas **Python 3.11 o superior** (si no lo tienes, en Windows el lanzador te ofrece instalarlo).

**¿Es tu primera vez?** Sigue la [guía paso a paso](https://pitwall-f1-es.vercel.app/instalar.html).

### Windows

1. Descarga `pitwall-<versión>.zip` de la [última versión](https://github.com/Hugororo2003/pitwall/releases/latest).
2. Descomprímelo (clic derecho > Extraer todo). No lo abras desde dentro del zip.
3. Haz doble clic en **`iniciar.bat`**. Se abrirá el panel en tu navegador.

Si aparece «Windows protegió su PC», pulsa «Más información» > «Ejecutar de todas formas». Deja abierta la ventana negra mientras uses pitwall: si la cierras, se apaga.

### macOS y Linux

1. Descarga y descomprime el zip de la [última versión](https://github.com/Hugororo2003/pitwall/releases/latest).
2. Abre una terminal en la carpeta `pitwall` y ejecuta `./iniciar.sh`.

### Qué pasa la primera vez

El lanzador crea un entorno virtual (`.venv`) e instala las dependencias de Python. Tarda **un par de minutos** y necesita internet. Las veces siguientes arranca en segundos. Cuando el servidor está listo, abre el panel en **http://127.0.0.1:8000**.

### Cómo pararlo

Pulsa `Ctrl+C` en la ventana del lanzador o simplemente ciérrala.

### Si algo falla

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

Las demás piezas: `backend/tools/` (exportar una carrera como demo estática) y `backend/tests/` (tests y datos de prueba).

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

CI y releases (GitHub Actions):

- **CI** (`.github/workflows/ci.yml`): en cada push y pull request ejecuta los tests de Python y compila el panel y la demo.
- **Release** (`.github/workflows/release.yml`): al subir una etiqueta `v*` compila el panel (Node 22, `npm run build`), empaqueta `pitwall-<etiqueta>.zip` (carpeta `pitwall/` con backend, `web/dist`, `requirements.txt` y los lanzadores) y crea la release de GitHub.

## Limitaciones conocidas

- El modo directo está probado poco con sesiones reales. Funciona contra el feed público, pero conviene tomarlo como versión temprana.
- Durante una sesión de F1 en directo, OpenF1 no deja descargar repeticiones nuevas hasta que termina. Las carreras que ya habías visto siguen funcionando y el modo directo también.
- Los datos de telemetría del coche (`CarData`) y la posición GPS (`Position`) requieren F1 TV, así que no se usan.
- Al entrar a mitad de sesión solo se recupera el estado actual: el historial de vueltas no está disponible y los números de vuelta de las paradas anteriores aparecen como desconocidos.
- Algunos avisos todavía se están calibrando.

## Aviso legal

Proyecto personal no oficial, sin relación con la Formula 1, la FIA ni sus equipos. Datos de OpenF1 y del cronometraje público de F1, solo para uso personal y no comercial. F1 y Formula 1 son marcas de Formula One Licensing B.V.

## Créditos

El vídeo de presentación usa la música «Misuse», de Kevin MacLeod ([incompetech.com](https://incompetech.com)), con licencia [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.es). Se usa un fragmento editado. Los efectos de sonido son de [Pixabay](https://pixabay.com) ([licencia de contenido de Pixabay](https://pixabay.com/service/license-summary/)).

## Licencia

[MIT](LICENSE). Copyright (c) 2026 Hugo Rodríguez.

## Autor

**Hugo Rodríguez**, desarrollador full-stack en Granada.

- Portafolio: [hugorodriguez.vercel.app/es](https://hugorodriguez.vercel.app/es)
- GitHub: [Hugororo2003](https://github.com/Hugororo2003)
- LinkedIn: [hugo-rodriguez-rodriguez](https://www.linkedin.com/in/hugo-rodriguez-rodriguez)

## In English

pitwall is a personal, local race engineer for Formula 1. It replays past sessions or follows the official live timing feed, rebuilds the race lap by lap, and raises strategy alerts such as pit windows, undercut threats and cheap stops. Everything runs on your own PC behind a small web panel at http://127.0.0.1:8000. It is an unofficial personal project, not affiliated with Formula 1 or the FIA, and is licensed under MIT. F1 and OpenF1 data are for personal, non-commercial use only.
