"""Desktop launcher: runs the server in a thread and shows the panel in a native window."""
from __future__ import annotations

import json
import logging
import logging.handlers
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import webbrowser
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlparse

WINDOW_TITLE = "pitwall"
_LOG_NAME = "pitwall.log"
_MUTEX_ALREADY_EXISTS = 183
_EXTERNAL_SCHEMES = ("http", "https", "mailto")

# Installed once per page load; sends cross-origin / target=_blank links to the system browser.
EXTERNAL_LINKS_JS = """
(function () {
  if (window.__pitwallLinks) return;
  window.__pitwallLinks = true;
  document.addEventListener('click', function (ev) {
    var el = ev.target && ev.target.closest ? ev.target.closest('a[href]') : null;
    if (!el) return;
    var url;
    try { url = new URL(el.href, location.href); } catch (e) { return; }
    var external = url.origin !== location.origin || el.target === '_blank';
    if (!external) return;
    if (['http:', 'https:', 'mailto:'].indexOf(url.protocol) === -1) return;
    ev.preventDefault();
    if (window.pywebview && window.pywebview.api) window.pywebview.api.open_external(el.href);
  }, true);
})();
"""


def setup_logging(log_dir: Path) -> Path:
    """Log to a rotating file; give windowed builds (no stdout/stderr) a stream into that file."""
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / _LOG_NAME
    root = logging.getLogger()
    already = any(
        isinstance(h, logging.handlers.RotatingFileHandler)
        and Path(getattr(h, "baseFilename", "")) == log_file.resolve()
        for h in root.handlers
    )
    if not already:
        handler = logging.handlers.RotatingFileHandler(
            log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(handler)
    if root.level == logging.NOTSET or root.level > logging.INFO:
        root.setLevel(logging.INFO)
    if sys.stdout is None or sys.stderr is None:
        stream = open(log_file, "a", encoding="utf-8", errors="replace", buffering=1)
        if sys.stdout is None:
            sys.stdout = stream
        if sys.stderr is None:
            sys.stderr = stream
    return log_file


def is_external_url(href: str, origin: str) -> bool:
    """True for http/https/mailto URLs that do not belong to `origin`."""
    if not href:
        return False
    parsed = urlparse(href.strip())
    scheme = parsed.scheme.lower()
    if scheme not in _EXTERNAL_SCHEMES:
        return False
    if scheme == "mailto":
        return True
    o = urlparse(origin)
    return (scheme, parsed.netloc.lower()) != (o.scheme.lower(), o.netloc.lower())


def acquire_single_instance(name: Optional[str] = None) -> Optional[Any]:
    """Return a handle to keep alive, or None if another instance already holds it."""
    name = name or os.environ.get("PITWALL_INSTANCE") or "pitwall-desktop"
    if sys.platform == "win32":
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel32.CreateMutexW(None, False, "Local\\" + name)
        if ctypes.get_last_error() == _MUTEX_ALREADY_EXISTS:
            if handle:
                kernel32.CloseHandle(handle)
            return None
        return handle
    import fcntl
    f = open(Path(tempfile.gettempdir()) / f"{name}.lock", "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def release_single_instance(handle: Optional[Any]) -> None:
    if not handle:
        return
    try:
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
            ctypes.windll.kernel32.CloseHandle(handle)
        else:
            handle.close()
    except Exception:
        logging.getLogger(__name__).debug("release_single_instance failed", exc_info=True)


def focus_existing_window(title: str = WINDOW_TITLE) -> bool:
    """Bring an already running window to the foreground (Windows only)."""
    if sys.platform != "win32":
        return False
    import ctypes
    user32 = ctypes.windll.user32
    user32.FindWindowW.restype = ctypes.c_void_p
    user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
    hwnd = user32.FindWindowW(None, title)
    if not hwnd:
        return False
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    user32.SetForegroundWindow(hwnd)
    return True


def _linux_dialog(message: str) -> bool:
    """Best-effort desktop dialog on Linux (zenity, then notify-send)."""
    try:
        if shutil.which("zenity"):
            subprocess.run(["zenity", "--error", "--title=pitwall", "--no-markup",
                            "--text=" + message], timeout=120, check=False)
            return True
        if shutil.which("notify-send"):
            subprocess.run(["notify-send", "-u", "critical", "pitwall", message],
                           timeout=10, check=False)
            return True
    except Exception:
        logging.getLogger(__name__).debug("desktop dialog failed", exc_info=True)
    return False


def show_error(message: str) -> None:
    # PITWALL_NO_DIALOGS=1 (CI, pruebas): solo al log, sin MessageBox bloqueante
    no_dialogs = bool(os.environ.get("PITWALL_NO_DIALOGS"))
    if sys.platform == "win32" and not no_dialogs:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, message, "pitwall", 0x10)  # MB_ICONERROR
        return
    logging.getLogger(__name__).error(message)
    if sys.stderr is not None:
        print(message, file=sys.stderr)
    if sys.platform.startswith("linux") and not no_dialogs:
        _linux_dialog(message)


def ui_mode() -> str:
    """'window' (pywebview) or 'browser' (system browser). PITWALL_UI overrides the default."""
    forced = os.environ.get("PITWALL_UI", "").strip().lower()
    if forced in ("window", "browser"):
        return forced
    return "window" if sys.platform == "win32" else "browser"


class IdleWatch:
    """Decides when the browser-mode server should exit because nobody uses the panel."""

    def __init__(self, grace: float = 120.0, startup_grace: float = 300.0,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.grace = grace
        self.startup_grace = startup_grace
        self._clock = clock
        self._start = clock()
        self._idle_since: Optional[float] = None
        self._seen = False

    def update(self, n_clients: int) -> bool:
        """Feed the current client count; True means the server should exit."""
        now = self._clock()
        if n_clients > 0:
            self._seen = True
            self._idle_since = None
            return False
        if self._seen:
            # The idle period starts the first time we observe zero clients.
            if self._idle_since is None:
                self._idle_since = now
            return now - self._idle_since >= self.grace
        return now - self._start >= self.startup_grace


_SERVER_INFO = "server.json"


def write_server_info(data_dir: Path, port: int) -> None:
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / _SERVER_INFO).write_text(
        json.dumps({"port": port, "pid": os.getpid()}), encoding="utf-8")


def read_server_info(data_dir: Path) -> Optional[int]:
    try:
        data = json.loads((Path(data_dir) / _SERVER_INFO).read_text(encoding="utf-8"))
        port = int(data["port"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return port if 0 < port < 65536 else None


def clear_server_info(data_dir: Path) -> None:
    try:
        (Path(data_dir) / _SERVER_INFO).unlink()
    except OSError:
        pass


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ[name])
    except (KeyError, ValueError):
        return default


def _open_browser(url: str) -> None:
    if os.environ.get("PITWALL_NO_BROWSER") == "1":
        logging.getLogger("pitwall.desktop").info("PITWALL_NO_BROWSER=1; panel at %s", url)
        return
    try:
        if not webbrowser.open(url):
            logging.getLogger("pitwall.desktop").warning("No browser could be opened for %s", url)
    except Exception:
        logging.getLogger("pitwall.desktop").exception("Could not open the browser")


class Api:
    """Methods exposed to the page through window.pywebview.api."""

    def open_external(self, url: str) -> bool:
        if not isinstance(url, str) or urlparse(url.strip()).scheme.lower() not in _EXTERNAL_SCHEMES:
            return False
        return bool(webbrowser.open(url))


def run_window_mode() -> int:
    from backend.paths import data_dir, logs_dir
    from backend.version import __version__

    log_file = setup_logging(logs_dir())
    log = logging.getLogger("pitwall.desktop")
    log.info("pitwall %s starting; data dir: %s", __version__, data_dir())

    instance = acquire_single_instance()
    if instance is None:
        log.info("Another instance is already running; focusing it")
        focus_existing_window()
        return 0

    server = None
    try:
        from backend.server.app import create_app
        from backend.server.runner import ThreadedServer, pick_port
        try:
            server = ThreadedServer(create_app(), port=pick_port(), log_config=None)
            server.start()
        except Exception:
            log.exception("Could not start the server")
            show_error("No se pudo arrancar pitwall.\n\nDetalles en:\n" + str(log_file))
            return 1

        try:
            import webview
            window = webview.create_window(
                WINDOW_TITLE, server.url + "/app.html?desktop", js_api=Api(),
                width=1400, height=900, min_size=(1000, 650),
                background_color="#0d0f12", text_select=True)
            window.events.loaded += lambda: window.evaluate_js(EXTERNAL_LINKS_JS)
            webview.start(private_mode=False, storage_path=str(data_dir() / "webview"))
        except Exception:
            log.exception("Could not open the window")
            show_error("No se pudo abrir la ventana de pitwall.\n\n"
                       "Comprueba que Microsoft Edge WebView2 Runtime está instalado.\n\n"
                       "Detalles en:\n" + str(log_file))
            return 1
        return 0
    finally:
        if server is not None:
            server.stop()
        release_single_instance(instance)



def run_browser_mode() -> int:
    """Run the server and open the panel in the system browser; exit when it is no longer used."""
    from backend.paths import data_dir, logs_dir
    from backend.version import __version__

    log_file = setup_logging(logs_dir())
    log = logging.getLogger("pitwall.desktop")
    log.info("pitwall %s starting (browser mode); data dir: %s", __version__, data_dir())

    instance = acquire_single_instance()
    if instance is None:
        port = read_server_info(data_dir())
        if port:
            url = f"http://127.0.0.1:{port}/app.html"
            log.info("Another instance is already running; opening %s", url)
            print(url)
            _open_browser(url)
            return 0
        show_error("pitwall ya se está ejecutando, pero no se pudo localizar su puerto.\n\n"
                   "Detalles en:\n" + str(log_file))
        return 1

    stop = {"reason": ""}

    def _on_signal(signum, _frame) -> None:
        stop["reason"] = f"signal {signum}"

    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            signal.signal(sig, _on_signal)
        except ValueError:  # not in the main thread
            pass

    server = None
    info_written = False
    try:
        from backend.server.app import create_app
        from backend.server.runner import ThreadedServer, pick_port
        try:
            app = create_app()
            server = ThreadedServer(app, port=pick_port(), log_config=None)
            server.start()
            write_server_info(data_dir(), server.port)
            info_written = True
        except Exception:
            log.exception("Could not start the server")
            show_error("No se pudo arrancar pitwall.\n\nDetalles en:\n" + str(log_file))
            return 1

        panel = server.url + "/app.html"
        print(panel, flush=True)
        _open_browser(panel)

        grace = _env_float("PITWALL_IDLE_GRACE", 120.0)
        watch = IdleWatch(grace=grace, startup_grace=_env_float("PITWALL_STARTUP_GRACE", max(300.0, grace)))
        while not stop["reason"]:
            if watch.update(len(app.state.manager.clients)):
                stop["reason"] = "no panel connected (idle)"
                break
            time.sleep(1.0)
        log.info("Stopping: %s", stop["reason"])
        return 0
    finally:
        if server is not None:
            server.stop()
        if info_written:
            clear_server_info(data_dir())
        release_single_instance(instance)


def main() -> int:
    return run_browser_mode() if ui_mode() == "browser" else run_window_mode()
