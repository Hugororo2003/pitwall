"""Build the Linux .deb: PyInstaller onedir -> /opt/pitwall, launcher in /usr/bin.

Usage (Linux only): python packaging/build_deb.py [--skip-web] [--skip-exe]
Output: build/linux/paquetes/pitwall_<version>_amd64.deb

The tree is staged in a Linux-native temp dir (NTFS mounts such as /mnt/c lose permissions).
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from backend.version import __version__  # noqa: E402

BUILD = ROOT / "build" / "linux"
ONEDIR = BUILD / "dist" / "pitwall"
OUT_DIR = BUILD / "paquetes"
PKG = "pitwall"

DESKTOP = """[Desktop Entry]
Type=Application
Name=pitwall
GenericName=Ingeniero de carrera de F1
Comment=Ingeniero de carrera de F1 en directo: estrategia, neumaticos y ritmo
Exec=pitwall
Icon=pitwall
Terminal=false
Categories=Utility;
StartupNotify=false
"""

CONTROL = """Package: {pkg}
Version: {version}
Section: utils
Priority: optional
Architecture: amd64
Depends: libc6 (>= 2.35), xdg-utils
Installed-Size: {size}
Maintainer: Hugo Rodriguez <https://github.com/Hugororo2003/pitwall/issues>
Homepage: https://pitwall-f1-es.vercel.app
Description: Ingeniero de carrera de F1 en directo
 pitwall analiza las carreras de Formula 1 en tiempo real: estrategia de
 paradas, desgaste de neumaticos, ritmo y huecos entre pilotos.
 .
 Al iniciarlo arranca un servidor local y abre el panel en el navegador del
 sistema. El servidor se cierra solo cuando se cierra el panel.
"""

POSTINST = """#!/bin/sh
set -e
if [ "$1" = "configure" ]; then
    command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications || true
    command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
exit 0
"""

POSTRM = """#!/bin/sh
set -e
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
exit 0
"""


def put(path: Path, content: bytes | str, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
        path.write_text(content, encoding="utf-8")
    else:
        path.write_bytes(content)
    path.chmod(mode)


def copy_file(src: Path, dst: Path, mode: int = 0o644) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    dst.chmod(mode)


def copy_onedir(src: Path, dst: Path) -> None:
    """Copy the onedir, normalising modes (0755 for dirs/executables, 0644 otherwise)."""
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src)
        target = dst / rel
        if p.is_symlink():
            target.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(os.readlink(p), target)
        elif p.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            target.chmod(0o755)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(p, target)
            with open(p, "rb") as f:
                head = f.read(4)
            is_exec = head == b"\x7fELF" or head[:2] == b"#!"
            target.chmod(0o755 if is_exec else 0o644)
    dst.chmod(0o755)


def stage(tree: Path) -> None:
    copy_onedir(ONEDIR, tree / "opt" / "pitwall")
    (tree / "usr" / "bin").mkdir(parents=True)
    os.symlink("/opt/pitwall/pitwall", tree / "usr" / "bin" / "pitwall")

    put(tree / "usr/share/applications/pitwall.desktop", DESKTOP)
    copy_file(ROOT / "packaging" / "pitwall-256.png",
              tree / "usr/share/icons/hicolor/256x256/apps/pitwall.png")
    copy_file(ROOT / "web" / "public" / "favicon.svg",
              tree / "usr/share/icons/hicolor/scalable/apps/pitwall.svg")
    doc = tree / "usr/share/doc/pitwall"
    copy_file(ROOT / "LICENSE", doc / "copyright")
    copy_file(ROOT / "THIRD-PARTY-NOTICES.txt", doc / "THIRD-PARTY-NOTICES.txt")

    # Every directory 0755 (mkdir above may inherit the umask).
    for d in [tree, *[p for p in tree.rglob("*") if p.is_dir() and not p.is_symlink()]]:
        d.chmod(0o755)

    size_kb = sum(f.stat().st_size for f in tree.rglob("*") if f.is_file()) // 1024
    deb = tree / "DEBIAN"
    put(deb / "control", CONTROL.format(pkg=PKG, version=__version__, size=size_kb))
    put(deb / "postinst", POSTINST, 0o755)
    put(deb / "postrm", POSTRM, 0o755)
    deb.chmod(0o755)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--skip-web", action="store_true", help="reuse the existing web/dist")
    ap.add_argument("--skip-exe", action="store_true", help="reuse build/linux/dist/pitwall")
    args = ap.parse_args()

    if not sys.platform.startswith("linux"):
        print("build_deb.py only runs on Linux", file=sys.stderr)
        return 1
    if shutil.which("dpkg-deb") is None:
        print("dpkg-deb not found (install dpkg)", file=sys.stderr)
        return 1

    if not args.skip_exe:
        cmd = [sys.executable, str(ROOT / "packaging" / "build_exe.py")]
        if args.skip_web:
            cmd.append("--skip-web")
        subprocess.run(cmd, cwd=ROOT, check=True)
    if not (ONEDIR / "pitwall").is_file():
        print(f"{ONEDIR / 'pitwall'} not found; run without --skip-exe", file=sys.stderr)
        return 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    deb_name = f"{PKG}_{__version__}_amd64.deb"
    with tempfile.TemporaryDirectory(prefix="pitwall-deb-") as tmp:
        tree = Path(tmp) / f"{PKG}_{__version__}"
        tree.mkdir()
        stage(tree)
        built = Path(tmp) / deb_name
        subprocess.run(["dpkg-deb", "--build", "--root-owner-group", str(tree), str(built)],
                       check=True)
        shutil.copyfile(built, OUT_DIR / deb_name)

    out = OUT_DIR / deb_name
    print(f"\nDeb:  {out}")
    print(f"Size: {out.stat().st_size / 1_048_576:.1f} MB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
