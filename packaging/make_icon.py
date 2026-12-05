"""Build packaging/pitwall.ico from web/public/favicon.svg.

Pillow cannot read SVG, so the SVG is rendered to a 256px PNG with the Chromium that
Playwright already installs for the web project (needs `npm install` in web/).
Usage: .venv/Scripts/python packaging/make_icon.py
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SVG = ROOT / "web" / "public" / "favicon.svg"
ICO = Path(__file__).resolve().parent / "pitwall.ico"
SIZES = [(s, s) for s in (16, 24, 32, 48, 64, 128, 256)]

RENDER_JS = """
const { chromium } = require('@playwright/test');
const fs = require('fs');
(async () => {
  const [svgPath, pngPath] = process.argv.slice(2);
  const svg = fs.readFileSync(svgPath, 'utf8');
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 256, height: 256 } });
  await page.setContent('<style>html,body{margin:0;background:transparent}svg{display:block;width:256px;height:256px}</style>' + svg);
  await page.screenshot({ path: pngPath, omitBackground: true, clip: { x: 0, y: 0, width: 256, height: 256 } });
  await browser.close();
})();
"""


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        png = Path(tmp) / "icon256.png"
        script = ROOT / "web" / "_render_icon.cjs"
        script.write_text(RENDER_JS, encoding="utf-8")
        try:
            subprocess.run(["node", script.name, str(SVG), str(png)], cwd=ROOT / "web", check=True,
                           shell=True)
        finally:
            script.unlink(missing_ok=True)
        Image.open(png).convert("RGBA").save(ICO, format="ICO", sizes=SIZES)
    print(f"Wrote {ICO}")


if __name__ == "__main__":
    main()
