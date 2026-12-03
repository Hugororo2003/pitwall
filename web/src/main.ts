import './style.css';
import { DEMO, DemoSource, connectSnapshots, getLiveStatus, getRaces, postJSON } from './api';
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
let demo: DemoSource | null = null;
let demoTitle = '';
let mode: 'replay' | 'live' = 'replay'; // which tab the user picked
let liveRunning = false; // server-side: a live source is feeding the panel
let liveBusy = false; // start/stop request in flight

const TRACK_ES: Record<string, string> = {
  GREEN: 'Verde', YELLOW: 'Amarilla', DOUBLE_YELLOW: 'Doble amarilla', SC: 'Safety car', VSC: 'VSC', RED: 'Roja',
  CLEAR: 'Verde', CHEQUERED: 'Cuadros', 'CHECKERED': 'Cuadros',
};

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
  if (DEMO) return;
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
  mode: $<HTMLElement>('mode'),
  liveControls: $<HTMLElement>('live-controls'),
  liveRecord: $<HTMLInputElement>('live-record'),
  liveGo: $<HTMLButtonElement>('live-go'),
};

// ------------------------------------------------------------------ rendering
function renderHeader(s: Snapshot): void {
  const sess = s.session;
  if (!sess) {
    el.gp.textContent = 'Sin carrera cargada';
    el.lap.textContent = '';
    return;
  }
  el.gp.textContent = `${sess.name || sess.country} ${sess.year}`;
  el.lap.textContent = `Vuelta ${sess.lap}${sess.total_laps ? ` / ${sess.total_laps}` : ''}`;
  el.track.textContent = TRACK_ES[sess.track_status.toUpperCase()] ?? sess.track_status;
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

const CATEGORY_ES: Record<string, string> = {
  Flag: 'Bandera', SafetyCar: 'Safety Car', SessionStatus: 'Estado de sesión', Drs: 'DRS', CarEvent: 'Coche', Other: 'Otro',
};

function renderRaceControl(msgs: Snapshot['race_control']): void {
  if (msgs.length === 0) {
    el.rc.innerHTML = '<li class="empty">Sin avisos todavía</li>';
    return;
  }
  el.rc.innerHTML = [...msgs]
    .reverse() // newest first
    .map((m) => {
      const lap = m.lap !== null ? `V${m.lap}` : '';
      const cat = m.category_es ?? CATEGORY_ES[m.category] ?? m.category;
      const flag = m.flag ? ` · ${m.flag_es ?? m.flag}` : '';
      const flagClass = m.flag ? `flag-${m.flag.toLowerCase().replace(/\s+/g, '-')}` : '';
      return `<li class="${flagClass}"><div class="meta">${esc(lap)} ${esc(cat)}${esc(flag)}</div>${esc(m.message_es ?? m.message)}</li>`;
    })
    .join('');
}

function renderReplay(s: Snapshot): void {
  const r = s.replay;
  if (!DEMO && mode === 'live') {
    renderLive(s);
    return;
  }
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
  if (DEMO) el.conn.textContent = `Demo · ${demoTitle}`;
  const state = r.finished ? 'Carrera terminada' : r.paused ? 'Pausado' : 'Reproduciendo';
  el.replay.textContent = s.session
    ? `${state} · ${speedLabel(r.speed)} · t+${fmtClock(r.offset_seconds)}`
    : '';
}

// ------------------------------------------------------------------ live mode
let liveConn = 'idle';

function renderLive(s: Snapshot): void {
  const r = s.replay;
  el.status.textContent = '';
  if (r.error) {
    el.replay.textContent = '';
    el.status.textContent = `Error en el directo: ${r.error}`;
    return;
  }
  if (!liveRunning) {
    el.replay.textContent = 'Directo · desconectado. Pulsa Conectar.';
    return;
  }
  if (r.finished) {
    el.replay.textContent = 'Directo · conexión cerrada por el servidor de F1';
  } else if (liveConn.startsWith('reconnecting')) {
    el.replay.textContent = 'Directo · reconectando…';
  } else if (s.session) {
    el.replay.textContent = `Directo · ${s.session.name || s.session.country} ${s.session.year}`;
  } else if (liveConn === 'connected') {
    el.replay.textContent = 'Directo · conectado · Sin sesión en curso';
  } else {
    el.replay.textContent = 'Directo · conectando…';
  }
}

function applyMode(): void {
  const live = mode === 'live';
  document.querySelectorAll('.replay-only').forEach((n) => n.toggleAttribute('hidden', live));
  el.liveControls.toggleAttribute('hidden', !live);
  el.mode.querySelectorAll<HTMLButtonElement>('.seg-btn').forEach((b) => b.classList.toggle('active', b.dataset.mode === mode));
  el.liveGo.textContent = liveRunning ? 'Detener' : 'Conectar';
  el.liveGo.classList.toggle('primary', !liveRunning);
  el.liveRecord.disabled = liveRunning;
  if (lastSnapshot) renderReplay(lastSnapshot);
  else if (live) el.replay.textContent = liveRunning ? 'Directo · conectando…' : 'Directo · desconectado. Pulsa Conectar.';
  else el.replay.textContent = '';
}

async function pollLive(): Promise<void> {
  try {
    const st = await getLiveStatus();
    const changed = st.live !== liveRunning;
    liveRunning = st.live;
    liveConn = st.connection ?? 'idle';
    if (changed && liveRunning && !liveBusy) mode = 'live'; // live already running server-side
    if (changed || mode === 'live') applyMode();
  } catch {
    /* the connection pill already shows a server problem */
  }
}

async function setMode(next: 'replay' | 'live'): Promise<void> {
  if (next === mode) return;
  if (next === 'replay' && liveRunning) {
    await stopLive();
    if (liveRunning) return; // stop failed: stay in live, error already shown
  }
  mode = next;
  el.status.textContent = '';
  applyMode();
}

async function stopLive(): Promise<void> {
  liveBusy = true;
  try {
    await postJSON('/api/live/stop', {});
    liveRunning = false;
    lastSnapshot = null;
  } catch (err) {
    el.status.textContent = `No se pudo detener el directo: ${(err as Error).message}`;
  } finally {
    liveBusy = false;
  }
}

async function toggleLive(): Promise<void> {
  if (liveBusy) return;
  if (liveRunning) {
    await stopLive();
    applyMode();
    return;
  }
  liveBusy = true;
  el.status.textContent = '';
  el.replay.textContent = 'Directo · conectando…';
  try {
    await postJSON('/api/live/start', { record: el.liveRecord.checked });
    liveRunning = true;
    liveConn = 'idle';
  } catch (err) {
    el.status.textContent = `No se pudo iniciar el directo: ${(err as Error).message}`;
  } finally {
    liveBusy = false;
  }
  applyMode();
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
  if (DEMO) return;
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
  if (!DEMO) {
    el.mode.removeAttribute('hidden');
    el.mode.addEventListener('click', (ev) => {
      const btn = (ev.target as HTMLElement).closest<HTMLButtonElement>('.seg-btn');
      if (btn?.dataset.mode) void setMode(btn.dataset.mode as 'replay' | 'live');
    });
    el.liveGo.addEventListener('click', () => void toggleLive());
  }
  el.year.addEventListener('change', () => void loadRaces());

  el.start.addEventListener('click', () => {
    if (demo) {
      void withStatus('Cargando demo…', async () => {
        demoTitle = await demo!.load(el.race.value);
        demo!.setSpeed(demoSpeed());
      });
      return;
    }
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
    if (demo) {
      demo.togglePause();
      return;
    }
    if (!lastSnapshot) return;
    const action = lastSnapshot.replay.paused ? 'resume' : 'pause';
    void withStatus('', () => postJSON('/api/replay/control', { action }));
  });

  el.speeds.addEventListener('click', (ev) => {
    const btn = (ev.target as HTMLElement).closest<HTMLButtonElement>('.speed');
    if (!btn?.dataset.speed) return;
    selectedSpeed = btn.dataset.speed;
    if (demo) {
      demo.setSpeed(demoSpeed());
      return;
    }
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

// ------------------------------------------------------------------ demo mode
function demoSpeed(): number {
  const n = parseInt(selectedSpeed, 10);
  return Number.isFinite(n) && n > 0 ? n : 10;
}

async function bootDemo(): Promise<void> {
  demo = new DemoSource(render);
  el.year.closest('label')?.setAttribute('hidden', '');
  el.laps.closest('label')?.setAttribute('hidden', '');
  el.speeds.querySelector('[data-speed="max"]')?.setAttribute('hidden', '');
  el.start.textContent = 'Reiniciar';
  el.conn.textContent = 'Demo';
  el.conn.className = 'pill pill-on';
  try {
    const list = await demo.list();
    if (list.length === 0) throw new Error('No hay demos disponibles');
    el.race.innerHTML = list.map((d) => `<option value="${esc(d.slug)}">${esc(d.title)}</option>`).join('');
    demoTitle = await demo.load(list[0].slug);
    demo.setSpeed(demoSpeed());
  } catch (err) {
    el.status.textContent = `No se pudo cargar la demo: ${(err as Error).message}`;
  }
}

// ------------------------------------------------------------------ boot
wire();
initAlerts(() => favs);
if (DEMO) {
  void bootDemo();
} else {
  void loadRaces();
  connectSnapshots(render, setConnected);
  void pollLive();
  window.setInterval(() => void pollLive(), 2000);
}
