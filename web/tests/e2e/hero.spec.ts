import { expect, test, type Page } from '@playwright/test';

/**
 * Fase 2 — intro, hero vivo e identidad.
 *
 * Contrato de DOM (index.html):
 * - #intro: overlay del semáforo con exactamente 5 elementos .light. Al terminar (≤ 1,8 s) o al pulsar
 *   cualquier tecla / clic queda oculto (no visible) y <html> recibe la clase `intro-done`.
 *   Sin JS o con prefers-reduced-motion nunca se ve.
 * - #hero-tower: mini-torre. Atributo data-lap = vuelta mostrada. Hijos directos con [data-no][data-pos], 10 filas,
 *   en el DOM ordenadas por data-pos 1..10, cada una contiene el código de 3 letras del piloto.
 * - #hero-lap: texto "Vuelta N/70" (o "Vuelta N / 70").
 * - #hero-track: pill del estado de pista (texto en español).
 * - #hero-radio: mensaje de radio (aviso real de hero.json).
 */

interface Hero {
  drivers: Record<string, { code: string }>;
  laps: Array<{ lap: number; top: Array<[number, number, unknown, unknown]> }>;
  alerts: Array<{ text: string }>;
}

async function heroData(page: Page): Promise<Hero> {
  const r = await page.request.get('/demo/hero.json');
  expect(r.ok()).toBe(true);
  return (await r.json()) as Hero;
}

function trackErrors(page: Page): string[] {
  const errors: string[] = [];
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()));
  page.on('pageerror', (e) => errors.push(e.message));
  return errors;
}

async function h1Uncovered(page: Page): Promise<boolean> {
  return page.evaluate(() => {
    const h = document.querySelector('h1')!;
    const r = h.getBoundingClientRect();
    const hit = document.elementFromPoint(r.left + Math.min(40, r.width / 2), r.top + r.height / 2);
    return !!hit && (hit === h || h.contains(hit));
  });
}

test.describe('intro del semáforo', () => {
  test('5 luces, termina sola en ≤ 1,8 s y deja el h1 visible y sin tapar', async ({ page }) => {
    const errors = trackErrors(page);
    await page.goto('/');
    await expect(page.locator('#intro .light')).toHaveCount(5);
    await expect(page.locator('#intro')).toBeHidden({ timeout: 2_300 });
    await expect(page.locator('html')).toHaveClass(/intro-done/);
    await expect(page.locator('h1')).toBeVisible();
    await expect.poll(() => h1Uncovered(page), { timeout: 1_500 }).toBe(true);
    expect(errors).toEqual([]);
  });

  test('una tecla la salta al instante', async ({ page }) => {
    await page.goto('/');
    await page.keyboard.press('Escape');
    await expect(page.locator('#intro')).toBeHidden({ timeout: 500 });
    await expect(page.locator('html')).toHaveClass(/intro-done/);
  });

  test('un clic la salta al instante', async ({ page }) => {
    await page.goto('/');
    await page.mouse.click(300, 300);
    await expect(page.locator('#intro')).toBeHidden({ timeout: 500 });
  });

  test('con reduced-motion no hay intro ni animaciones en el hero', async ({ page }) => {
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.goto('/');
    await expect(page.locator('h1')).toBeVisible({ timeout: 300 });
    await expect(page.locator('#intro')).toBeHidden({ timeout: 300 });
    expect(await h1Uncovered(page)).toBe(true);
    await expect(page.locator('#hero-tower > [data-no]')).toHaveCount(10, { timeout: 5_000 });
    await page.waitForTimeout(3_000);
    const running = await page.evaluate(
      () =>
        document
          .getAnimations()
          .filter((a) => {
            const t = (a.effect as KeyframeEffect | null)?.target;
            return a.playState === 'running' && t instanceof Element && !!t.closest('.hero, #intro');
          }).length,
    );
    expect(running).toBe(0);
  });
});

test('sin JavaScript se lee el hero y no hay intro', async ({ browser }) => {
  const ctx = await browser.newContext({ javaScriptEnabled: false });
  const page = await ctx.newPage();
  await page.goto('/');
  await expect(page.locator('h1')).toBeVisible();
  await expect(page.locator('.cta a').first()).toBeVisible();
  await expect(page.locator('#intro')).toBeHidden();
  expect(await h1Uncovered(page)).toBe(true);
  await ctx.close();
});

test.describe('mini-torre en vivo', () => {
  test.beforeEach(async ({ page }) => {
    await page.goto('/');
    await page.keyboard.press('Escape');
  });

  test('10 filas en orden y coinciden con hero.json en la vuelta mostrada', async ({ page }) => {
    const hero = await heroData(page);
    const tower = page.locator('#hero-tower');
    await expect(tower.locator(':scope > [data-no]')).toHaveCount(10, { timeout: 5_000 });
    for (let i = 0; i < 3; i++) {
      const snap = await tower.evaluate((el) => ({
        lap: Number(el.getAttribute('data-lap')),
        rows: [...el.querySelectorAll(':scope > [data-no]')].map((r) => ({
          no: Number(r.getAttribute('data-no')),
          pos: Number(r.getAttribute('data-pos')),
          text: r.textContent ?? '',
        })),
      }));
      const lap = hero.laps.find((l) => l.lap === snap.lap);
      expect(lap, `data-lap=${snap.lap} existe en hero.json`).toBeTruthy();
      expect(snap.rows.map((r) => r.pos)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
      expect(snap.rows.map((r) => r.no)).toEqual(lap!.top.map((t) => t[1]));
      snap.rows.forEach((r) => expect(r.text).toContain(hero.drivers[String(r.no)].code));
      await expect(page.locator('#hero-lap')).toContainText(new RegExp(`Vuelta\\s*${snap.lap}\\s*/\\s*70`));
      await page.waitForTimeout(1_200);
    }
  });

  test('la carrera avanza sola: la vuelta cambia en ≤ 6 s', async ({ page }) => {
    const tower = page.locator('#hero-tower');
    await expect(tower).toHaveAttribute('data-lap', /\d+/, { timeout: 5_000 });
    const first = await tower.getAttribute('data-lap');
    await expect.poll(() => tower.getAttribute('data-lap'), { timeout: 6_000 }).not.toBe(first);
  });

  test('pill de pista y mensaje de radio con un aviso real', async ({ page }) => {
    const hero = await heroData(page);
    await expect(page.locator('#hero-track')).toHaveText(/\S/, { timeout: 5_000 });
    const texts = hero.alerts.map((a) => a.text);
    await expect
      .poll(
        async () => {
          const txt = (await page.locator('#hero-radio').textContent()) ?? '';
          return texts.some((t) => txt.includes(t));
        },
        { timeout: 15_000 },
      )
      .toBe(true);
  });
});

test('sin saltos de layout (CLS < 0,05) durante la carga del hero', async ({ page }) => {
  await page.addInitScript(() => {
    (window as unknown as { __cls: number }).__cls = 0;
    new PerformanceObserver((list) => {
      for (const e of list.getEntries() as Array<PerformanceEntry & { value: number; hadRecentInput: boolean }>)
        if (!e.hadRecentInput) (window as unknown as { __cls: number }).__cls += e.value;
    }).observe({ type: 'layout-shift', buffered: true });
  });
  await page.goto('/');
  await page.waitForTimeout(5_000);
  const cls = await page.evaluate(() => (window as unknown as { __cls: number }).__cls);
  expect(cls).toBeLessThan(0.05);
});

test.describe('identidad', () => {
  test('favicon SVG, og:image 1200×630 y tarjeta grande', async ({ page }) => {
    await page.goto('/');
    const icon = await page.locator('link[rel="icon"]').first().getAttribute('href');
    expect(icon).toBeTruthy();
    const ir = await page.request.get(new URL(icon!, page.url()).href);
    expect(ir.status()).toBe(200);
    expect(ir.headers()['content-type']).toContain('svg');

    const og = await page.locator('meta[property="og:image"]').getAttribute('content');
    expect(og).toMatch(/^https:\/\/.+\/og-image\.png$/);
    const png = await (await page.request.get('/og-image.png')).body();
    expect(png.subarray(1, 4).toString('ascii')).toBe('PNG');
    expect(png.readUInt32BE(16)).toBe(1200);
    expect(png.readUInt32BE(20)).toBe(630);
    expect(png.length).toBeLessThan(300 * 1024);
    await expect(page.locator('meta[name="twitter:card"]')).toHaveAttribute('content', 'summary_large_image');
    await expect(page.locator('meta[name="theme-color"]')).toHaveAttribute('content', /^#/);
  });

  test('fuentes propias cargadas y ninguna petición a otro dominio', async ({ page }) => {
    const external: string[] = [];
    page.on('request', (r) => {
      const u = new URL(r.url());
      if (!['127.0.0.1', 'localhost'].includes(u.hostname) && u.protocol.startsWith('http')) external.push(r.url());
    });
    await page.goto('/');
    await page.waitForLoadState('networkidle');
    const fonts = await page.evaluate(async () => {
      await document.fonts.ready;
      const h1 = getComputedStyle(document.querySelector('h1')!).fontFamily;
      const mono = getComputedStyle(document.querySelector('.mono')!).fontFamily;
      return { h1, mono, inter: document.fonts.check('700 32px "Inter Variable"'), jb: document.fonts.check('16px "JetBrains Mono Variable"') };
    });
    expect(fonts.h1).toContain('Inter');
    expect(fonts.mono).toContain('JetBrains Mono');
    expect(fonts.inter).toBe(true);
    expect(fonts.jb).toBe(true);
    expect(external).toEqual([]);
  });

  test('el hero no descarga el JSON grande de la demo', async ({ page }) => {
    const big: string[] = [];
    page.on('request', (r) => r.url().includes('2024-canada.json') && big.push(r.url()));
    await page.goto('/');
    await page.waitForTimeout(4_000);
    expect(big).toEqual([]);
  });
});
