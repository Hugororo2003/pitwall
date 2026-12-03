/** Pausa la animación del pipeline cuando no se ve (ahorra CPU/batería). */
export function initPipeline(): void {
  const pipe = document.querySelector<HTMLElement>('#como-funciona .pipe');
  if (!pipe || !('IntersectionObserver' in window)) return;
  pipe.classList.add('paused');
  new IntersectionObserver((es) => pipe.classList.toggle('paused', !es[es.length - 1].isIntersecting)).observe(pipe);
}
