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

/** Gap/interval: seconds -> "+1.234", lapped text as-is, null -> "—". */
export function fmtGap(g: number | string | null): string {
  if (g === null) return '—';
  if (typeof g === 'string') return esc(g);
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

export const TYRE_STYLE: Record<string, { letter: string; colour: string; ink: string }> = {
  SOFT: { letter: 'S', colour: '#e10600', ink: '#fff' },
  MEDIUM: { letter: 'M', colour: '#ffd500', ink: '#111' },
  HARD: { letter: 'H', colour: '#f2f2f2', ink: '#111' },
  INTERMEDIATE: { letter: 'I', colour: '#2ecc71', ink: '#111' },
  WET: { letter: 'W', colour: '#3498ff', ink: '#fff' },
};

export function speedLabel(speed: number | 'max' | null): string {
  if (speed === null) return '—';
  return speed === 'max' ? 'max' : `${speed}x`;
}
