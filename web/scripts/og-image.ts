/**
 * Genera `public/og-image.png` (1200x630) renderizando una tarjeta HTML con Chromium de Playwright.
 * Uso: `npm run og-image`. Las tipografías se incrustan desde node_modules (sin red).
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromium } from '@playwright/test';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const font = (pkg: string, file: string): string =>
  readFileSync(resolve(root, 'node_modules/@fontsource-variable', pkg, 'files', file)).toString('base64');

interface Hero {
  drivers: Record<string, { code: string; colour: string }>;
  laps: Array<{ lap: number; top: Array<[number, number, number | string | null, string | null]> }>;
}
const hero = JSON.parse(readFileSync(resolve(root, 'public/demo/hero.json'), 'utf8')) as Hero;
const lap = hero.laps.find((l) => l.lap === 41) ?? hero.laps[Math.floor(hero.laps.length / 2)];
const TYRE: Record<string, [string, string, string]> = {
  SOFT: ['S', '#d31f14', '#fff'],
  MEDIUM: ['M', '#fff200', '#111'],
  HARD: ['H', '#fff', '#111'],
  INTERMEDIATE: ['I', '#43b02a', '#0b0d10'],
  WET: ['W', '#0067ad', '#fff'],
};
const gapTxt = (g: number | string | null, pos: number): string =>
  pos === 1 ? 'LÍDER' : typeof g === 'number' ? `+${g.toFixed(3)}` : g === null ? '—' : `+${String(g).replace(/\D/g, '')} V`;

const rows = lap.top
  .slice(0, 8)
  .map(([pos, no, gap, tyre]) => {
    const d = hero.drivers[String(no)];
    const t = tyre ? TYRE[tyre] : undefined;
    return `<div class="r${pos === 1 ? ' p1' : ''}"><span class="pos">${pos}</span><i style="background:${d.colour}"></i><b>${d.code}</b><em>${gapTxt(gap, pos)}</em><u style="background:${t?.[1] ?? '#1d232b'};color:${t?.[2] ?? '#9aa3b0'}">${t?.[0] ?? '·'}</u></div>`;
  })
  .join('');

const html = `<!doctype html><html><head><meta charset="utf-8"><style>
@font-face{font-family:Inter;font-weight:100 900;src:url(data:font/woff2;base64,${font('inter', 'inter-latin-wght-normal.woff2')}) format('woff2')}
@font-face{font-family:JB;font-weight:100 800;src:url(data:font/woff2;base64,${font('jetbrains-mono', 'jetbrains-mono-latin-wght-normal.woff2')}) format('woff2')}
*{box-sizing:border-box;margin:0}
body{width:1200px;height:630px;overflow:hidden;background:#0d0f12;color:#e8eaed;font-family:Inter,sans-serif;position:relative}
.bg{position:absolute;inset:0;background:radial-gradient(760px 460px at 92% 0%,rgba(225,6,0,.28),transparent 62%),linear-gradient(rgba(255,255,255,.035) 1px,transparent 1px) 0 0/100% 48px,linear-gradient(90deg,rgba(255,255,255,.035) 1px,transparent 1px) 0 0/48px 100%,repeating-linear-gradient(0deg,rgba(0,0,0,.22) 0 1px,transparent 1px 3px)}
.bar{position:absolute;left:0;top:0;right:0;height:6px;background:#e10600}
.l{position:absolute;left:72px;top:64px;width:560px}
.brand{font:700 30px JB;display:flex;align-items:center;gap:14px}
.brand span{width:18px;height:18px;border-radius:5px;background:#e10600;box-shadow:0 0 22px rgba(225,6,0,.8)}
.tag{font:600 15px JB;letter-spacing:.22em;color:#ff4d47;margin-top:78px}
h1{font-size:68px;line-height:1.04;letter-spacing:-.035em;font-weight:800;margin-top:20px}
h1 b{color:#ff4d47}
p{font-size:25px;color:#9aa3b0;line-height:1.45;margin-top:26px;max-width:520px}
.card{position:absolute;right:64px;top:70px;width:420px;border:1px solid #2a313b;border-radius:18px;background:linear-gradient(#1d232b,#12161b);box-shadow:0 40px 90px rgba(0,0,0,.65);overflow:hidden;padding-bottom:12px}
.card:before{content:'';display:block;height:3px;background:linear-gradient(90deg,#e10600,rgba(225,6,0,.1))}
.h{display:flex;justify-content:space-between;align-items:center;padding:18px 22px 12px;font:600 14px JB;color:#9aa3b0;letter-spacing:.1em}
.h b{color:#fff;font:700 18px Inter;letter-spacing:-.01em}
.h em{font-style:normal;color:#34d399;border:1px solid rgba(52,211,153,.4);background:rgba(52,211,153,.1);padding:6px 12px;border-radius:99px;font-size:12px}
.r{display:grid;grid-template-columns:30px 5px 62px 1fr 26px;gap:14px;align-items:center;height:50px;margin:0 12px;padding:0 10px;border-radius:9px}
.r:nth-child(even){background:rgba(255,255,255,.03)}
.pos{font:700 16px JB;display:grid;place-items:center;height:28px;border-radius:6px;background:#1d232b}
.p1 .pos{background:#e10600;color:#fff}
.r i{height:26px;border-radius:3px}
.r b{font:700 21px JB;letter-spacing:.06em;color:#fff}
.r em{font:500 18px JB;color:#9aa3b0;text-align:right;font-style:normal}
.r u{width:26px;height:26px;border-radius:50%;display:grid;place-items:center;font:700 14px JB;text-decoration:none}
.foot{position:absolute;left:72px;bottom:44px;font:500 18px JB;color:#6c7684;letter-spacing:.04em}
</style></head><body><div class="bg"></div><div class="bar"></div>
<div class="l"><div class="brand"><span></span>pitwall</div><div class="tag">PIT WALL · EN DIRECTO</div>
<h1>Tu ingeniero de carrera de F1, <b>en tu PC</b>.</h1><p>Tiempos en directo y avisos de estrategia mientras ves la carrera.</p></div>
<div class="card"><div class="h"><div><div>GP DE CANADÁ 2024</div><b>Vuelta ${lap.lap}/70</b></div><em>VERDE</em></div>${rows}</div>
<div class="foot">pitwall-f1-es.vercel.app · gratis · código abierto</div></body></html>`;

const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
await page.setContent(html);
await page.evaluate(() => document.fonts.ready);
writeFileSync(resolve(root, 'public/og-image.png'), await page.screenshot({ type: 'png' }));
await browser.close();
console.log('public/og-image.png generado');
