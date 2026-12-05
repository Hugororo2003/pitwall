"""Build the desktop app: web panel + PyInstaller onedir -> build/dist/pitwall/pitwall.exe (Linux: build/linux/dist/pitwall/pitwall).

Usage: .venv/Scripts/python packaging/build_exe.py [--skip-web]
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IS_WIN = sys.platform == "win32"
# Linux builds live in their own tree so they never clobber the Windows build/dist.
BUILD = ROOT / "build" if IS_WIN else ROOT / "build" / "linux"


def folder_size(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--skip-web", action="store_true", help="reuse the existing web/dist")
    args = ap.parse_args()

    if not args.skip_web:
        subprocess.run(["npm", "run", "build"], cwd=ROOT / "web", check=True, shell=IS_WIN)
    if not (ROOT / "web" / "dist" / "app.html").is_file():
        print("web/dist/app.html not found; run without --skip-web", file=sys.stderr)
        return 1

    subprocess.run([
        sys.executable, "-m", "PyInstaller", str(ROOT / "packaging" / "pitwall.spec"),
        "--noconfirm", "--clean",
        "--workpath", str(BUILD / "pyinstaller"),
        "--distpath", str(BUILD / "dist"),
    ], cwd=ROOT, check=True)

    out = BUILD / "dist" / "pitwall"
    exe = out / ("pitwall.exe" if IS_WIN else "pitwall")
    if not exe.is_file():
        print(f"Expected {exe} was not produced", file=sys.stderr)
        return 1
    print(f"\nExe:    {exe}")
    print(f"Folder: {folder_size(out) / 1_048_576:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
