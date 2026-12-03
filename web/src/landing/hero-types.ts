/** Forma de `public/demo/hero.json` (la genera scripts/hero-data.ts). */
export type TyreTop = [pos: number, no: number, gap: number | string | null, tyre: string | null];

export interface HeroLap {
  lap: number;
  track: string;
  rain: boolean;
  top: TyreTop[];
}

export interface HeroBand {
  kind: 'SC' | 'VSC' | 'RED' | 'RAIN';
  from: number;
  to: number;
}

export interface HeroAlert {
  lap: number;
  type: string;
  priority: 'alta' | 'media' | 'baja';
  text: string;
  drivers: number[];
}

export interface HeroData {
  version: 1;
  meta: { year: number; event: string; country: string; totalLaps: number };
  drivers: Record<string, { code: string; team: string; colour: string }>;
  laps: HeroLap[];
  bands: HeroBand[];
  alerts: HeroAlert[];
  stats: { laps: number; alerts: number; tyreChanges: number; safetyCars: number; positionsGained: number };
}
