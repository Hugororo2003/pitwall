import { loadHero } from './hero-data';
import { reducedMotion } from './motion';

const DURATION = 1400;

/** Cifras: el HTML trae ya el valor final (sin JS se ve); con JS cuentan desde 0 al entrar en pantalla. */
export async function initStats(): Promise<void> {
  const root = document.getElementById('cifras');
  if (!root) return;
  const els = [...root.querySelectorAll<HTMLElement>('[data-stat]')];
  const target = new Map(els.map((el) => [el, Number(el.textContent?.replace(/\D/g, '')) || 0]));
  const animate = !reducedMotion() && 'IntersectionObserver' in window;
  if (animate) els.forEach((el) => (el.textContent = '0'));
  const data = await loadHero();
  if (data)
    for (const el of els) {
      const v = data.stats[el.dataset.stat as keyof typeof data.stats];
      if (typeof v === 'number') target.set(el, v);
    }
  if (!animate) {
    els.forEach((el) => (el.textContent = String(target.get(el))));
    return;
  }
  const io = new IntersectionObserver(
    (es) => {
      if (!es.some((e) => e.isIntersecting)) return;
      io.disconnect();
      const t0 = performance.now();
      const step = (now: number): void => {
        const k = Math.min(1, (now - t0) / DURATION);
        const ease = 1 - Math.pow(1 - k, 3);
        els.forEach((el) => (el.textContent = String(Math.round((target.get(el) ?? 0) * ease))));
        if (k < 1) requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    },
    { threshold: 0.35 },
  );
  io.observe(root);
}
