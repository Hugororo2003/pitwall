/** Display helpers. */

export function esc(s: string): string {
  return s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

/** 83.456 -> "1:23.456"; null -> "—". */
export function fmtLap(t: number | null): string {
  if (t === null) return '—';
  const m = Math.floor(t / 60);
  const s = t - m * 60;
  return `${m}:${s.toFixed(3).padStart(6, '0')}`;
}

/** Gap/interval: seconds -> "+1.234", lapped ("+1 LAP"/"+2 LAPS") -> "+1 vuelta"/"+2 vueltas", null -> "—". */
export function fmtGap(g: number | string | null): string {
  if (g === null) return '—';
  if (typeof g === 'string') {
    const m = /^\+?\s*(\d+)\s*(?:L|LAPS?)$/i.exec(g.trim());
    if (m) return `+${m[1]} ${Number(m[1]) === 1 ? 'vuelta' : 'vueltas'}`;
    return esc(g);
  }
  return `+${g.toFixed(3)}`;
}

/** Seconds -> "h:mm:ss" race clock. */
export function fmtClock(sec: number): string {
  const t = Math.max(0, Math.floor(sec));
  const h = Math.floor(t / 3600);
  const m = Math.floor((t % 3600) / 60);
  const s = t % 60;
  const mm = String(m).padStart(2, '0');
  const ss = String(s).padStart(2, '0');
  return h > 0 ? `${h}:${mm}:${ss}` : `${m}:${ss}`;
}

export function fmtTemp(t: number | null): string {
  return t === null ? '—' : `${t.toFixed(1)}°C`;
}

/** Letra y clase CSS (`.tyre.t-*`, colores en los tokens `--tyre-*` de style.css). */
export const TYRE_STYLE: Record<string, { letter: string; cls: string }> = {
  SOFT: { letter: 'S', cls: 't-soft' },
  MEDIUM: { letter: 'M', cls: 't-medium' },
  HARD: { letter: 'H', cls: 't-hard' },
  INTERMEDIATE: { letter: 'I', cls: 't-inter' },
  WET: { letter: 'W', cls: 't-wet' },
};

export function speedLabel(speed: number | 'max' | null): string {
  if (speed === null) return '—';
  return speed === 'max' ? 'max' : `${speed}x`;
}
