#!/usr/bin/env sh
# pitwall: prepara el entorno y arranca el servidor (macOS / Linux).
set -e

cd "$(dirname "$0")"
URL="http://127.0.0.1:8000"

# --- 1. Python 3.11 o superior ---
PY=""
for c in python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
    PY="$c"
    break
  fi
done
if [ -z "$PY" ]; then
  echo "No se encontró Python 3.11 o superior."
  echo "Descárgalo e instálalo desde https://www.python.org/downloads/ y vuelve a ejecutar este script."
  exit 1
fi
echo "Usando $("$PY" --version)"

# --- 2. Entorno virtual .venv ---
if [ ! -x ".venv/bin/python" ]; then
  echo "Creando entorno virtual en .venv ..."
  "$PY" -m venv .venv || {
    echo "No se pudo crear .venv. En Debian/Ubuntu instala el paquete python3-venv."
    exit 1
  }
fi

# --- 3. Dependencias de Python (instala o actualiza, en silencio) ---
echo "Comprobando dependencias de Python ..."
.venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt || {
  echo "No se pudieron instalar las dependencias (requirements.txt). Revisa tu conexión a internet."
  exit 1
}

# --- 4. Panel web compilado (web/dist) ---
if [ ! -f "web/dist/index.html" ]; then
  echo "El panel web no está compilado todavía (falta web/dist)."
  if command -v npm >/dev/null 2>&1; then
    echo "Instalando dependencias del panel y compilándolo (solo la primera vez) ..."
    (cd web && npm ci && npm run build) || {
      echo "Error al compilar el panel web con npm. Revisa los mensajes anteriores."
      exit 1
    }
  else
    echo "AVISO: no se encontró npm (Node.js), así que no se puede compilar el panel."
    echo "Opción 1: instala Node.js desde https://nodejs.org/ y vuelve a ejecutar este script."
    echo "Opción 2: descarga el zip de la última release, descomprímelo en esta carpeta"
    echo "          y comprueba que exista web/dist/index.html:"
    echo "          https://github.com/Hugororo2003/pitwall/releases/latest"
  fi
fi

# --- 5. Abrir el navegador cuando el servidor ya esté arrancando ---
(
  sleep 3
  case "$(uname -s)" in
    Darwin) open "$URL" ;;
    *)
      if command -v xdg-open >/dev/null 2>&1; then
        xdg-open "$URL"
      fi
      ;;
  esac
) >/dev/null 2>&1 &

# --- 6. Servidor en primer plano (Ctrl+C para parar) ---
echo "Servidor en $URL (Ctrl+C para parar)"
exec .venv/bin/python -m backend.server
