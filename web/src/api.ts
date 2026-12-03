import type { RaceSession, Snapshot } from './types';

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
