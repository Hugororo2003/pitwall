/** Capturas de revisión del hero (intro y estado final) en escritorio y móvil. Requiere `vite preview` en :4173. */
import { mkdirSync } from 'node:fs';
import { chromium } from '@playwright/test';

const out = 'test-results/shots';
mkdirSync(out, { recursive: true });
const browser = await chromium.launch();
for (const [name, w, h] of [['desktop', 1440, 900], ['mobile', 390, 844]] as const) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  await page.goto('http://127.0.0.1:4173/');
  await page.waitForTimeout(700);
  await page.screenshot({ path: `${out}/${name}-intro.png` });
  await page.waitForTimeout(2600);
  await page.screenshot({ path: `${out}/${name}-hero.png` });
  await page.waitForTimeout(24000);
  await page.screenshot({ path: `${out}/${name}-hero-lap.png` });
  await page.screenshot({ path: `${out}/${name}-full.png`, fullPage: true });
  await ctx.close();
}
await browser.close();
