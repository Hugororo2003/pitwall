import './style.css';
import { connectSnapshots, getRaces, postJSON } from './api';
import { TYRE_STYLE, esc, fmtClock, fmtGap, fmtLap, fmtTemp, speedLabel } from './format';
import { initAlerts, refreshAlerts, resetAnnouncements, updateAlerts } from './alerts';
import type { RaceSession, Row, Snapshot } from './types';

const FAV_KEY = 'f1panel.favs';

function $<T extends HTMLElement>(id: string): T {
  const el = document.getElementById(id);
  if (!el) throw new Error(`missing #${id}`);
  return el as T;
}

// ------------------------------------------------------------------ state
let favs: Set<string> = loadFavs();
let selectedSpeed = '10x';
let lastSnapshot: Snapshot | null = null;

function loadFavs(): Set<string> {
  try {
    const raw = JSON.parse(localStorage.getItem(FAV_KEY) ?? '[]') as unknown;
    return new Set(Array.isArray(raw) ? raw.map(String) : []);
  } catch {
    return new Set();
  }
}

function saveFavs(): void {
  localStorage.setItem(FAV_KEY, JSON.stringify([...favs]));
  syncFavs();
}

/** Tell the backend which drivers are favourites so it can raise their alerts' priority. */
function syncFavs(): void {
  void postJSON('/api/favourites', { drivers: [...favs].map(Number), only: false }).catch(() => undefined);
}

// ------------------------------------------------------------------ DOM refs
const el = {
  gp: $<HTMLElement>('gp'),
  lap: $<HTMLElement>('lap'),
  track: $<HTMLElement>('track'),
  weather: $<HTMLElement>('weather'),
  rain: $<HTMLElement>('rain'),
  conn: $<HTMLElement>('conn'),
  year: $<HTMLInputElement>('year'),
  race: $<HTMLSelectElement>('race'),
  laps: $<HTMLInputElement>('laps'),
  start: $<HTMLButtonElement>('start'),
  pause: $<HTMLButtonElement>('pause'),
  speeds: $<HTMLElement>('speeds'),
  replay: $<HTMLElement>('replay'),
  status: $<HTMLElement>('status'),
  tower: $<HTMLElement>('tower'),
  rc: $<HTMLElement>('rc'),
};

// ------------------------------------------------------------------ rendering
function renderHeader(s: Snapshot): void {
  const sess = s.session;
  if (!sess) return;
  el.gp.textContent = `${sess.name || sess.country} ${sess.year}`;
  el.lap.textContent = `Vuelta ${sess.lap}${sess.total_laps ? ` / ${sess.total_laps}` : ''}`;
  el.track.textContent = sess.track_status;
  el.track.className = `pill pill-track track-${sess.track_status.toLowerCase()}`;
  const w = sess.weather;
  el.weather.textContent = `Aire ${fmtTemp(w.air_temp)} · Pista ${fmtTemp(w.track_temp)}`;
  el.rain.textContent = w.rainfall ? 'Lluvia' : 'Seco';
  el.rain.className = `pill ${w.rainfall ? 'pill-rain' : 'pill-dry'}`;
}

function renderTower(rows: Row[]): void {
  const bests = rows.map((r) => r.best).filter((b): b is number => b !== null);
  const fastest = bests.length ? Math.min(...bests) : null;
  el.tower.innerHTML = rows.map((r) => rowHtml(r, fastest)).join('');
}

function rowHtml(r: Row, fastest: number | null): string {
  const isFav = favs.has(String(r.no));
  const classes = ['row'];
  if (isFav) classes.push('fav');
  if (r.retired) classes.push('out');
  const bestClass = r.best !== null && r.best === fastest ? 'purple' : '';
  const style = r.tyre ? TYRE_STYLE[r.tyre] : undefined;
  const tyre = style
    ? `<span class="tyre" style="background:${style.colour};color:${style.ink}" title="${esc(r.tyre ?? '')}">${style.letter}</span>` +
      (r.new ? '<span class="new">new</span>' : '')
    : '<span class="muted">—</span>';
  const colour = r.colour ?? '#555';
  const pit = r.in_pit ? '<span class="badge pit">PIT</span>' : '';
  const out = r.retired ? '<span class="badge out">OUT</span>' : '';
  const code = r.code ? esc(r.code) : `#${r.no}`;
  return `<tr class="${classes.join(' ')}">
    <td class="num">${r.pos ?? '—'}</td>
    <td class="num muted">${r.no}</td>
    <td class="drv" title="${esc(r.team)}"><span class="bar" style="background:${colour}"></span>${code}${pit}${out}</td>
    <td class="num">${fmtGap(r.gap)}</td>
    <td class="num">${fmtGap(r.int)}</td>
    <td class="num">${fmtLap(r.last)}</td>
    <td class="num ${bestClass}">${fmtLap(r.best)}</td>
    <td class="tyre-cell">${tyre}</td>
    <td class="num">${r.age ?? '—'}</td>
    <td class="num">${r.stops}</td>
    <td class="star"><button class="fav-btn${isFav ? ' on' : ''}" data-no="${r.no}" title="Favorito">★</button></td>
  </tr>`;
}

function renderRaceControl(msgs: Snapshot['race_control']): void {
  if (msgs.length === 0) {
    el.rc.innerHTML = '<li class="empty">Sin avisos todavía</li>';
    return;
  }
  el.rc.innerHTML = [...msgs]
    .reverse() // newest first
    .map((m) => {
      const lap = m.lap !== null ? `V${m.lap}` : '';
      const flag = m.flag ? ` · ${m.flag}` : '';
      const flagClass = m.flag ? `flag-${m.flag.toLowerCase().replace(/\s+/g, '-')}` : '';
      return `<li class="${flagClass}"><div class="meta">${esc(lap)} ${esc(m.category)}${esc(flag)}</div>${esc(m.message)}</li>`;
    })
    .join('');
}

function renderReplay(s: Snapshot): void {
  const r = s.replay;
  el.pause.textContent = r.paused ? 'Reanudar' : 'Pausa';
  el.pause.disabled = !s.session || r.finished;
  el.speeds.querySelectorAll<HTMLButtonElement>('.speed').forEach((b) => {
    const current = r.speed !== null && speedLabel(r.speed) === b.dataset.speed;
    b.classList.toggle('active', current || (r.speed === null && b.dataset.speed === selectedSpeed));
  });
  if (r.error) {
    el.replay.textContent = '';
    el.status.textContent = `Error en la reproducción: ${r.error}`;
    return;
  }
  const state = r.finished ? 'Carrera terminada' : r.paused ? 'Pausado' : 'Reproduciendo';
  el.replay.textContent = s.session
    ? `${state} · ${speedLabel(r.speed)} · t+${fmtClock(r.offset_seconds)}`
    : '';
}

function render(s: Snapshot): void {
  lastSnapshot = s;
  renderHeader(s);
  renderTower(s.tower);
  renderRaceControl(s.race_control);
  updateAlerts(s.alerts ?? []);
  renderReplay(s);
}

function setConnected(ok: boolean): void {
  if (ok) {
    resetAnnouncements();
    syncFavs();
  }
  el.conn.textContent = ok ? 'Conectado' : 'Sin conexión, reintentando…';
  el.conn.className = `pill ${ok ? 'pill-on' : 'pill-off'}`;
}

// ------------------------------------------------------------------ races
async function loadRaces(): Promise<void> {
  const year = Number(el.year.value);
  el.race.innerHTML = '';
  try {
    const races: RaceSession[] = await getRaces(year);
    el.race.innerHTML = races
      .map((r) => {
        const place = r.location || r.circuit;
        const label = `${r.date_start.slice(0, 10)} · ${r.country} — ${place}`;
        return `<option value="${r.session_key}">${esc(label)}</option>`;
      })
      .join('');
    el.status.textContent = races.length ? '' : `Sin carreras para ${year}`;
  } catch (err) {
    el.status.textContent = `No se pudieron cargar las carreras: ${(err as Error).message}`;
  }
}

// ------------------------------------------------------------------ actions
async function withStatus(message: string, action: () => Promise<void>): Promise<void> {
  el.status.textContent = message;
  try {
    await action();
    el.status.textContent = '';
  } catch (err) {
    el.status.textContent = (err as Error).message;
  }
}

function wire(): void {
  el.year.addEventListener('change', () => void loadRaces());

  el.start.addEventListener('click', () => {
    const sessionKey = Number(el.race.value);
    if (!sessionKey) {
      el.status.textContent = 'Elige una carrera';
      return;
    }
    const totalLaps = Number(el.laps.value);
    void withStatus('Cargando carrera (la primera vez descarga datos)…', () =>
      postJSON('/api/replay/start', {
        year: Number(el.year.value),
        session: 'Race',
        session_key: sessionKey,
        speed: selectedSpeed,
        total_laps: totalLaps > 0 ? totalLaps : null,
      }),
    );
  });

  el.pause.addEventListener('click', () => {
    if (!lastSnapshot) return;
    const action = lastSnapshot.replay.paused ? 'resume' : 'pause';
    void withStatus('', () => postJSON('/api/replay/control', { action }));
  });

  el.speeds.addEventListener('click', (ev) => {
    const btn = (ev.target as HTMLElement).closest<HTMLButtonElement>('.speed');
    if (!btn?.dataset.speed) return;
    selectedSpeed = btn.dataset.speed;
    if (lastSnapshot?.session) {
      void withStatus('', () => postJSON('/api/replay/control', { action: 'speed', speed: selectedSpeed }));
    } else {
      el.speeds.querySelectorAll('.speed').forEach((b) => b.classList.toggle('active', b === btn));
    }
  });

  el.tower.addEventListener('click', (ev) => {
    const btn = (ev.target as HTMLElement).closest<HTMLButtonElement>('.fav-btn');
    if (!btn?.dataset.no) return;
    const no = btn.dataset.no;
    if (favs.has(no)) favs.delete(no);
    else favs.add(no);
    saveFavs();
    if (lastSnapshot) renderTower(lastSnapshot.tower);
    refreshAlerts();
  });
}

// ------------------------------------------------------------------ boot
wire();
initAlerts(() => favs);
void loadRaces();
connectSnapshots(render, setConnected);
