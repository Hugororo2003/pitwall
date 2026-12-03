/**
 * Genera `public/demo/hero.json` a partir de `public/demo/2024-canada.json`.
 *
 * `buildHero` es una función pura (sin E/S). Ejecutar este archivo directamente
 * escribe el resultado en disco: `npm run hero-data`.
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { toSpanish } from '../src/landing/spanish';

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

/* ---- Tipos del JSON grande (solo lo que usamos) ---- */

type Cell = number | string | boolean | null;

interface BigFrame {
  t: number;
  session: {
    lap: number;
    track_status: string | null;
    weather: { rainfall: boolean };
  };
  tower: Cell[][];
}

interface BigAlert {
  id: string;
  type: string;
  priority: 'alta' | 'media' | 'baja';
  drivers: number[];
  lap: number;
  text: string;
  timestamp: string;
}

export interface BigDoc {
  meta: { year: number; country: string; event: string };
  columns: string[];
  drivers: Record<string, { code: string; team: string; colour: string }>;
  frames: BigFrame[];
  alerts: BigAlert[];
}

/* ---- Constantes ---- */

const TARGET_ALERTS = 30;
const TRACK_PRIORITY = ['RED', 'SC', 'VSC'] as const;

/* ---- Función pura ---- */

export function buildHero(doc: BigDoc): HeroData {
  const col = (name: string): number => {
    const i = doc.columns.indexOf(name);
    if (i < 0) throw new Error(`Columna desconocida: ${name}`);
    return i;
  };
  const C = {
    pos: col('pos'),
    no: col('no'),
    gap: col('gap'),
    tyre: col('tyre'),
    stops: col('stops'),
  };

  const frames = doc.frames;
  const lastLap = Math.max(...frames.map((f) => f.session.lap));

  // Agrupa frames por vuelta (en orden) y guarda la "foto" = último frame de cada vuelta.
  const framesByLap = new Map<number, BigFrame[]>();
  for (const f of frames) {
    const list = framesByLap.get(f.session.lap) ?? [];
    list.push(f);
    framesByLap.set(f.session.lap, list);
  }
  const photo = (lap: number): BigFrame => {
    const list = framesByLap.get(lap);
    if (!list || list.length === 0) throw new Error(`Sin frames para la vuelta ${lap}`);
    return list[list.length - 1];
  };
  const positions = (f: BigFrame): Map<number, number> => {
    const m = new Map<number, number>();
    for (const r of f.tower) if (r[C.pos] !== null) m.set(r[C.no] as number, r[C.pos] as number);
    return m;
  };

  // Pilotos que aparecen en algún top 10.
  const laps: HeroLap[] = [];
  const usedDrivers = new Set<number>();
  for (let lap = 1; lap <= lastLap; lap++) {
    const p = photo(lap);
    // Orden estable: en empates de pos manda el orden original de la torre.
    const top: TyreTop[] = p.tower
      .filter((r) => r[C.pos] !== null)
      .sort((a, b) => (a[C.pos] as number) - (b[C.pos] as number))
      .slice(0, 10)
      .map((r, i) => {
        const no = r[C.no] as number;
        usedDrivers.add(no);
        return [i + 1, no, r[C.gap] as number | string | null, r[C.tyre] as string | null];
      });

    const statuses = new Set((framesByLap.get(lap) ?? []).map((f) => f.session.track_status));
    const track =
      TRACK_PRIORITY.find((s) => statuses.has(s)) ?? p.session.track_status ?? 'GREEN';
    const rain = (framesByLap.get(lap) ?? []).some((f) => f.session.weather.rainfall);

    laps.push({ lap, track, rain, top });
  }

  const drivers: HeroData['drivers'] = {};
  for (const no of [...usedDrivers].sort((a, b) => a - b)) {
    const d = doc.drivers[String(no)];
    if (d) drivers[String(no)] = { code: d.code, team: d.team, colour: d.colour };
  }

  // Bandas: rachas consecutivas de SC/VSC/RED y de lluvia.
  const bands: HeroBand[] = [];
  for (const kind of ['SC', 'VSC', 'RED', 'RAIN'] as const) {
    let cur: HeroBand | null = null;
    for (const l of laps) {
      const on = kind === 'RAIN' ? l.rain : l.track === kind;
      if (on && cur) cur.to = l.lap;
      else if (on) cur = { kind, from: l.lap, to: l.lap };
      else if (cur) {
        bands.push(cur);
        cur = null;
      }
    }
    if (cur) bands.push(cur);
  }
  bands.sort((a, b) => a.from - b.from || a.kind.localeCompare(b.kind));

  // Estadísticas.
  const maxStops = new Map<number, number>();
  for (const f of frames)
    for (const r of f.tower) {
      const no = r[C.no] as number;
      maxStops.set(no, Math.max(maxStops.get(no) ?? 0, (r[C.stops] as number | null) ?? 0));
    }
  const tyreChanges = [...maxStops.values()].reduce((s, n) => s + n, 0);

  let safetyCars = 0;
  for (let i = 1; i < frames.length; i++)
    if (frames[i].session.track_status === 'SC' && frames[i - 1].session.track_status !== 'SC') safetyCars++;
  if (frames[0].session.track_status === 'SC') safetyCars++;

  let positionsGained = 0;
  for (let L = 2; L <= lastLap; L++) {
    const a = positions(photo(L - 1));
    const b = positions(photo(L));
    for (const [no, p] of b) {
      const prev = a.get(no);
      if (prev !== undefined && prev > p) positionsGained += prev - p;
    }
  }

  const alerts = selectAlerts(doc.alerts, lastLap);

  return {
    version: 1,
    meta: { year: doc.meta.year, event: doc.meta.event, country: doc.meta.country, totalLaps: lastLap },
    drivers,
    laps,
    bands,
    alerts,
    stats: {
      laps: lastLap,
      alerts: doc.alerts.length,
      tyreChanges,
      safetyCars,
      positionsGained,
    },
  };
}

/**
 * Selección determinista de avisos:
 * - todos los de prioridad 'alta' con lap >= 1;
 * - al menos uno de cada tipo (el primero que aparezca, si no hay ya uno);
 * - relleno con avisos 'media' repartidos uniformemente por la carrera hasta ~TARGET_ALERTS.
 * Los textos en inglés se traducen (o se descartan si no hay patrón). Salida ordenada por vuelta (estable). Solo claves lap, type, priority, text, drivers.
 */
function selectAlerts(all: BigAlert[], lastLap: number): HeroAlert[] {
  // Los avisos en inglés se traducen; los que no se pueden traducir se descartan.
  const es = new Map<BigAlert, string>();
  for (const a of all) {
    const t = toSpanish(a.text);
    if (t !== null) es.set(a, t);
  }
  const valid = all.filter((a) => es.has(a) && a.lap >= 1 && a.lap <= lastLap);
  const picked = new Set<BigAlert>();

  for (const a of valid) if (a.priority === 'alta') picked.add(a);

  const typesSeen = new Set<string>();
  for (const a of valid) typesSeen.add(a.type);
  for (const type of typesSeen) {
    const has = valid.some((a) => picked.has(a) && a.type === type);
    if (!has) {
      const first = valid.find((a) => a.type === type);
      if (first) picked.add(first);
    }
  }

  const budget = TARGET_ALERTS - picked.size;
  if (budget > 0) {
    const candidates = valid.filter((a) => a.priority === 'media' && !picked.has(a));
    // Un aviso por tramo de carrera de igual anchura, en orden.
    const bucketOf = (lap: number) => Math.floor(((lap - 1) * budget) / lastLap);
    const usedBuckets = new Set<number>();
    for (const c of candidates) {
      if (usedBuckets.size >= budget) break;
      const b = bucketOf(c.lap);
      if (!usedBuckets.has(b)) {
        usedBuckets.add(b);
        picked.add(c);
      }
    }
    // Relleno si algún tramo quedó vacío.
    for (const c of candidates) {
      if (picked.size >= TARGET_ALERTS) break;
      if (!picked.has(c)) picked.add(c);
    }
  }

  return valid
    .filter((a) => picked.has(a))
    .sort((a, b) => a.lap - b.lap)
    .map((a) => ({ lap: a.lap, type: a.type, priority: a.priority, text: es.get(a) as string, drivers: a.drivers }));
}

/* ---- Ejecución directa: `tsx scripts/hero-data.ts` ---- */

const here = dirname(fileURLToPath(import.meta.url));
const isMain = process.argv[1] !== undefined && resolve(process.argv[1]) === fileURLToPath(import.meta.url);

if (isMain) {
  const root = resolve(here, '..');
  const big = JSON.parse(readFileSync(resolve(root, 'public/demo/2024-canada.json'), 'utf8')) as BigDoc;
  const hero = buildHero(big);
  const out = resolve(root, 'public/demo/hero.json');
  writeFileSync(out, JSON.stringify(hero));
  console.log(`hero.json escrito: ${out}`);
}
