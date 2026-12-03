// Fase 4 — puerta de Lighthouse (móvil) sobre el build demo ya servido en http://127.0.0.1:4173.
// Uso: npm run build:demo && npx vite preview --mode demo --port 4173 --host 127.0.0.1  (en otra terminal)
//      node tests/lighthouse.mjs
import { chromium } from '@playwright/test';
import { launch } from 'chrome-launcher';
import lighthouse from 'lighthouse';

const URL = process.env.LH_URL ?? 'http://127.0.0.1:4173/';
const MIN = { performance: 0.9, accessibility: 1, 'best-practices': 0.95, seo: 1 };

const chrome = await launch({ chromePath: chromium.executablePath(), chromeFlags: ['--headless=new', '--no-sandbox'] });
try {
  const { lhr } = await lighthouse(URL, { port: chrome.port, output: 'json', logLevel: 'error' });
  let ok = true;
  for (const [cat, min] of Object.entries(MIN)) {
    const score = lhr.categories[cat].score;
    const pass = score >= min;
    ok &&= pass;
    console.log(`${pass ? 'OK  ' : 'FAIL'} ${cat}: ${Math.round(score * 100)} (mín ${min * 100})`);
    if (!pass)
      for (const ref of lhr.categories[cat].auditRefs) {
        const a = lhr.audits[ref.id];
        if (ref.weight > 0 && a.score !== null && a.score < 1) console.log(`       - ${a.id}: ${a.displayValue ?? a.score}`);
      }
  }
  process.exitCode = ok ? 0 : 1;
} finally {
  await chrome.kill();
}
