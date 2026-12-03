/** Filtro y traducción de los mensajes de dirección de carrera que el feed trae en inglés. Lo comparten el script hero-data y la landing. */

export const EN_FRAGMENTS =
  /\b(stewards|involving|investigation|incident|noted|reviewed|under|penalty|flag for|track limits|false start|car \d+)\b/i;

export const looksEnglish = (text: string): boolean => EN_FRAGMENTS.test(text);

const REASONS: Array<[RegExp, string]> = [
  [/^false start$/i, 'salida en falso'],
  [/^track limits$/i, 'límites de pista'],
  [/^leaving the track and gaining an advantage$/i, 'salirse de la pista y obtener ventaja'],
  [/^causing a collision$/i, 'causar una colisión'],
  [/^speeding in the pit lane$/i, 'exceso de velocidad en el pit lane'],
  [/^unsafe release$/i, 'salida de boxes peligrosa'],
];

const reason = (r: string): string | null => {
  for (const [re, es] of REASONS) if (re.test(r.trim())) return es;
  return null;
};

/**
 * Traduce los patrones sencillos de los comisarios; devuelve null si queda texto en inglés
 * que no sabemos traducir (el llamante lo descarta).
 */
export function toSpanish(text: string): string | null {
  if (!looksEnglish(text)) return text;
  let m: RegExpMatchArray | null;

  if ((m = text.match(/^(.*?): Fia stewards: (?:turn (\d+) )?incident involving car (\d+) \((\w+)\) under investigation(?: - (.+?))?\.?$/i))) {
    const lugar = m[2] ? ` en la curva ${m[2]}` : '';
    const r = m[5] ? reason(m[5]) : null;
    if (m[5] && !r) return null;
    return `${m[1]}: los comisarios investigan un incidente${lugar} con el coche ${m[3]} (${m[4]})${r ? ` por ${r}` : ''}.`;
  }
  if ((m = text.match(/^(.*?): Fia stewards: (\d+) second time penalty for car (\d+) \((\w+)\)(?: - (.+?))?\.?$/i))) {
    const r = m[5] ? reason(m[5]) : null;
    if (m[5] && !r) return null;
    return `${m[1]}: ${m[2]} segundos de penalización para el coche ${m[3]} (${m[4]})${r ? ` por ${r}` : ''}.`;
  }
  if ((m = text.match(/^(.*?): Black and white flag for car (\d+) \((\w+)\)(?: - (.+?))?\.?$/i))) {
    const r = m[4] ? reason(m[4]) : null;
    if (m[4] && !r) return null;
    return `${m[1]}: coche ${m[2]} (${m[3]})${r ? ` por ${r}` : ''}.`;
  }
  return null;
}
