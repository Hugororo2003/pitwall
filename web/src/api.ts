import type { AlertItem, RaceControl, RaceSession, Row, Snapshot } from './types';

async function errorText(r: Response): Promise<string> {
  try {
    const j = (await r.json()) as { detail?: unknown; error?: string };
    if (typeof j.detail === 'string') return j.detail;
    if (typeof j.error === 'string') return j.error;
  } catch {
    /* not JSON */
  }
  return r.statusText || `HTTP ${r.status}`;
}

export async function getRaces(year: number): Promise<RaceSession[]> {
  const r = await fetch(`/api/sessions?year=${encodeURIComponent(String(year))}`);
  if (!r.ok) throw new Error(await errorText(r));
  return (await r.json()) as RaceSession[];
}

export async function postJSON(path: string, body: unknown): Promise<void> {
  const r = await fetch(path, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!r.ok) throw new Error(await errorText(r));
}

export interface LiveStatus {
  live: boolean;
  connection?: string;
  messages?: number;
  events?: number;
}

export async function getLiveStatus(): Promise<LiveStatus> {
  const r = await fetch('/api/live/status');
  if (!r.ok) throw new Error(await errorText(r));
  return (await r.json()) as LiveStatus;
}

/** Opens /ws and calls onSnapshot for every message; reconnects with backoff (1 s .. 10 s). */
export function connectSnapshots(
  onSnapshot: (s: Snapshot) => void,
  onConnection: (connected: boolean) => void,
): void {
  let delay = 1000;
  const open = (): void => {
    const proto = location.protocol === 'https:' ? 'wss' : 'ws';
    const ws = new WebSocket(`${proto}://${location.host}/ws`);
    ws.onopen = () => {
      delay = 1000;
      onConnection(true);
    };
    ws.onmessage = (m: MessageEvent<string>) => {
      onSnapshot(JSON.parse(m.data) as Snapshot);
    };
    ws.onclose = () => {
      onConnection(false);
      setTimeout(open, delay);
      delay = Math.min(delay * 2, 10000);
    };
    ws.onerror = () => ws.close();
  };
  open();
}

// ---------------------------------------------------------------- demo mode (static, no backend)

/** Demo mode: build with VITE_DEMO=1 (`npm run build:demo`) or open the page with `?demo`. */
export const DEMO: boolean =
  import.meta.env.VITE_DEMO === '1' || new URLSearchParams(location.search).has('demo');

export interface DemoEntry {
  slug: string;
  title: string;
}

interface DemoDoc {
  version: number;
  meta: { year: number; country: string; event: string };
  columns: string[];
  drivers: Record<string, { code: string; team: string; colour: string | null }>;
  frames: Array<{
    t: number;
    session: Snapshot['session'];
    tower: unknown[][];
    na: number;
    nr: number;
    done: boolean;
  }>;
  alerts: AlertItem[];
  race_control: RaceControl[];
}

const ALERT_TAIL = 60; // same tails the backend puts in every snapshot
const RC_TAIL = 30;
const TICK_MS = 250;

/** Plays a pre-exported race (web/public/demo/*.json) as if it were the live WebSocket feed. */
export class DemoSource {
  private doc: DemoDoc | null = null;
  private t = 0; // race seconds
  private speed = 10; // race seconds per wall-clock second
  private paused = false;
  private timer: number | null = null;
  private last = 0;
  private lastIdx = -1;

  constructor(private readonly onSnapshot: (s: Snapshot) => void) {}

  async list(): Promise<DemoEntry[]> {
    const r = await fetch('/demo/index.json');
    if (!r.ok) throw new Error(await errorText(r));
    return (await r.json()) as DemoEntry[];
  }

  /** Loads a demo race and starts it from the beginning. */
  async load(slug: string): Promise<string> {
    const r = await fetch(`/demo/${encodeURIComponent(slug)}.json`);
    if (!r.ok) throw new Error(await errorText(r));
    this.doc = (await r.json()) as DemoDoc;
    this.restart();
    const m = this.doc.meta;
    return `${m.event || m.country} ${m.year}`;
  }

  setSpeed(speed: number): void {
    this.speed = speed;
    this.emit(true);
  }

  isPaused(): boolean {
    return this.paused;
  }

  togglePause(): void {
    this.paused = !this.paused;
    this.emit(true);
  }

  restart(): void {
    this.t = 0;
    this.paused = false;
    this.lastIdx = -1;
    this.last = performance.now();
    if (this.timer === null) this.timer = window.setInterval(() => this.tick(), TICK_MS);
    this.emit(true);
  }

  private tick(): void {
    const now = performance.now();
    const dt = (now - this.last) / 1000;
    this.last = now;
    if (!this.doc || this.paused) return;
    const end = this.doc.frames[this.doc.frames.length - 1].t;
    this.t = Math.min(end, this.t + dt * this.speed);
    this.emit(false);
  }

  /** Index of the last frame with t <= race time. */
  private index(): number {
    const f = this.doc!.frames;
    let lo = 0;
    let hi = f.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (f[mid].t <= this.t) lo = mid;
      else hi = mid - 1;
    }
    return lo;
  }

  private emit(force: boolean): void {
    if (!this.doc) return;
    const i = this.index();
    if (i === this.lastIdx && !force) return;
    this.lastIdx = i;
    const d = this.doc;
    const f = d.frames[i];
    const finished = f.done && i === d.frames.length - 1;
    const tower = f.tower.map((arr) => {
      const row: Record<string, unknown> = {};
      d.columns.forEach((c, k) => (row[c] = arr[k]));
      return { ...row, ...d.drivers[String(row.no)] } as unknown as Row;
    });
    this.onSnapshot({
      session: f.session,
      tower,
      race_control: d.race_control.slice(0, f.nr).slice(-RC_TAIL),
      alerts: d.alerts.slice(0, f.na).slice(-ALERT_TAIL),
      replay: {
        speed: this.speed,
        paused: this.paused,
        offset_seconds: finished ? f.t : Math.round(this.t * 10) / 10,
        finished,
        error: null,
      },
    });
  }
}
