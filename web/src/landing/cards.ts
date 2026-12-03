import { loadHero } from './hero-data';
import type { HeroAlert } from './hero-types';

import { looksEnglish } from './spanish';

/** Primer aviso en español del tipo (si no hay, cualquiera) con texto razonablemente corto (si no hay, el más corto). El HTML trae ya este mismo. */
function pick(list: HeroAlert[]): HeroAlert | undefined {
  const es = list.filter((a) => !looksEnglish(a.text));
  const pool = es.length ? es : list;
  return pool.find((a) => a.text.length <= 170) ?? [...pool].sort((a, b) => a.text.length - b.text.length)[0];
}

function speak(text: string): void {
  const synth = window.speechSynthesis;
  if (synth.pending) synth.cancel();
  const u = new SpeechSynthesisUtterance(text.replace(/~/g, 'aproximadamente '));
  u.lang = 'es-ES';
  u.rate = 1.1;
  const voice = synth.getVoices().find((v) => v.lang.toLowerCase().startsWith('es'));
  if (voice) u.voice = voice;
  synth.speak(u);
}

/** Tarjetas de avisos: ejemplo real de hero.json por tipo y botón "Escuchar" (solo si hay síntesis de voz). */
export async function initCards(): Promise<void> {
  const cards = [...document.querySelectorAll<HTMLElement>('#que-hace .alert-card')];
  const canSpeak = typeof window.speechSynthesis !== 'undefined' && !!window.speechSynthesis && 'SpeechSynthesisUtterance' in window;
  if (canSpeak)
    for (const card of cards) {
      const btn = card.querySelector<HTMLButtonElement>('button.listen');
      const msg = card.querySelector<HTMLElement>('.ex-msg');
      if (!btn || !msg) continue;
      btn.hidden = false;
      btn.addEventListener('click', () => {
        speak(msg.textContent ?? '');
        btn.classList.add('on');
        setTimeout(() => btn.classList.remove('on'), 1800);
      });
    }

  const data = await loadHero();
  if (!data) return;
  for (const card of cards) {
    const a = pick(data.alerts.filter((x) => x.type === card.dataset.type));
    const msg = card.querySelector<HTMLElement>('.ex-msg');
    if (!a || !msg) continue;
    msg.textContent = a.text;
    const lap = card.querySelector<HTMLElement>('.ex-lap');
    const prio = card.querySelector<HTMLElement>('.ex-prio');
    if (lap) lap.textContent = `V${a.lap}`;
    if (prio) {
      prio.textContent = a.priority;
      prio.className = `ex-prio radio-prio mono p-${a.priority}`;
    }
  }
}
