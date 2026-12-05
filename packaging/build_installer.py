"""Build the Windows installer: (optionally) the exe, then Inno Setup -> build/instalador/.

Usage: .venv/Scripts/python packaging/build_installer.py [--skip-web] [--skip-exe]
Env:   ISCC=<path to ISCC.exe> to override the autodetected compiler.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def find_iscc() -> Path | None:
    env = os.environ.get("ISCC")
    if env:
        return Path(env) if Path(env).is_file() else None
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles(x86)", "")) / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles", "")) / "Inno Setup 6" / "ISCC.exe",
    ]
    return next((c for c in candidates if c.is_file()), None)


def read_version() -> str:
    text = (ROOT / "backend" / "version.py").read_text(encoding="utf-8")
    m = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    if not m:
        raise SystemExit("No se pudo leer __version__ de backend/version.py")
    return m.group(1)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--skip-web", action="store_true", help="reuse the existing web/dist")
    ap.add_argument("--skip-exe", action="store_true", help="reuse the existing build/dist/pitwall")
    args = ap.parse_args()

    if not args.skip_exe:
        cmd = [sys.executable, str(ROOT / "packaging" / "build_exe.py")]
        if args.skip_web:
            cmd.append("--skip-web")
        subprocess.run(cmd, cwd=ROOT, check=True)
    if not (ROOT / "build" / "dist" / "pitwall" / "pitwall.exe").is_file():
        print("build/dist/pitwall/pitwall.exe not found; run without --skip-exe", file=sys.stderr)
        return 1

    iscc = find_iscc()
    if iscc is None:
        print("ISCC.exe not found. Install: winget install JRSoftware.InnoSetup (or set ISCC)", file=sys.stderr)
        return 1

    version = read_version()
    subprocess.run([str(iscc), f"/DMyAppVersion={version}", str(ROOT / "packaging" / "pitwall.iss")],
                   cwd=ROOT, check=True)

    out = ROOT / "build" / "instalador" / f"pitwall-setup-{version}.exe"
    if not out.is_file():
        print(f"Expected {out} was not produced", file=sys.stderr)
        return 1
    print(f"\nInstalador: {out}")
    print(f"Tamano:     {out.stat().st_size / 1_048_576:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
