/**
 * Fase 1 — contrato de `public/demo/hero.json` (lo genera `scripts/hero-data.ts`).
 *
 * Forma esperada (HeroData):
 * {
 *   version: 1,
 *   meta: { year: number, event: string, country: string, totalLaps: number },
 *   drivers: { [no: string]: { code: string, team: string, colour: string } },   // solo los que aparecen en algún top
 *   laps: Array<{ lap: number, track: string, rain: boolean, top: Array<[pos: number, no: number, gap: number | string | null, tyre: string | null]> }>,
 *   bands: Array<{ kind: 'SC' | 'VSC' | 'RED' | 'RAIN', from: number, to: number }>,   // vueltas inclusivas
 *   alerts: Array<{ lap: number, type: string, priority: 'alta' | 'media' | 'baja', text: string, drivers: number[] }>,
 *   stats: { laps: number, alerts: number, tyreChanges: number, safetyCars: number, positionsGained: number }
 * }
 *
 * Definiciones (las calcula también este test, de forma independiente):
 * - Vuelta L (1..última): "foto" = el ÚLTIMO frame con session.lap === L. top = filas de esa foto con pos != null,
 *   ordenadas por pos (orden estable: en empate manda el orden original de la torre), las 10 primeras, y el primer
 *   valor de cada fila es el PUESTO (índice + 1), no el pos crudo (los datos traen empates, p. ej. vuelta 52).
 * - laps[i].track = 'SC' / 'VSC' / 'RED' si ALGÚN frame de esa vuelta lo tiene (prioridad RED > SC > VSC), si no el
 *   track_status de la foto. rain = algún frame de esa vuelta con rainfall.
 * - bands = rachas consecutivas de vueltas con track SC / VSC / RED, y rachas con rain (kind 'RAIN'), ordenadas por from.
 * - stats.laps = última vuelta. stats.alerts = total de avisos del JSON grande. stats.tyreChanges = suma por piloto
 *   del máximo `stops` visto. stats.safetyCars = nº de transiciones frame a frame de un estado distinto de SC a SC.
 *   stats.positionsGained = suma, para L en 2..última, de (pos[L-1] - pos[L]) por piloto cuando es > 0 (fotos completas,
 *   pilotos con pos != null en ambas).
 * - alerts: selección de los avisos reales (mismo lap, type, priority, text, drivers), ordenados por lap, entre 12 y 40,
 *   incluye TODOS los de prioridad 'alta' y al menos uno de cada type.
 */
import { gzipSync } from 'node:zlib';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { looksEnglish, toSpanish } from '../../src/landing/spanish';
import { describe, expect, it } from 'vitest';
import { buildHero } from '../../scripts/hero-data';

const root = resolve(__dirname, '../..');
const bigRaw = readFileSync(resolve(root, 'public/demo/2024-canada.json'), 'utf8');
const big = JSON.parse(bigRaw);
const heroRaw = readFileSync(resolve(root, 'public/demo/hero.json'), 'utf8');
const hero = JSON.parse(heroRaw);

const COL = Object.fromEntries((big.columns as string[]).map((c, i) => [c, i]));
type Frame = (typeof big.frames)[number];
const frames: Frame[] = big.frames;
const lastLap: number = Math.max(...frames.map((f) => f.session.lap));

function photo(lap: number): Frame {
  const fs = frames.filter((f) => f.session.lap === lap);
  return fs[fs.length - 1];
}
function positions(f: Frame): Map<number, number> {
  const m = new Map<number, number>();
  for (const r of f.tower) if (r[COL.pos] !== null) m.set(r[COL.no], r[COL.pos]);
  return m;
}

describe('hero.json', () => {
  it('pesa ≤ 40 KB comprimido con gzip', () => {
    expect(gzipSync(heroRaw).length).toBeLessThanOrEqual(40 * 1024);
  });

  it('está al día: es exactamente buildHero(JSON grande)', () => {
    expect(hero).toEqual(JSON.parse(JSON.stringify(buildHero(big))));
  });

  it('meta', () => {
    expect(hero.version).toBe(1);
    expect(hero.meta).toEqual({ year: 2024, event: big.meta.event, country: 'Canada', totalLaps: lastLap });
  });

  it('una entrada por vuelta 1..última, con top 10 de la foto de esa vuelta', () => {
    expect(hero.laps.map((l: { lap: number }) => l.lap)).toEqual(Array.from({ length: lastLap }, (_, i) => i + 1));
    for (const l of hero.laps) {
      expect(l.top).toHaveLength(10);
      expect(l.top.map((r: unknown[]) => r[0])).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
      expect(new Set(l.top.map((r: unknown[]) => r[1])).size).toBe(10);
      const p = photo(l.lap);
      const expected = p.tower
        .filter((r: unknown[]) => r[COL.pos] !== null)
        .sort((a: number[], b: number[]) => a[COL.pos] - b[COL.pos])
        .slice(0, 10)
        .map((r: unknown[], i: number) => [i + 1, r[COL.no], r[COL.gap], r[COL.tyre]]);
      expect(l.top).toEqual(expected);
      for (const r of l.top) expect(hero.drivers[String(r[1])]).toBeTruthy();
    }
  });

  it('pilotos con código de 3 letras y color #rrggbb', () => {
    for (const d of Object.values(hero.drivers) as Array<{ code: string; colour: string }>) {
      expect(d.code).toMatch(/^[A-Z]{3}$/);
      expect(d.colour).toMatch(/^#[0-9a-fA-F]{6}$/);
    }
  });

  it('estado de pista y lluvia por vuelta', () => {
    for (const l of hero.laps) {
      const fs = frames.filter((f) => f.session.lap === l.lap);
      const st = new Set(fs.map((f) => f.session.track_status));
      const exp = st.has('RED') ? 'RED' : st.has('SC') ? 'SC' : st.has('VSC') ? 'VSC' : photo(l.lap).session.track_status;
      expect(l.track).toBe(exp);
      expect(l.rain).toBe(fs.some((f) => f.session.weather.rainfall));
    }
  });

  it('bandas = rachas de SC/VSC/RED/lluvia', () => {
    const bands: Array<{ kind: string; from: number; to: number }> = [];
    for (const kind of ['SC', 'VSC', 'RED', 'RAIN']) {
      let cur: { kind: string; from: number; to: number } | null = null;
      for (const l of hero.laps) {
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
    const got = [...hero.bands].sort(
      (a: { from: number; kind: string }, b: { from: number; kind: string }) => a.from - b.from || a.kind.localeCompare(b.kind),
    );
    expect(got).toEqual(bands);
    expect(bands.some((b) => b.kind === 'SC')).toBe(true);
    expect(bands.some((b) => b.kind === 'RAIN')).toBe(true);
  });

  it('cifras', () => {
    const maxStops = new Map<number, number>();
    for (const f of frames)
      for (const r of f.tower) maxStops.set(r[COL.no], Math.max(maxStops.get(r[COL.no]) ?? 0, r[COL.stops] ?? 0));
    let sc = 0;
    for (let i = 1; i < frames.length; i++)
      if (frames[i].session.track_status === 'SC' && frames[i - 1].session.track_status !== 'SC') sc++;
    if (frames[0].session.track_status === 'SC') sc++;
    let gained = 0;
    for (let L = 2; L <= lastLap; L++) {
      const a = positions(photo(L - 1));
      const b = positions(photo(L));
      for (const [no, p] of b) {
        const prev = a.get(no);
        if (prev !== undefined && prev > p) gained += prev - p;
      }
    }
    expect(hero.stats).toEqual({
      laps: lastLap,
      alerts: big.alerts.length,
      tyreChanges: [...maxStops.values()].reduce((s, n) => s + n, 0),
      safetyCars: sc,
      positionsGained: gained,
    });
    expect(hero.stats.safetyCars).toBe(2);
    expect(hero.stats.laps).toBe(70);
  });

  it('avisos: reales, ordenados, todos los de prioridad alta y uno de cada tipo', () => {
    const real = new Set(
      big.alerts.map((a: { lap: number; type: string; priority: string; text: string; drivers: number[] }) =>
        JSON.stringify([a.lap, a.type, a.priority, toSpanish(a.text), a.drivers]),
      ),
    );
    expect(hero.alerts.length).toBeGreaterThanOrEqual(12);
    expect(hero.alerts.length).toBeLessThanOrEqual(40);
    for (const a of hero.alerts) {
      expect(Object.keys(a).sort()).toEqual(['drivers', 'lap', 'priority', 'text', 'type']);
      expect(real.has(JSON.stringify([a.lap, a.type, a.priority, a.text, a.drivers]))).toBe(true);
      expect(a.lap).toBeGreaterThanOrEqual(1);
      expect(a.lap).toBeLessThanOrEqual(lastLap);
      expect(looksEnglish(a.text), a.text).toBe(false);
    }
    const laps = hero.alerts.map((a: { lap: number }) => a.lap);
    expect(laps).toEqual([...laps].sort((x, y) => x - y));
    const altas = big.alerts.filter((a: { priority: string; lap: number }) => a.priority === 'alta' && a.lap >= 1);
    expect(hero.alerts.filter((a: { priority: string }) => a.priority === 'alta')).toHaveLength(altas.length);
    const types = new Set(big.alerts.filter((a: { lap: number }) => a.lap >= 1).map((a: { type: string }) => a.type));
    expect(new Set(hero.alerts.map((a: { type: string }) => a.type))).toEqual(types);
  });
});
