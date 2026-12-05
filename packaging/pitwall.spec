# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the pitwall desktop app (onedir, windowed). Build with packaging/build_exe.py."""
import os
import sys
from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_all, collect_data_files, collect_submodules)

IS_WIN = sys.platform == "win32"
if IS_WIN:
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct,
        VSVersionInfo)

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT))
from backend.version import __version__  # noqa: E402


def make_version_info(version: str):
    nums = [int(p) for p in version.split(".")[:3] if p.isdigit()]
    nums += [0] * (4 - len(nums))
    tup = tuple(nums[:4])
    strings = {
        "CompanyName": "Hugo Rodriguez",
        "FileDescription": "pitwall - ingeniero de carrera de F1",
        "FileVersion": version,
        "InternalName": "pitwall",
        "LegalCopyright": "MIT License",
        "OriginalFilename": "pitwall.exe",
        "ProductName": "pitwall",
        "ProductVersion": version,
    }
    return VSVersionInfo(
        ffi=FixedFileInfo(filevers=tup, prodvers=tup, mask=0x3F, flags=0x0, OS=0x40004,
                          fileType=0x1, subtype=0x0, date=(0, 0)),
        kids=[
            StringFileInfo([StringTable("040904B0", [StringStruct(k, v) for k, v in strings.items()])]),
            VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
        ])


# The version resource is read from a file; generate it under build/.
# Windows only: Linux has no version resource and no .ico.
version_file = None
if IS_WIN:
    version_file = ROOT / "build" / "_version_info.txt"
    version_file.parent.mkdir(parents=True, exist_ok=True)
    version_file.write_text(str(make_version_info(__version__)), encoding="utf-8")

# Panel: only the built app is needed; the promo media is large and unused by the app.
datas = []
dist = ROOT / "web" / "dist"
for p in dist.rglob("*"):
    if p.is_file() and "media" not in p.relative_to(dist).parts:
        datas.append((str(p), str(Path("web/dist") / p.relative_to(dist).parent)))

binaries = []
hiddenimports = ["anyio._backends._asyncio", "websockets"]
hiddenimports += collect_submodules("uvicorn")
hiddenimports += collect_submodules("websockets")
hiddenimports += collect_submodules("backend")

datas += collect_data_files("certifi")
if IS_WIN:
    # pywebview window (Windows only); Linux opens the system browser instead.
    wv_datas, wv_binaries, wv_hidden = collect_all("webview")
    datas += wv_datas
    binaries += wv_binaries
    hiddenimports += wv_hidden

excludes = ["watchfiles", "uvloop", "PyQt5", "PyQt6", "PySide2", "PySide6", "tkinter", "pytest",
            "backend.tests", "backend.tools", "matplotlib", "numpy"]
if not IS_WIN:
    excludes += ["webview", "clr", "pythonnet", "gi"]

a = Analysis(
    [str(ROOT / "pitwall.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="pitwall",
    console=False,
    upx=False,
    icon=str(Path(SPECPATH) / "pitwall.ico") if IS_WIN else None,
    version=str(version_file) if IS_WIN else None,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="pitwall")
