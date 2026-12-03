import { fmtGap, TYRE_STYLE } from '../format';
import type { HeroAlert, HeroData } from './hero-types';
import { loadHero, ALERT_LABEL, trackState } from './hero-data';
import { reducedMotion } from './motion';

const STEP_MS = 1000; // una vuelta por segundo
const FLIP_MS = 640;
const EASE = 'cubic-bezier(.2,.8,.2,1)';
const DELTA_MS = 1700;

const safeColour = (c: string): string => (/^#[0-9a-f]{3,8}$/i.test(c) ? c : '#9aa3b0');

export async function initHero(raceStart: Promise<void>): Promise<void> {
  const hero = document.querySelector<HTMLElement>('.hero');
  const tower = document.getElementById('hero-tower');
  const lapEl = document.getElementById('hero-lap');
  const trackEl = document.getElementById('hero-track');
  const radioEl = document.getElementById('hero-radio');
  const card = document.getElementById('hero-card');
  if (!hero || !tower || !lapEl || !trackEl || !radioEl || !card) return;

  const loaded = await loadHero();
  if (!loaded) {
    card.setAttribute('data-state', 'error');
    return;
  }
  const data: HeroData = loaded;

  const reduced = reducedMotion();
  const total = data.meta.totalLaps;
  const rows = new Map<number, HTMLElement>();
  const timers = new WeakMap<HTMLElement, number>();
  const radioMsg = radioEl.querySelector<HTMLElement>('.radio-msg');
  const radioType = radioEl.querySelector<HTMLElement>('.radio-type');
  const radioLap = radioEl.querySelector<HTMLElement>('.radio-lap');
  const radioPrio = radioEl.querySelector<HTMLElement>('.radio-prio');
  const strip = document.getElementById('hero-strip');
  const fill = strip?.querySelector<HTMLElement>('.fill') ?? null;
  const alerts: HeroAlert[] = [...data.alerts].sort((a, b) => a.lap - b.lap);

  // Bandas de la carrera (SC / lluvia) sobre la barra de progreso.
  if (strip) {
    for (const b of data.bands) {
      const el = document.createElement('i');
      el.className = `band ${b.kind === 'RAIN' ? 'rain' : b.kind === 'RED' ? 'red' : 'sc'}`;
      el.style.left = `${((b.from - 1) / total) * 100}%`;
      el.style.width = `${((b.to - b.from + 1) / total) * 100}%`;
      el.dataset.kind = b.kind;
      strip.insertBefore(el, fill);
    }
  }

  function makeRow(no: number): HTMLElement {
    const d = data.drivers[String(no)];
    const row = document.createElement('div');
    row.className = 'trow';
    row.setAttribute('role', 'listitem');
    row.dataset.no = String(no);
    row.innerHTML =
      '<span class="r-pos mono"></span><i class="r-bar"></i><b class="r-code mono"></b>' +
      '<span class="r-gap mono"></span><span class="tyre"></span><span class="r-delta mono"></span>';
    (row.querySelector('.r-bar') as HTMLElement).style.background = safeColour(d?.colour ?? '');
    (row.querySelector('.r-code') as HTMLElement).textContent = d?.code ?? String(no);
    rows.set(no, row);
    return row;
  }

  function setDelta(row: HTMLElement, diff: number): void {
    const el = row.querySelector<HTMLElement>('.r-delta');
    if (!el) return;
    window.clearTimeout(timers.get(row));
    if (diff === 0) {
      el.className = 'r-delta mono';
      el.textContent = '';
      return;
    }
    el.className = `r-delta mono ${diff > 0 ? 'up' : 'down'}`;
    el.textContent = String(Math.abs(diff));
    timers.set(
      row,
      window.setTimeout(() => {
        el.className = 'r-delta mono';
        el.textContent = '';
      }, DELTA_MS),
    );
  }

  function updateRadio(lap: number, animate: boolean): void {
    let idx = -1;
    for (let i = 0; i < alerts.length; i++) if (alerts[i].lap <= lap) idx = i;
    if (String(idx) === radioEl!.dataset.idx) return;
    radioEl!.dataset.idx = String(idx);
    const a = idx >= 0 ? alerts[idx] : null;
    if (radioMsg) radioMsg.textContent = a ? a.text : 'Canal abierto. Sin avisos todavía: la carrera acaba de empezar.';
    if (radioType) radioType.textContent = a ? (ALERT_LABEL[a.type] ?? a.type) : 'En espera';
    if (radioLap) radioLap.textContent = a ? `V${a.lap}` : '';
    if (radioPrio) {
      radioPrio.textContent = a ? a.priority : '';
      radioPrio.className = `radio-prio mono ${a ? `p-${a.priority}` : ''}`;
    }
    radioEl!.dataset.live = a ? 'true' : 'false';
    if (animate && a) {
      radioEl!.classList.remove('flash');
      void radioEl!.offsetWidth;
      radioEl!.classList.add('flash');
    }
  }

  let idx = 0;
  function show(i: number, animate: boolean): void {
    const lap = data.laps[i];
    const wrapped = i === 0 && animate && tower!.dataset.lap !== undefined && Number(tower!.dataset.lap) > lap.lap;

    const first = new Map<HTMLElement, DOMRect>();
    if (animate) {
      rows.forEach((r) => first.set(r, r.getBoundingClientRect()));
      rows.forEach((r) => r.getAnimations().forEach((a) => a.cancel()));
    }

    const top = [...lap.top].sort((a, b) => a[0] - b[0]);
    const keep = new Set(top.map((t) => t[1]));
    rows.forEach((r, no) => {
      if (!keep.has(no)) {
        window.clearTimeout(timers.get(r));
        r.remove();
        rows.delete(no);
      }
    });

    const ordered: HTMLElement[] = [];
    const fresh = new Set<HTMLElement>();
    const gained: HTMLElement[] = [];
    top.forEach(([, no, gap, tyre], n) => {
      let row = rows.get(no);
      const isNew = !row;
      if (!row) {
        row = makeRow(no);
        fresh.add(row);
      }
      const prev = Number(row.dataset.pos) || 0;
      const pos = n + 1;
      row.dataset.pos = String(pos);
      (row.querySelector('.r-pos') as HTMLElement).textContent = String(pos);
      const g = row.querySelector('.r-gap') as HTMLElement;
      if (pos === 1) g.textContent = 'Líder';
      else g.innerHTML = fmtGap(gap);
      const ty = row.querySelector('.tyre') as HTMLElement;
      const st = tyre ? TYRE_STYLE[tyre] : undefined;
      ty.className = `tyre ${st ? st.cls : 't-none'}`;
      ty.textContent = st ? st.letter : '·';
      ty.title = tyre ?? '';
      const diff = isNew || wrapped ? 0 : prev - pos;
      setDelta(row, diff);
      if (diff > 0) gained.push(row);
      ordered.push(row);
    });
    tower!.replaceChildren(...ordered);
    tower!.dataset.lap = String(lap.lap);

    lapEl!.innerHTML = `Vuelta <span class="n">${lap.lap}</span>/${total}`;
    const ts = trackState(lap);
    trackEl!.textContent = ts.label;
    trackEl!.className = `pill ${ts.cls}`;
    card!.dataset.track = ts.cls;
    if (fill) {
      if (animate && wrapped) {
        fill.classList.add('no-t');
        fill.style.transform = `scaleX(${lap.lap / total})`;
        void fill.offsetWidth;
        fill.classList.remove('no-t');
      } else fill.style.transform = `scaleX(${lap.lap / total})`;
    }
    strip?.setAttribute('aria-valuenow', String(lap.lap));
    updateRadio(lap.lap, animate && !reduced);

    if (animate && !reduced) {
      for (const r of ordered) {
        const was = first.get(r);
        if (fresh.has(r)) {
          r.animate(
            [
              { opacity: 0, transform: 'translateY(14px)' },
              { opacity: 1, transform: 'none' },
            ],
            { duration: FLIP_MS, easing: EASE },
          );
        } else if (was) {
          const dy = was.top - r.getBoundingClientRect().top;
          if (Math.abs(dy) > 1)
            r.animate([{ transform: `translateY(${dy}px)` }, { transform: 'none' }], { duration: FLIP_MS, easing: EASE });
        }
      }
      for (const r of gained)
        r.animate(
          [{ backgroundColor: 'rgba(52, 211, 153, 0.30)' }, { backgroundColor: 'rgba(52, 211, 153, 0)' }],
          { duration: 1300, easing: 'ease-out' },
        );
    }
  }

  // Con movimiento reducido: un único estado estático representativo (la vuelta del primer aviso de prioridad alta) y sin bucle.
  if (reduced) {
    const key = alerts.find((a) => a.priority === 'alta') ?? alerts[0];
    const at = key ? data.laps.findIndex((l) => l.lap >= key.lap) : -1;
    idx = at >= 0 ? at : 0;
  }
  show(idx, false);
  card.setAttribute('data-state', 'ready');
  card.removeAttribute('aria-busy');
  if (reduced) return;

  // Bucle: solo corre con la pestaña visible, el hero en pantalla y la carrera arrancada.
  let started = false;
  let tabVisible = !document.hidden;
  let inView = true;
  let timer = 0;
  const active = (): boolean => started && tabVisible && inView;
  const tick = (): void => {
    timer = 0;
    if (!active()) return;
    idx = (idx + 1) % data.laps.length;
    show(idx, true);
    timer = window.setTimeout(tick, STEP_MS);
  };
  const sync = (): void => {
    if (active() && !timer) timer = window.setTimeout(tick, STEP_MS);
    else if (!active() && timer) {
      clearTimeout(timer);
      timer = 0;
    }
  };
  document.addEventListener('visibilitychange', () => {
    tabVisible = !document.hidden;
    sync();
  });
  if ('IntersectionObserver' in window) {
    new IntersectionObserver((es) => {
      inView = es[es.length - 1].isIntersecting;
      sync();
    }).observe(hero);
  }
  await raceStart;
  started = true;
  sync();
}
