/** Capturas de revisión de las secciones (escritorio y móvil) y de varios puntos del scroll de Canadá. Requiere `vite preview` en :4173. */
import { mkdirSync } from 'node:fs';
import { chromium } from '@playwright/test';

const out = 'shots';
mkdirSync(out, { recursive: true });
const browser = await chromium.launch();
for (const [name, w, h] of [['desktop', 1440, 900], ['mobile', 390, 844]] as const) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  await page.goto('http://127.0.0.1:4173/');
  await page.keyboard.press('Escape');
  await page.waitForTimeout(1500);
  await page.screenshot({ path: `${out}/${name}-0-hero.png` });
  const story = async (p: number, tag: string): Promise<void> => {
    await page.evaluate((p) => {
      const s = document.querySelector<HTMLElement>('#carrera')!;
      window.scrollTo(0, s.getBoundingClientRect().top + scrollY + p * (s.offsetHeight - innerHeight));
    }, p);
    await page.waitForTimeout(900);
    await page.screenshot({ path: `${out}/${name}-1-story-${tag}.png` });
  };
  for (const [p, tag] of [[0, 'p00'], [0.2, 'p20'], [0.37, 'p37-sc'], [0.6, 'p60'], [0.78, 'p78-sc2'], [1, 'p100']] as const) await story(p, tag);
  let i = 2;
  for (const id of ['cifras', 'que-hace', 'como-funciona', 'demo', 'usalo']) {
    await page.evaluate((id) => {
      const el = document.getElementById(id)!;
      window.scrollTo(0, el.getBoundingClientRect().top + scrollY - 57);
    }, id);
    await page.waitForTimeout(id === 'demo' ? 3500 : 1800);
    await page.screenshot({ path: `${out}/${name}-${i++}-${id}.png`, fullPage: false });
    if (id === 'que-hace' || id === 'usalo') {
      const el = page.locator('#' + id);
      await el.screenshot({ path: `${out}/${name}-${i - 1}-${id}-full.png` });
    }
  }
  await page.evaluate(() => scrollTo(0, document.documentElement.scrollHeight));
  await page.waitForTimeout(800);
  await page.screenshot({ path: `${out}/${name}-9-footer.png` });
  await ctx.close();
}
await browser.close();
