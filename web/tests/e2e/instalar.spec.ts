import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

/** Guía de instalación (instalar.html). */

test('estructura: un h1, encabezados sin saltos, lang, título y descripción', async ({ page }) => {
  await page.goto('/instalar.html');
  await expect(page.locator('h1')).toHaveCount(1);
  const levels = await page.locator('main h1, main h2, main h3, main h4').evaluateAll((hs) => hs.map((h) => Number(h.tagName[1])));
  for (let i = 1; i < levels.length; i++) expect(levels[i] - levels[i - 1], `salto de h${levels[i - 1]} a h${levels[i]}`).toBeLessThanOrEqual(1);
  await expect(page.locator('html')).toHaveAttribute('lang', 'es');
  expect((await page.title()).length).toBeGreaterThan(10);
  const desc = await page.locator('meta[name="description"]').getAttribute('content');
  expect(desc!.length).toBeGreaterThan(50);
  await expect(page.locator('link[rel="canonical"]')).toHaveAttribute('href', /instalar\.html$/);
});

test('contenido: pasos, enlace a la última versión y tabla de problemas', async ({ page }) => {
  await page.goto('/instalar.html');
  await expect(page.locator('ol.steps.guide > li')).toHaveCount(7);
  await expect(page.locator('a[href="https://github.com/Hugororo2003/pitwall/releases/latest"]').first()).toBeVisible();
  await expect(page.locator('#problemas tbody tr')).toHaveCount(7);
  await expect(page.locator('#problemas')).toContainText('sesión de F1 en directo');
  await expect(page.locator('#mac-linux')).toContainText('./iniciar.sh');
  await expect(page.locator('a[href="https://github.com/Hugororo2003/pitwall/issues/new/choose"]').first()).toBeVisible();
});

test('enlaces: externos con rel=noopener, internos responden y los anclas existen', async ({ page }) => {
  await page.goto('/instalar.html');
  const links = await page.locator('a[href]').evaluateAll((as) => as.map((a) => ({ href: (a as HTMLAnchorElement).href, rel: a.getAttribute('rel') ?? '' })));
  for (const l of links) {
    const u = new URL(l.href);
    if (u.origin !== new URL(page.url()).origin) {
      expect(l.rel, l.href).toContain('noopener');
    } else if (u.pathname === '/instalar.html' && u.hash) {
      await expect(page.locator(u.hash), l.href).toHaveCount(1);
    } else {
      expect((await page.request.get(l.href)).status(), l.href).toBe(200);
    }
  }
});

test('axe: sin violaciones serias ni críticas', async ({ page }) => {
  await page.goto('/instalar.html');
  const r = await new AxeBuilder({ page }).analyze();
  const bad = r.violations
    .filter((v) => v.impact === 'serious' || v.impact === 'critical')
    .map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(' ')).join(', ')}`);
  expect(bad).toEqual([]);
});

for (const w of [360, 390, 1280]) {
  test(`sin scroll horizontal a ${w}px`, async ({ page }) => {
    await page.setViewportSize({ width: w, height: 780 });
    await page.goto('/instalar.html');
    const over = await page.evaluate(() => {
      const vw = document.documentElement.clientWidth;
      const bad = [...document.querySelectorAll<HTMLElement>('body *')]
        .filter((el) => {
          const r = el.getBoundingClientRect();
          return r.width > 0 && (r.right > vw + 1 || r.left < -1) && !el.closest('.skip');
        })
        .slice(0, 5)
        .map((el) => `${el.tagName.toLowerCase()}#${el.id}.${el.className}`);
      return { sw: document.documentElement.scrollWidth, vw, bad };
    });
    expect(over.sw, `scrollWidth a ${w}px`).toBeLessThanOrEqual(over.vw);
    expect(over.bad).toEqual([]);
  });
}
