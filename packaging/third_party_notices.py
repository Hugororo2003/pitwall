"""Regenera THIRD-PARTY-NOTICES.txt a partir de los paquetes instalados en el entorno.

Uso: .venv/Scripts/python packaging/third_party_notices.py

Lee versión, licencia, URL y archivos de licencia de los dist-info instalados (los de PACKAGES),
más la licencia de CPython. Si cambia el contenido del ejecutable, actualiza PACKAGES.
"""
import sys
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "THIRD-PARTY-NOTICES.txt"

# (nombre de distribución, licencia si los metadatos no la indican)
PACKAGES = [
    "fastapi", "starlette", "pydantic", "pydantic_core", "annotated-types", "annotated-doc",
    "typing_extensions", "typing-inspection", "uvicorn", "h11", "httptools", "click", "httpx",
    "httpcore", "anyio", "idna", "certifi", "websockets", "pywebview", "pythonnet", "clr_loader",
    "cffi", "pycparser", "proxy_tools", "bottle", "pyyaml", "python-dotenv", "pillow",
    "opentelemetry-api", "packaging", "setuptools", "pygments", "pefile", "altgraph",
    "pywin32-ctypes", "pyinstaller",
]
LICENSE_OVERRIDE = {
    "certifi": "MPL-2.0", "pyinstaller": "GPL-2.0 + excepción", "clr_loader": "MIT",
    "python-dotenv": "BSD-3-Clause", "setuptools": "MIT", "pefile": "MIT", "pywin32-ctypes": "BSD-3-Clause",
}
SEP = "=" * 78


def license_files(dist):
    files = []
    for f in dist.files or []:
        name = f.name.upper()
        if f.parent.name.endswith(".dist-info") or "licenses" in f.parts:
            if name.startswith(("LICENSE", "LICENCE", "COPYING", "NOTICE", "AUTHORS")):
                files.append(f)
    return files


def describe(dist):
    md = dist.metadata
    name = md["Name"]
    lic = LICENSE_OVERRIDE.get(name.lower()) or md.get("License-Expression") or ""
    if not lic or len(lic) > 80:
        cls = [c.split("::")[-1].strip() for c in md.get_all("Classifier") or [] if c.startswith("License ::")]
        lic = ", ".join(cls) or (lic.splitlines()[0] if lic else "ver texto de licencia")
    url = md.get("Home-page")
    if not url:
        for entry in md.get_all("Project-URL") or []:
            label, _, link = entry.partition(",")
            if label.strip().lower() in ("homepage", "home", "source", "repository", "source code"):
                url = link.strip()
                break
        else:
            entries = md.get_all("Project-URL") or []
            url = entries[0].partition(",")[2].strip() if entries else f"https://pypi.org/project/{name}/"
    return name, dist.version, lic, url


def main():
    out = [
        "AVISOS DE TERCEROS / THIRD-PARTY NOTICES",
        "",
        "pitwall se distribuye bajo licencia MIT (ver LICENSE). El instalador y el ejecutable de",
        "Windows incluyen además los siguientes componentes de terceros, cada uno con su propia",
        "licencia. Se reproducen sus avisos de copyright y licencia tal y como exigen.",
        "Archivo generado con packaging/third_party_notices.py; no editar a mano.",
        "",
        "Microsoft Edge WebView2 no se incluye: lo proporciona Windows o se instala aparte.",
        "",
        SEP, "RESUMEN", SEP, "",
        f"{'Componente':<24}{'Versión':<16}{'Licencia':<34}URL",
        f"{'CPython':<24}{sys.version.split()[0]:<16}{'PSF License':<34}https://www.python.org",
    ]
    blocks = []
    for pkg in PACKAGES:
        try:
            dist = metadata.distribution(pkg)
        except metadata.PackageNotFoundError:
            print(f"AVISO: {pkg} no está instalado; se omite", file=sys.stderr)
            continue
        name, ver, lic, url = describe(dist)
        out.append(f"{name:<24}{ver:<16}{lic[:33]:<34}{url}")
        texts = []
        for f in license_files(dist):
            try:
                texts.append((f.name, f.locate().read_bytes().decode("utf-8", "replace").strip()))
            except OSError:
                pass
        blocks.append((name, ver, lic, url, texts))
    out.append(f"{'PyInstaller bootloader':<24}{'(= pyinstaller)':<16}{'GPL-2.0 + excepción':<34}https://pyinstaller.org")
    out += ["", ""]

    py_lic = Path(sys.base_prefix) / "LICENSE.txt"
    out += [SEP, f"CPython {sys.version.split()[0]} - PSF License", "https://www.python.org", SEP, "",
            py_lic.read_text(encoding="utf-8", errors="replace").strip() if py_lic.exists()
            else "Ver https://docs.python.org/3/license.html", "", ""]
    for name, ver, lic, url, texts in blocks:
        out += [SEP, f"{name} {ver} - {lic}", url, SEP, ""]
        if texts:
            for fname, text in texts:
                out += [f"--- {fname} ---", text, ""]
        else:
            out += ["(el paquete instalado no incluye archivo de licencia; ver la URL del proyecto)", ""]
        out.append("")
    out += [SEP, "PyInstaller bootloader", "https://pyinstaller.org", SEP, "",
            "El ejecutable arranca con el bootloader de PyInstaller, licenciado bajo GPL-2.0 con una",
            "excepción que permite distribuir programas empaquetados con cualquier licencia. El texto",
            "completo (COPYING.txt) figura arriba, en la sección de pyinstaller.", ""]
    OUT.write_text("\n".join(out).replace("\r\n", "\n"), encoding="utf-8", newline="\n")
    print(f"Escrito {OUT} ({OUT.stat().st_size // 1024} KB, {len(blocks)} paquetes)")


if __name__ == "__main__":
    main()
