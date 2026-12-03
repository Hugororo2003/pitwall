import { DEMO } from './api';

const SEEN_KEY = 'pitwall.help.seen';

/** Diálogo de ayuda "¿Qué es pitwall?": botón "?", Esc, clic en el fondo y apertura automática en la primera visita a la demo. */
export function initHelp(): void {
  const dlg = document.getElementById('help') as HTMLDialogElement | null;
  const openBtn = document.getElementById('help-open');
  const closeBtn = document.getElementById('help-close');
  if (!dlg || !openBtn || !closeBtn) return;

  const version = document.getElementById('app-version');
  if (version) version.textContent = __APP_VERSION__;
  document.getElementById('help-demo')?.toggleAttribute('hidden', !DEMO);
  document.getElementById('demo-banner')?.toggleAttribute('hidden', !DEMO);
  // Incrustado en la landing (iframe): sin banner ni apertura automática.
  const embedded = window.self !== window.top;
  if (embedded) document.getElementById('demo-banner')?.setAttribute('hidden', '');

  openBtn.addEventListener('click', () => dlg.showModal());
  closeBtn.addEventListener('click', () => dlg.close());
  // El ::backdrop cuenta como clic sobre el propio <dialog>.
  dlg.addEventListener('click', (ev) => {
    if (ev.target === dlg) dlg.close();
  });
  dlg.addEventListener('close', () => {
    try {
      localStorage.setItem(SEEN_KEY, '1');
    } catch {
      /* almacenamiento no disponible */
    }
    openBtn.focus();
  });

  let seen = false;
  try {
    seen = localStorage.getItem(SEEN_KEY) === '1';
  } catch {
    /* sin almacenamiento: no se abre sola */
    seen = true;
  }
  if (DEMO && !seen && !embedded) dlg.showModal();
}
