import type { HeroData, HeroLap } from './hero-types';

let pending: Promise<HeroData | null> | undefined;

/** Una sola petición de `/demo/hero.json`, compartida por el hero y las secciones. `null` si falla. */
export function loadHero(): Promise<HeroData | null> {
  pending ??= fetch('/demo/hero.json')
    .then((res) => {
      if (!res.ok) throw new Error(String(res.status));
      return res.json() as Promise<HeroData>;
    })
    .then((d) => (d.laps.length ? d : null))
    .catch(() => null);
  return pending;
}

const TRACK: Record<string, { label: string; cls: string }> = {
  GREEN: { label: 'Verde', cls: 'green' },
  SC: { label: 'Safety car', cls: 'sc' },
  VSC: { label: 'VSC', cls: 'sc' },
  RED: { label: 'Bandera roja', cls: 'red' },
  YELLOW: { label: 'Amarilla', cls: 'sc' },
};

export const ALERT_LABEL: Record<string, string> = {
  diferencia: 'Diferencia',
  meteo: 'Meteo',
  direccion_carrera: 'Dirección de carrera',
  ventana_parada: 'Ventana de parada',
  neumatico: 'Neumático',
  undercut: 'Undercut',
  pista: 'Pista',
  parada_barata: 'Parada barata',
};

/** Estado de pista de una vuelta: etiqueta en español + clase del pill (`green`, `sc`, `rain`, `red`). */
export function trackState(l: HeroLap): { label: string; cls: string } {
  const t = TRACK[l.track];
  if (t && l.track !== 'GREEN') return t;
  if (l.rain) return { label: 'Lluvia', cls: 'rain' };
  return t ?? { label: 'Pista', cls: 'green' };
}
