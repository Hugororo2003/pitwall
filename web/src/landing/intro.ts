import { reducedMotion } from './motion';

const T_LIGHT = [150, 350, 550, 750, 950]; // enciende cada luz
const T_OUT = 1250; // "lights out"
const T_DONE = 1550; // el overlay ya se ha ido

/**
 * Semáforo de salida. Se activa solo si el <script> del <head> puso `intro-on` (hay JS y movimiento permitido).
 * Resuelve cuando arranca la "carrera" (lights out o al saltarla).
 */
export function runIntro(): Promise<void> {
  const root = document.documentElement;
  const intro = document.getElementById('intro');
  if (!intro || !root.classList.contains('intro-on') || reducedMotion()) {
    root.classList.add('intro-out', 'intro-done');
    return Promise.resolve();
  }

  const lights = intro.querySelectorAll<HTMLElement>('.light');
  return new Promise<void>((resolve) => {
    const timers: number[] = [];
    let finished = false;

    const finish = (instant: boolean): void => {
      if (finished) return;
      finished = true;
      timers.forEach(clearTimeout);
      removeEventListener('keydown', skip, true);
      removeEventListener('pointerdown', skip, true);
      lights.forEach((l) => l.classList.remove('on'));
      root.classList.add('intro-out');
      resolve();
      if (instant) root.classList.add('intro-done');
      else timers.push(window.setTimeout(() => root.classList.add('intro-done'), T_DONE - T_OUT));
    };
    const skip = (): void => finish(true);

    addEventListener('keydown', skip, true);
    addEventListener('pointerdown', skip, true);
    lights.forEach((l, i) => timers.push(window.setTimeout(() => l.classList.add('on'), T_LIGHT[i] ?? 0)));
    timers.push(window.setTimeout(() => finish(false), T_OUT));
  });
}
