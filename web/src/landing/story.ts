import { TYRE_STYLE } from '../format';
import { ALERT_LABEL, loadHero, trackState } from './hero-data';
import type { HeroAlert, HeroBand, HeroData } from './hero-types';
import { reducedMotion } from './motion';

const MAX_FEED = 5;
const TICKS = [1, 10, 20, 30, 40, 50, 60, 70];

const safeColour = (c: string): string => (/^#[0-9a-f]{3,8}$/i.test(c) ? c : '#9aa3b0');

/** Texto de la fase de carrera en la que estamos, deducido de las bandas (SC / lluvia) de hero.json. */
function captionFor(lap: number, total: number, bands: HeroBand[]): string {
  if (lap >= total) return `Bandera a cuadros en la vuelta ${total}. Fin de la carrera.`;
  const stops = bands.filter((b) => b.kind !== 'RAIN');
  const rain = bands.filter((b) => b.kind === 'RAIN');
  const s = stops.findIndex((b) => lap >= b.from && lap <= b.to);
  if (s >= 0)
    return s === 0
      ? 'Safety car en pista: parar cuesta casi la mitad. El aviso salta en el acto.'
      : 'Segundo safety car: otra parada barata para cambiar neumáticos.';
  const r = rain.find((b) => lap >= b.from && lap <= b.to);
  if (r) return r.from <= 1 ? 'Salida con la pista mojada: neumáticos de lluvia y mucho que vigilar.' : 'Vuelve la lluvia y cambia la estrategia.';
  if (stops.length && lap > stops[stops.length - 1].to) return 'Tras el safety car, a defender la posición hasta la bandera.';
  const dried = rain.filter((b) => b.to < lap).pop();
  if (dried && lap - dried.to <= 15) return 'Deja de llover y la pista se seca: empieza el baile de paradas.';
  return 'Pista en verde: manda el desgaste del neumático y el undercut.';
}

export async function initStory(): Promise<void> {
  const section = document.getElementById('carrera');
  const lapEl = document.getElementById('story-lap');
  const trackEl = document.getElementById('story-track');
  const feed = document.getElementById('story-feed');
  const empty = document.getElementById('story-empty');
  const caption = document.getElementById('story-caption');
  const top = document.getElementById('story-top');
  const bar = section?.querySelector<HTMLElement>('.story-bar');
  const cursor = section?.querySelector<HTMLElement>('.sb-cursor');
  if (!section || !lapEl || !trackEl || !feed || !caption || !top || !bar || !cursor) return;

  const data: HeroData | null = await loadHero();
  if (!data) return;
  const total = data.meta.totalLaps;
  const alerts: HeroAlert[] = [...data.alerts].sort((a, b) => a.lap - b.lap);
  const reduced = reducedMotion();

  // Bandas: un carril para SC / bandera roja y otro para la lluvia.
  for (const b of data.bands) {
    const lane = bar.querySelector<HTMLElement>(b.kind === 'RAIN' ? '.sb-rain' : '.sb-sc');
    if (!lane) continue;
    const el = document.createElement('i');
    el.className = b.kind === 'RED' ? 'red' : '';
    el.style.left = `${((b.from - 1) / total) * 100}%`;
    el.style.width = `${((b.to - b.from + 1) / total) * 100}%`;
    lane.append(el);
  }
  const ticks = bar.nextElementSibling;
  if (ticks?.classList.contains('sb-ticks'))
    for (const n of TICKS.filter((n) => n <= total)) {
      const t = document.createElement('span');
      t.textContent = String(n);
      t.style.left = `${((n - 0.5) / total) * 100}%`;
      ticks.append(t);
    }

  const nodes = new Map<number, HTMLElement>();
  const makeMsg = (i: number): HTMLElement => {
    const a = alerts[i];
    const li = document.createElement('li');
    li.className = `msg p-${a.priority}`;
    const head = document.createElement('div');
    head.className = 'm-head mono';
    const l = document.createElement('b');
    l.textContent = `V${a.lap}`;
    const t = document.createElement('span');
    t.textContent = ALERT_LABEL[a.type] ?? a.type;
    const p = document.createElement('em');
    p.textContent = a.priority;
    head.append(l, t, p);
    const txt = document.createElement('p');
    txt.textContent = a.text;
    li.append(head, txt);
    return li;
  };

  function renderFeed(lap: number, animate: boolean): void {
    let last = -1;
    for (let i = 0; i < alerts.length; i++) if (alerts[i].lap <= lap) last = i;
    const want: number[] = [];
    for (let i = last; i >= 0 && want.length < MAX_FEED; i--) want.push(i);
    const keep = new Set(want);
    nodes.forEach((n, k) => {
      if (!keep.has(k)) {
        n.remove();
        nodes.delete(k);
      }
    });
    const fresh = want.filter((i) => !nodes.has(i)).length;
    want.forEach((i, pos) => {
      let n = nodes.get(i);
      if (!n) {
        n = makeMsg(i);
        nodes.set(i, n);
        if (animate && fresh <= 2) {
          n.classList.add('in');
          n.addEventListener('animationend', () => n?.classList.remove('in'), { once: true });
        }
      }
      if (feed!.children[pos] !== n) feed!.insertBefore(n, feed!.children[pos] ?? null);
    });
    if (empty) empty.hidden = want.length > 0;
  }

  function renderTop(i: number): void {
    const row = data!.laps[i].top.slice(0, 3);
    top!.replaceChildren(
      ...row.map(([pos, no, , tyre]) => {
        const d = data!.drivers[String(no)];
        const li = document.createElement('li');
        const p = document.createElement('span');
        p.className = 'pos mono';
        p.textContent = String(pos);
        const bar = document.createElement('i');
        bar.style.background = safeColour(d?.colour ?? '');
        const c = document.createElement('b');
        c.className = 'mono';
        c.textContent = d?.code ?? String(no);
        const ty = document.createElement('span');
        const st = tyre ? TYRE_STYLE[tyre] : undefined;
        ty.className = `tyre ${st ? st.cls : 't-none'}`;
        ty.textContent = st ? st.letter : '·';
        li.append(p, bar, c, ty);
        return li;
      }),
    );
  }

  let shown = 0;
  function show(lap: number, animate: boolean): void {
    const l = data!.laps.find((x) => x.lap === lap) ?? data!.laps[Math.min(lap, data!.laps.length) - 1];
    const dir = lap - shown;
    shown = lap;
    section!.dataset.lap = String(lap);
    lapEl!.innerHTML = `<span class="lbl">Vuelta</span> <b>${lap}</b><span class="of">/${total}</span>`;
    const ts = trackState(l);
    trackEl!.textContent = ts.label;
    trackEl!.className = `pill ${ts.cls}`;
    section!.dataset.track = ts.cls;
    caption!.textContent = captionFor(lap, total, data!.bands);
    bar!.style.setProperty('--f', ((lap - 0.5) / total).toFixed(4));
    cursor!.dataset.lap = `V${lap}`;
    section!.toggleAttribute('data-started', lap > 1);
    renderTop(data!.laps.indexOf(l));
    renderFeed(lap, animate && dir > 0 && dir <= 3 && !reduced);
  }

  let queued = false;
  const paint = (): void => {
    queued = false;
    const range = section.offsetHeight - innerHeight;
    const p = range > 0 ? Math.min(1, Math.max(0, -section.getBoundingClientRect().top / range)) : 0;
    const lap = 1 + Math.round(p * (total - 1));
    if (lap !== shown) show(lap, true);
  };
  const queue = (): void => {
    if (queued) return;
    queued = true;
    requestAnimationFrame(paint);
  };
  addEventListener('scroll', queue, { passive: true });
  addEventListener('resize', queue, { passive: true });
  section.classList.add('ready');
  const range = section.offsetHeight - innerHeight;
  const p0 = range > 0 ? Math.min(1, Math.max(0, -section.getBoundingClientRect().top / range)) : 0;
  show(1 + Math.round(p0 * (total - 1)), false);
}
