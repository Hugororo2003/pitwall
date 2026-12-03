import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

/** Fase 4 — calidad, responsive, accesibilidad y peso. */

const WIDTHS = [360, 390, 768, 1280, 1920];

for (const w of WIDTHS) {
  test(`sin scroll horizontal a ${w}px (arriba, a mitad y abajo)`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: w < 800 ? 780 : 900 });
    await page.goto('/');
    await page.keyboard.press('Escape');
    for (const f of [0, 0.5, 1]) {
      await page.evaluate((f) => window.scrollTo(0, f * document.documentElement.scrollHeight), f);
      await page.waitForTimeout(300);
      const over = await page.evaluate(() => {
        const vw = document.documentElement.clientWidth;
        const bad = [...document.querySelectorAll<HTMLElement>('body *')]
          .filter((el) => {
            const r = el.getBoundingClientRect();
            return r.width > 0 && (r.right > vw + 1 || r.left < -1) && !el.closest('[aria-hidden="true"], .sr-only, .skip, iframe');
          })
          .slice(0, 5)
          .map((el) => `${el.tagName.toLowerCase()}#${el.id}.${el.className}`);
        return { sw: document.documentElement.scrollWidth, vw, bad };
      });
      expect(over.sw, `scrollWidth a ${w}px`).toBeLessThanOrEqual(over.vw);
      expect(over.bad, `elementos fuera de pantalla a ${w}px`).toEqual([]);
    }
    await page.evaluate(() => window.scrollTo(0, 0));
    await page.screenshot({ path: `test-results/shots/landing-${w}.png`, fullPage: true });
  });
}

test('axe: sin violaciones serias ni críticas (tras la intro y al final)', async ({ page }) => {
  await page.goto('/');
  await page.keyboard.press('Escape');
  await page.waitForTimeout(1_000);
  const top = await new AxeBuilder({ page }).exclude('iframe').analyze();
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await page.waitForTimeout(1_000);
  const bottom = await new AxeBuilder({ page }).exclude('iframe').analyze();
  const bad = [...top.violations, ...bottom.violations]
    .filter((v) => v.impact === 'serious' || v.impact === 'critical')
    .map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`);
  expect(bad).toEqual([]);
});

test('axe: también durante la intro', async ({ page }) => {
  await page.goto('/');
  const r = await new AxeBuilder({ page }).exclude('iframe').analyze();
  expect(r.violations.filter((v) => v.impact === 'critical').map((v) => v.id)).toEqual([]);
});

test('estructura: un h1, encabezados sin saltos, lang, título y descripción', async ({ page }) => {
  await page.goto('/');
  await expect(page.locator('h1')).toHaveCount(1);
  const levels = await page.locator('main h1, main h2, main h3, main h4').evaluateAll((hs) => hs.map((h) => Number(h.tagName[1])));
  for (let i = 1; i < levels.length; i++) expect(levels[i] - levels[i - 1], `salto de h${levels[i - 1]} a h${levels[i]}`).toBeLessThanOrEqual(1);
  await expect(page.locator('html')).toHaveAttribute('lang', 'es');
  expect((await page.title()).length).toBeGreaterThan(10);
  const desc = await page.locator('meta[name="description"]').getAttribute('content');
  expect(desc!.length).toBeGreaterThan(50);
  await expect(page.locator('link[rel="canonical"]')).toHaveAttribute('href', /^https:\/\//);
});

test('enlaces externos con rel=noopener y todos los enlaces internos responden', async ({ page }) => {
  await page.goto('/');
  const links = await page.locator('a[href]').evaluateAll((as) => as.map((a) => ({ href: (a as HTMLAnchorElement).href, rel: a.getAttribute('rel') ?? '' })));
  for (const l of links) {
    const u = new URL(l.href);
    if (u.origin !== new URL(page.url()).origin) {
      expect(l.rel, l.href).toContain('noopener');
    } else if (!u.hash || u.pathname !== '/') {
      expect((await page.request.get(l.href)).status(), l.href).toBe(200);
    }
  }
});

test('peso: JS+CSS ≤ 60 KB y fuentes ≤ 120 KB transferidos; el JSON grande solo al llegar a la demo', async ({ page }) => {
  const sizes = { code: 0, font: 0 };
  const bigJson: string[] = [];
  const client = await page.context().newCDPSession(page);
  await client.send('Network.enable');
  const types = new Map<string, string>();
  client.on('Network.responseReceived', (e) => types.set(e.requestId, e.type));
  client.on('Network.loadingFinished', (e) => {
    const t = types.get(e.requestId);
    if (t === 'Script' || t === 'Stylesheet') sizes.code += e.encodedDataLength;
    if (t === 'Font') sizes.font += e.encodedDataLength;
  });
  page.on('request', (r) => r.url().includes('2024-canada.json') && bigJson.push(r.url()));
  await page.goto('/');
  await page.keyboard.press('Escape');
  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(1_000);
  expect(sizes.code, 'bytes JS+CSS').toBeLessThanOrEqual(60 * 1024);
  expect(sizes.font, 'bytes de fuentes').toBeLessThanOrEqual(120 * 1024);
  expect(bigJson).toEqual([]);
  await page.locator('#demo iframe').scrollIntoViewIfNeeded();
  await expect.poll(() => bigJson.length, { timeout: 10_000 }).toBeGreaterThan(0);
});

test('el panel demo no ha cambiado de comportamiento', async ({ page }) => {
  await page.goto('/app.html');
  await page.keyboard.press('Escape');
  await expect(page.locator('#tower tr')).toHaveCount(20, { timeout: 15_000 });
  await page.locator('#pause').click();
  await expect(page.locator('#pause')).toHaveText('Reanudar');
  await page.locator('[data-speed="30x"]').click();
  await expect(page.locator('[data-speed="30x"]')).toHaveClass(/active/);
});
