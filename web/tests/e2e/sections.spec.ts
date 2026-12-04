import { expect, test, type Page } from '@playwright/test';

/**
 * Fase 3 — secciones de la landing.
 *
 * Contrato de DOM (index.html):
 * - section#carrera: "Canadá 2024 en un scroll". Alta (≥ 250vh) con un bloque sticky dentro. El progreso de scroll
 *   p = (scrollY - top) / (alto - innerHeight), recortado a [0,1], decide la vuelta mostrada.
 *     #story-lap      texto "Vuelta N" (o "Vuelta N/70"); y section#carrera[data-lap="N"]
 *     #story-track    pill de estado de pista (texto en español)
 *     #story-feed     lista (ul/ol) con los avisos reales que se han disparado hasta esa vuelta (li), el más nuevo primero
 * - #cifras: elementos [data-stat="laps|alerts|tyreChanges|safetyCars|positionsGained"]; al verse cuentan hasta el valor
 *   de hero.json.stats (solo dígitos, p. ej. "70").
 * - #que-hace: ≥ 7 .alert-card, cada una con un <svg aria-hidden="true">, un <h3> y un .alert-example con el texto de
 *   un aviso real de hero.json. Si hay speechSynthesis, cada tarjeta tiene button.listen ("Escuchar") que lee el ejemplo.
 * - #como-funciona: diagrama animado + lista ordenada accesible de 5 pasos (Datos, Estado, Estrategia, Alertas, Panel).
 * - #demo: sigue el iframe src="/app.html" loading="lazy".
 * - #usalo: cada <pre> tiene un button.copy que copia el comando y pasa a decir "Copiado".
 * - #read-progress: barra de progreso de lectura (aria-hidden), escala X ≈ 0 arriba y ≈ 1 abajo.
 */

interface Hero {
  stats: Record<string, number>;
  alerts: Array<{ text: string; lap: number }>;
  meta: { totalLaps: number };
}
async function heroData(page: Page): Promise<Hero> {
  return (await (await page.request.get('/demo/hero.json')).json()) as Hero;
}

async function open(page: Page): Promise<void> {
  await page.goto('/');
  await page.keyboard.press('Escape'); // salta la intro
}

async function scrollStory(page: Page, p: number): Promise<number> {
  // La historia necesita hero.json cargado (clase .ready); y en máquinas lentas (CI) la altura de la
  // sección puede cambiar mientras carga: se repite el scroll hasta que la vuelta deja de cambiar.
  await page.locator('#carrera.ready').waitFor();
  const read = async () => Number(await page.locator('#carrera').getAttribute('data-lap'));
  let prev = -1;
  let lap = -2;
  for (let i = 0; i < 25 && lap !== prev; i++) {
    prev = lap;
    await page.evaluate((p) => {
      const s = document.querySelector<HTMLElement>('#carrera')!;
      const top = s.getBoundingClientRect().top + scrollY;
      window.scrollTo(0, top + p * (s.offsetHeight - innerHeight));
    }, p);
    await page.waitForTimeout(300);
    lap = await read();
  }
  return lap;
}

test.describe('Canadá 2024 en un scroll', () => {
  test('el scroll avanza la carrera de forma monótona hasta la última vuelta', async ({ page }) => {
    await open(page);
    const height = await page.locator('#carrera').evaluate((s) => (s as HTMLElement).offsetHeight / innerHeight);
    expect(height).toBeGreaterThanOrEqual(2.5);
    const sticky = await page.locator('#story-lap').evaluate((el) => {
      for (let n: Element | null = el; n; n = n.parentElement) if (getComputedStyle(n).position === 'sticky') return true;
      return false;
    });
    expect(sticky).toBe(true);

    const laps: number[] = [];
    for (const p of [0, 0.25, 0.5, 0.75, 1]) laps.push(await scrollStory(page, p));
    expect(laps[0]).toBeLessThanOrEqual(3);
    expect(laps[2]).toBeGreaterThanOrEqual(25);
    expect(laps[2]).toBeLessThanOrEqual(45);
    expect(laps[4]).toBe(70);
    for (let i = 1; i < laps.length; i++) expect(laps[i]).toBeGreaterThanOrEqual(laps[i - 1]);
    await expect(page.locator('#story-lap')).toContainText('70');
  });

  test('en la vuelta de la SC el pill lo dice, y el feed tiene avisos reales de vueltas ≤ la actual', async ({ page }) => {
    const hero = await heroData(page);
    await open(page);
    let lap = 0;
    for (let p = 0.3; p <= 0.45; p += 0.01) {
      lap = await scrollStory(page, p);
      if (lap >= 26) break;
    }
    expect(lap).toBeGreaterThanOrEqual(25);
    expect(lap).toBeLessThanOrEqual(30);
    await expect(page.locator('#story-track')).toContainText(/safety car/i);
    const items = await page.locator('#story-feed li').allTextContents();
    expect(items.length).toBeGreaterThan(0);
    for (const t of items) {
      const match = hero.alerts.find((a) => t.includes(a.text));
      expect(match, `aviso real: ${t}`).toBeTruthy();
      expect(match!.lap).toBeLessThanOrEqual(lap);
    }
  });

  test('vuelve atrás al subir', async ({ page }) => {
    await open(page);
    expect(await scrollStory(page, 1)).toBe(70);
    expect(await scrollStory(page, 0.1)).toBeLessThan(20);
  });
});

test('cifras: cuentan hasta los valores reales de hero.json', async ({ page }) => {
  const hero = await heroData(page);
  await open(page);
  await page.locator('#cifras').scrollIntoViewIfNeeded();
  for (const key of ['laps', 'alerts', 'tyreChanges', 'safetyCars', 'positionsGained']) {
    const el = page.locator(`#cifras [data-stat="${key}"]`);
    await expect(el).toBeVisible();
    await expect.poll(async () => ((await el.textContent()) ?? '').replace(/\D/g, ''), { timeout: 4_000 }).toBe(String(hero.stats[key]));
  }
});

test('cifras: sin JS muestran ya el valor final', async ({ browser, page }) => {
  const hero = await heroData(page);
  const ctx = await browser.newContext({ javaScriptEnabled: false });
  const p = await ctx.newPage();
  await p.goto('/');
  for (const key of ['laps', 'alerts', 'safetyCars'])
    expect(((await p.locator(`#cifras [data-stat="${key}"]`).textContent()) ?? '').replace(/\D/g, '')).toBe(String(hero.stats[key]));
  await ctx.close();
});

test.describe('tarjetas de avisos', () => {
  test('≥ 7 tarjetas con icono decorativo, título y ejemplo real', async ({ page }) => {
    const hero = await heroData(page);
    await open(page);
    const cards = page.locator('#que-hace .alert-card');
    expect(await cards.count()).toBeGreaterThanOrEqual(7);
    for (const card of await cards.all()) {
      await expect(card.locator('svg[aria-hidden="true"]').first()).toBeAttached();
      await expect(card.locator('h3')).toHaveText(/\S/);
      const ex = ((await card.locator('.alert-example').textContent()) ?? '').trim();
      expect(hero.alerts.some((a) => ex.includes(a.text)), `ejemplo real: ${ex}`).toBe(true);
    }
  });

  test('"Escuchar" lee el ejemplo con voz es-ES', async ({ page }) => {
    await page.addInitScript(() => {
      const said: Array<{ text: string; lang: string }> = [];
      (window as unknown as { __said: typeof said }).__said = said;
      window.speechSynthesis.speak = (u: SpeechSynthesisUtterance) => void said.push({ text: u.text, lang: u.lang });
    });
    await open(page);
    const card = page.locator('#que-hace .alert-card').first();
    const btn = card.locator('button.listen');
    await btn.scrollIntoViewIfNeeded();
    await expect(btn).toHaveText(/Escuchar/);
    await btn.click();
    const said = await page.evaluate(() => (window as unknown as { __said: Array<{ text: string; lang: string }> }).__said);
    expect(said).toHaveLength(1);
    expect(said[0].lang).toBe('es-ES');
    const ex = ((await card.locator('.alert-example').textContent()) ?? '').trim();
    expect(ex.replace(/\s+/g, ' ')).toContain(said[0].text.replace(/aproximadamente /g, '~').replace(/\s+/g, ' ').slice(0, 30));
  });

  test('sin speechSynthesis no hay botones Escuchar', async ({ page }) => {
    await page.addInitScript(() => {
      // @ts-expect-error simulamos un navegador sin síntesis de voz
      delete window.speechSynthesis;
      Object.defineProperty(window, 'speechSynthesis', { value: undefined, configurable: true });
    });
    await open(page);
    await expect(page.locator('#que-hace button.listen:visible')).toHaveCount(0);
  });
});

test('cómo funciona: 5 pasos accesibles en orden', async ({ page }) => {
  await open(page);
  const items = page.locator('#como-funciona').getByRole('listitem');
  await expect(items).toHaveCount(5);
  const texts = await items.allTextContents();
  ['Datos', 'Estado', 'Estrategia', 'Alertas', 'Panel'].forEach((w, i) => expect(texts[i]).toContain(w));
});

test('demo: el iframe sigue siendo lazy y al verlo carga el panel con 20 pilotos', async ({ page }) => {
  await open(page);
  const iframe = page.locator('#demo iframe');
  await expect(iframe).toHaveAttribute('src', '/app.html');
  await expect(iframe).toHaveAttribute('loading', 'lazy');
  await iframe.scrollIntoViewIfNeeded();
  await expect(page.frameLocator('#demo iframe').locator('#tower tr')).toHaveCount(20, { timeout: 15_000 });
});

test('copiar comandos al portapapeles', async ({ page, context }) => {
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await open(page);
  const pres = page.locator('#usalo pre');
  expect(await pres.count()).toBeGreaterThanOrEqual(2);
  for (const pre of await pres.all()) {
    const code = ((await pre.locator('code').textContent()) ?? '').trim();
    const btn = pre.locator('xpath=..').locator('button.copy').first();
    await btn.scrollIntoViewIfNeeded();
    await btn.click();
    await expect(btn).toContainText('Copiado');
    expect((await page.evaluate(() => navigator.clipboard.readText())).trim()).toBe(code);
  }
});

test('nav: todos los anchors existen y el de la sección visible queda marcado', async ({ page }) => {
  await open(page);
  const hrefs = await page.locator('.nav a[href^="#"]').evaluateAll((as) => as.map((a) => a.getAttribute('href')!));
  expect(hrefs.length).toBeGreaterThanOrEqual(4);
  for (const h of hrefs.filter((h) => h !== '#top')) {
    await expect(page.locator(h)).toBeAttached();
    await page.locator(h).scrollIntoViewIfNeeded();
    await page.evaluate((h) => document.querySelector(h)!.scrollIntoView({ block: 'start' }), h);
    await page.waitForTimeout(400);
    if (h === '#carrera') continue; // sección alta: el marcado puede depender del sticky
    await expect(page.locator(`.nav a[href="${h}"]`)).toHaveAttribute('aria-current', /.*/);
  }
});

test('barra de progreso de lectura', async ({ page }) => {
  await open(page);
  const bar = page.locator('#read-progress');
  await expect(bar).toHaveAttribute('aria-hidden', 'true');
  const scale = () =>
    bar.evaluate((el) => {
      const t = getComputedStyle(el).transform;
      if (t === 'none') return el.getBoundingClientRect().width / innerWidth;
      return new DOMMatrixReadOnly(t).a;
    });
  expect(await scale()).toBeLessThan(0.1);
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await expect.poll(scale, { timeout: 2_000 }).toBeGreaterThan(0.95);
});

test('contenido: ejemplos de avisos en español y cifras sin etiquetas engañosas', async ({ page }) => {
  await open(page);
  const examples = await page.locator('#que-hace .alert-example').allTextContents();
  for (const ex of examples) expect(ex, `ejemplo en inglés: ${ex}`).not.toMatch(/\b(stewards|involving|investigation|incident|noted|reviewed|under|car \d+)\b/i);
  // positionsGained incluye posiciones ganadas en paradas: no son "adelantamientos"
  const stat = page.locator('#cifras [data-stat="positionsGained"]').locator('xpath=ancestor::*[self::li or self::div][1]');
  await expect(stat).not.toContainText(/adelantamiento/i);
});

test('vídeo de presentación: sección antes de #demo, sin autoplay y con créditos', async ({ page }) => {
  await open(page);
  const order = await page.evaluate(() => {
    const ids = [...document.querySelectorAll('main > section')].map((s) => s.id);
    return [ids.indexOf('video'), ids.indexOf('demo')];
  });
  expect(order[0]).toBeGreaterThanOrEqual(0);
  expect(order[0]).toBe(order[1] - 1);
  const v = page.locator('#video video');
  await expect(v).toHaveAttribute('controls', '');
  await expect(v).toHaveAttribute('preload', 'none');
  await expect(v).toHaveAttribute('poster', '/media/pitwall-promo-poster.jpg');
  await expect(v).toHaveAttribute('aria-label', /pitwall/);
  expect(await v.getAttribute('autoplay')).toBeNull();
  await expect(v.locator('source')).toHaveAttribute('src', '/media/pitwall-promo.mp4');
  await expect(v.locator('source')).toHaveAttribute('type', 'video/mp4');
  await expect(page.locator('#video .video-credits')).toContainText('Música:');
  await expect(page.locator('#video h2')).toContainText('54 segundos');
  expect(await v.evaluate((el: HTMLVideoElement) => el.paused)).toBe(true);
});

test('vídeo de presentación: el MP4 y la portada se sirven de verdad y los créditos cumplen CC BY', async ({ page, request }) => {
  await open(page);
  const mp4 = await request.get('/media/pitwall-promo.mp4');
  expect(mp4.status()).toBe(200);
  expect(mp4.headers()['content-type']).toContain('video/mp4');
  const bytes = (await mp4.body()).length;
  expect(bytes).toBeGreaterThan(2_000_000); // no es un placeholder
  expect(bytes).toBeLessThan(10_000_000); // cabe en el límite de GitHub y no lastra la web
  const poster = await page.evaluate(
    () =>
      new Promise<[number, number]>((ok, ko) => {
        const img = new Image();
        img.onload = () => ok([img.naturalWidth, img.naturalHeight]);
        img.onerror = () => ko(new Error('la portada no carga'));
        img.src = (document.querySelector('#video video') as HTMLVideoElement).poster;
      }),
  );
  expect(poster).toEqual([1280, 720]);
  const credits = page.locator('#video .video-credits');
  await expect(credits).toContainText('Misuse');
  await expect(credits).toContainText('Kevin MacLeod');
  await expect(credits.locator('a[href*="creativecommons.org/licenses/by/4.0"]')).toHaveCount(1);
  await expect(credits).not.toContainText('CREDITO_MUSICA');
});
