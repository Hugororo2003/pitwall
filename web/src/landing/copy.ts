const RESET_MS = 2000;

/** Botón "Copiar" en cada bloque de comandos (solo si hay portapapeles). El aviso "Copiado" va en una región aria-live. */
export function initCopy(): void {
  if (!navigator.clipboard) return;
  document.querySelectorAll<HTMLElement>('#usalo .code').forEach((box) => {
    const code = box.querySelector('pre code');
    if (!code) return;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'copy mono';
    btn.textContent = 'Copiar';
    const live = document.createElement('span');
    live.className = 'sr-only';
    live.setAttribute('role', 'status');
    let timer = 0;
    btn.addEventListener('click', () => {
      void navigator.clipboard.writeText((code.textContent ?? '').trim()).then(
        () => {
          btn.textContent = 'Copiado';
          btn.classList.add('done');
          live.textContent = 'Comando copiado al portapapeles';
          clearTimeout(timer);
          timer = window.setTimeout(() => {
            btn.textContent = 'Copiar';
            btn.classList.remove('done');
            live.textContent = '';
          }, RESET_MS);
        },
        () => {
          btn.textContent = 'No se pudo';
          timer = window.setTimeout(() => (btn.textContent = 'Copiar'), RESET_MS);
        },
      );
    });
    box.append(btn, live);
  });
}
