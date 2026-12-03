/** Barra de progreso de lectura: transform scaleX, listener pasivo + rAF. */
export function initProgress(): void {
  const bar = document.getElementById('read-progress');
  if (!bar) return;
  let queued = false;
  const paint = (): void => {
    queued = false;
    const max = document.documentElement.scrollHeight - innerHeight;
    const p = max > 0 ? Math.min(1, Math.max(0, scrollY / max)) : 0;
    bar.style.transform = `scaleX(${p.toFixed(4)})`;
  };
  const queue = (): void => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(paint);
  };
  addEventListener('scroll', queue, { passive: true });
  addEventListener('resize', queue, { passive: true });
  paint();
}
