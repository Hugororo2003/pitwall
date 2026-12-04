#!/usr/bin/env bash
# pitwall: prepara el entorno y arranca el servidor (macOS / Linux).
set -e

cd "$(dirname "$0")"
URL="http://127.0.0.1:8000"
RELEASES="https://github.com/Hugororo2003/pitwall/releases/latest"

echo
echo "=== pitwall ==="
echo

# Si falta backend/, es que se ha ejecutado desde dentro del zip sin extraer
if [ ! -d backend ]; then
  echo "Parece que has abierto iniciar.sh desde dentro del zip, o falta la carpeta \"backend\"."
  echo "Primero extrae el zip y luego ejecuta ./iniciar.sh desde la carpeta extraída."
  echo "Guía paso a paso: https://pitwall-f1-es.vercel.app/instalar.html"
  exit 1
fi

abrir_navegador() {
  case "$(uname -s)" in
    Darwin) open "$URL" ;;
    *) command -v xdg-open >/dev/null 2>&1 && xdg-open "$URL" ;;
  esac >/dev/null 2>&1 || true
}

# Devuelve 0 si algo responde en /api/state (es decir, si es pitwall).
es_pitwall() {
  if command -v curl >/dev/null 2>&1; then
    curl -fs -m 2 "$URL/api/state" >/dev/null 2>&1
  else
    "${1:-python3}" -c "import urllib.request as u; u.urlopen('$URL/api/state', timeout=2)" >/dev/null 2>&1
  fi
}

# --- 0. Si pitwall ya está funcionando, solo abrimos el navegador ---
if es_pitwall python3; then
  echo "pitwall ya está funcionando. Abriendo $URL en el navegador ..."
  abrir_navegador
  exit 0
fi
puerto_ocupado=0
if command -v lsof >/dev/null 2>&1; then
  lsof -iTCP:8000 -sTCP:LISTEN >/dev/null 2>&1 && puerto_ocupado=1
elif command -v ss >/dev/null 2>&1; then
  ss -ltn 2>/dev/null | grep -q ':8000 ' && puerto_ocupado=1
fi
if [ "$puerto_ocupado" = 1 ]; then
  echo "El puerto 8000 está ocupado por otro programa, así que pitwall no puede arrancar."
  echo "Ciérralo y vuelve a ejecutar ./iniciar.sh (para ver cuál es: lsof -i :8000)."
  exit 1
fi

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
  echo "Instálalo desde https://www.python.org/downloads/ (o con tu gestor de paquetes:"
  echo "brew install python@3.12, sudo apt install python3 python3-venv ...) y vuelve a ejecutar este script."
  exit 1
fi
echo "Python encontrado: $("$PY" --version)"

# --- 2. Entorno virtual .venv (se recrea si está roto) ---
if ! .venv/bin/python -c "import sys" >/dev/null 2>&1; then
  rm -rf .venv
  echo "Creando el entorno virtual (solo la primera vez) ..."
  "$PY" -m venv .venv || {
    echo "No se pudo crear .venv. En Debian/Ubuntu instala el paquete python3-venv."
    exit 1
  }
fi

# --- 3. Dependencias: solo se reinstalan si requirements.txt ha cambiado ---
if ! cmp -s requirements.txt .venv/requirements.instalado.txt 2>/dev/null; then
  echo "Instalando dependencias de Python. Tarda un par de minutos la primera vez ..."
  .venv/bin/python -m pip install --disable-pip-version-check --progress-bar off -r requirements.txt || {
    echo "No se pudieron instalar las dependencias. Comprueba tu conexión a internet."
    exit 1
  }
  cp requirements.txt .venv/requirements.instalado.txt
fi

# --- 4. Panel web compilado (web/dist) ---
if [ ! -f "web/dist/app.html" ]; then
  echo "El panel web no está compilado todavía (falta web/dist)."
  if command -v npm >/dev/null 2>&1; then
    echo "Compilando el panel con Node.js (solo la primera vez) ..."
    (cd web && npm ci && npm run build) || {
      echo "Error al compilar el panel con npm. Alternativa: descarga el zip ya compilado: $RELEASES"
      exit 1
    }
  else
    echo
    echo "No se puede compilar el panel: falta Node.js."
    echo "Lo más fácil: descarga el zip de la última versión, que ya lo trae compilado:"
    echo "  $RELEASES"
    echo "(Si prefieres compilarlo tú, instala Node.js 22 desde https://nodejs.org/)"
    exit 1
  fi
fi

# --- 5. Abrir el navegador solo cuando el servidor ya responde ---
(
  i=0
  while [ "$i" -lt 60 ]; do
    if es_pitwall .venv/bin/python; then
      abrir_navegador
      exit 0
    fi
    i=$((i + 1))
    sleep 0.5
  done
) >/dev/null 2>&1 &

# --- 6. Servidor en primer plano ---
echo
echo "Arrancando pitwall en $URL"
echo "Se abrirá el navegador en unos segundos."
echo "PARA PARARLO: pulsa Ctrl+C."
echo
exec .venv/bin/python -m backend.server
