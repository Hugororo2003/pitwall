/** Strategy alerts panel: list, browser notifications, beep (WebAudio) and radio voice (speechSynthesis). */
import { esc } from './format';
import type { AlertItem } from './types';

const TYPE_LABEL: Record<string, string> = {
  ventana_parada: 'Ventana de parada', undercut: 'Undercut', parada_barata: 'Parada barata', diferencia: 'Diferencia',
  neumatico: 'Neumático', meteo: 'Meteo', direccion_carrera: 'Dirección de carrera', pista: 'Pista',
};
// La app de escritorio (ventana propia) abre /app.html?desktop: allí no funcionan las notificaciones del navegador.
const DESKTOP = new URLSearchParams(location.search).has('desktop');
const PREFS_KEY = 'f1panel.alerts.prefs';
const MAX_ANNOUNCE = 3; // at most this many new alerts are notified/spoken per snapshot (max-speed replays)

interface Prefs {
  onlyFavs: boolean;
  notify: boolean;
  sound: boolean;
  voice: boolean;
}

function loadPrefs(): Prefs {
  const base: Prefs = { onlyFavs: false, notify: false, sound: false, voice: false };
  try {
    return { ...base, ...(JSON.parse(localStorage.getItem(PREFS_KEY) ?? '{}') as Partial<Prefs>) };
  } catch {
    return base;
  }
}

const prefs = loadPrefs();
const seen = new Set<string>();
const NEW_MS = 20_000; // una alerta recién llegada se resalta este tiempo
const arrivedAt = new Map<string, number>(); // `${id}|${text}` -> Date.now() de llegada
let primed = false; // the first list we see (page load / reconnect) is shown but not announced
let lastList: AlertItem[] = [];
let getFavs: () => Set<string> = () => new Set();
let audio: AudioContext | null = null;

function savePrefs(): void {
  localStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
}

function el<T extends HTMLElement>(id: string): T {
  const e = document.getElementById(id);
  if (!e) throw new Error(`missing #${id}`);
  return e as T;
}

// ------------------------------------------------------------------ announcements
function beep(priority: AlertItem['priority']): void {
  if (priority === 'baja') return;
  try {
    audio ??= new AudioContext();
    if (audio.state === 'suspended') void audio.resume();
    const pulses = priority === 'alta' ? 2 : 1;
    const freq = priority === 'alta' ? 1175 : 880;
    for (let i = 0; i < pulses; i++) {
      const t = audio.currentTime + i * 0.22;
      const osc = audio.createOscillator();
      const gain = audio.createGain();
      osc.type = 'sine';
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.0001, t);
      gain.gain.exponentialRampToValueAtTime(0.25, t + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.16);
      osc.connect(gain).connect(audio.destination);
      osc.start(t);
      osc.stop(t + 0.18);
    }
  } catch {
    /* audio unavailable */
  }
}

function speak(text: string): void {
  if (!('speechSynthesis' in window)) return;
  const synth = window.speechSynthesis;
  if (synth.pending) synth.cancel(); // never build a backlog of stale radio calls
  const u = new SpeechSynthesisUtterance(text.replace(/~/g, 'aproximadamente '));
  u.lang = 'es-ES';
  u.rate = 1.1;
  const voice = synth.getVoices().find((v) => v.lang.toLowerCase().startsWith('es'));
  if (voice) u.voice = voice;
  synth.speak(u);
}

function notifyBrowser(a: AlertItem): void {
  if (DESKTOP || !('Notification' in window) || Notification.permission !== 'granted') return;
  try {
    new Notification(`F1 · V${a.lap} · ${a.priority.toUpperCase()}`, { body: a.text, tag: a.id });
  } catch {
    /* some browsers require a service worker */
  }
}

function announce(a: AlertItem): void {
  if (a.priority === 'baja') return; // low priority: list only
  if (prefs.notify) notifyBrowser(a);
  if (prefs.sound) beep(a.priority);
  if (prefs.voice) speak(a.text);
}

// ------------------------------------------------------------------ rendering
function visible(list: AlertItem[]): AlertItem[] {
  if (!prefs.onlyFavs) return list;
  const favs = getFavs();
  return list.filter((a) => a.drivers.length === 0 || a.drivers.some((d) => favs.has(String(d))));
}

function render(): void {
  const items = visible(lastList);
  const ul = el<HTMLElement>('alerts');
  if (items.length === 0) {
    ul.innerHTML = `<li class="empty">${prefs.onlyFavs ? 'Sin avisos de tus favoritos' : 'Sin avisos todavía'}</li>`;
    return;
  }
  const now = Date.now();
  ul.innerHTML = [...items]
    .reverse() // newest first
    .map((a) => {
      const isNew = now - (arrivedAt.get(`${a.id}|${a.text}`) ?? 0) < NEW_MS;
      const tag = isNew ? '<span class="tag-new">NUEVO</span>' : '';
      const type = TYPE_LABEL[a.type] ?? a.type.replace(/_/g, ' ');
      return `<li class="p-${a.priority}${isNew ? ' is-new' : ''}"><div class="meta">V${a.lap} · ${esc(a.priority)} · ${esc(type)}${tag}</div>${esc(a.text)}</li>`;
    })
    .join('');
}

function renderControls(): void {
  el<HTMLInputElement>('alerts-favs').checked = prefs.onlyFavs;
  el<HTMLInputElement>('alerts-sound').checked = prefs.sound;
  el<HTMLInputElement>('alerts-voice').checked = prefs.voice;
  const btn = el<HTMLButtonElement>('alerts-notify');
  if (DESKTOP) {
    btn.hidden = true;
  } else if (!('Notification' in window)) {
    btn.textContent = 'Notificaciones no disponibles';
    btn.disabled = true;
  } else if (Notification.permission === 'denied') {
    btn.textContent = 'Notificaciones bloqueadas';
    btn.disabled = true;
  } else {
    btn.textContent = prefs.notify && Notification.permission === 'granted' ? 'Notificaciones: activadas' : 'Notificaciones: activar';
  }
}

/** Called with the `alerts` array of every snapshot. */
export function updateAlerts(list: AlertItem[]): void {
  if (list.length === 0) {
    seen.clear(); // a new replay restarts the ids
    arrivedAt.clear();
  }
  lastList = list;
  const fresh = list.filter((a) => !seen.has(`${a.id}|${a.text}`));
  fresh.forEach((a) => seen.add(`${a.id}|${a.text}`));
  if (primed) fresh.forEach((a) => arrivedAt.set(`${a.id}|${a.text}`, Date.now()));
  if (primed) visible(fresh).slice(-MAX_ANNOUNCE).forEach(announce);
  primed = true;
  render();
}

/** Re-render after the favourites changed (the "solo favoritos" filter depends on them). */
export function refreshAlerts(): void {
  render();
}

/** Called when the socket reconnects: do not announce what happened while we were away. */
export function resetAnnouncements(): void {
  primed = false;
}

export function initAlerts(favs: () => Set<string>): void {
  getFavs = favs;
  renderControls();
  render();
  el<HTMLInputElement>('alerts-favs').addEventListener('change', (e) => {
    prefs.onlyFavs = (e.target as HTMLInputElement).checked;
    savePrefs();
    render();
  });
  el<HTMLInputElement>('alerts-sound').addEventListener('change', (e) => {
    prefs.sound = (e.target as HTMLInputElement).checked;
    savePrefs();
    if (prefs.sound) beep('media'); // user gesture: unlocks audio and confirms the volume
  });
  el<HTMLInputElement>('alerts-voice').addEventListener('change', (e) => {
    prefs.voice = (e.target as HTMLInputElement).checked;
    savePrefs();
    if (prefs.voice) speak('Voz de radio activada');
    else if ('speechSynthesis' in window) window.speechSynthesis.cancel();
  });
  el<HTMLButtonElement>('alerts-notify').addEventListener('click', () => {
    void (async () => {
      if (DESKTOP || !('Notification' in window)) return;
      if (Notification.permission === 'default') {
        const result = await Notification.requestPermission();
        prefs.notify = result === 'granted';
      } else if (Notification.permission === 'granted') {
        prefs.notify = !prefs.notify;
      }
      savePrefs();
      renderControls();
    })();
  });
}
