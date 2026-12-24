import { prefs } from '../../../state/preferences.js';

const LOCALE = 'pt-BR';
const cache = new Map();
const nf = (min, max) => {
  const k = `${min}|${max}`;
  if (!cache.has(k))
    cache.set(k, new Intl.NumberFormat(LOCALE, { minimumFractionDigits: min, maximumFractionDigits: max }));
  return cache.get(k);
};

export const DASH = '–';
const ok = (v) => typeof v === 'number' && Number.isFinite(v);
/** Troca o hífen pelo sinal de menos tipográfico, que alinha com o "+". */
const minus = (s) => s.replace('-', '−');

export const num = (v, d = 2) => (ok(v) ? minus(nf(d, d).format(v)) : DASH);
export const int = (v) => (ok(v) ? minus(nf(0, 0).format(v)) : DASH);
export const signed = (v, d = 2) => (ok(v) ? (v > 0 ? '+' : '') + num(v, d) : DASH);
export const pct = (v, d = 2) => (ok(v) ? `${num(v, d)}%` : DASH);
export const signedPct = (v, d = 2) => (ok(v) ? `${signed(v, d)}%` : DASH);

/** Casas decimais conforme a grandeza do preço. */
export const priceDigits = (v) => {
  const a = Math.abs(v);
  return a >= 1000 ? 2 : a >= 20 ? 2 : a >= 2 ? 4 : 5;
};
export const price = (v, d) => (ok(v) ? num(v, d ?? priceDigits(v)) : DASH);
export const qty = (v) => (ok(v) ? nf(0, 6).format(v) : DASH);

export function compact(v) {
  if (!ok(v)) return DASH;
  const a = Math.abs(v);
  if (a >= 1e9) return `${num(v / 1e9, 2)} bi`;
  if (a >= 1e6) return `${num(v / 1e6, 2)} mi`;
  if (a >= 1e4) return `${num(v / 1e3, 1)} mil`;
  return num(v, a >= 100 ? 0 : 2);
}

const dtf = new Map();
function dt(opts) {
  const tz = prefs.get('timezone') === 'local' ? undefined : 'UTC';
  const k = JSON.stringify(opts) + tz;
  if (!dtf.has(k)) dtf.set(k, new Intl.DateTimeFormat(LOCALE, { ...opts, timeZone: tz }));
  return dtf.get(k);
}
const toDate = (v) => (v instanceof Date ? v : new Date(v));
const valid = (d) => !Number.isNaN(d.getTime());
const f = (opts) => (v) => {
  const d = toDate(v);
  return v !== null && v !== undefined && valid(d) ? dt(opts).format(d).replace(',', '') : DASH;
};

export const date = f({ day: '2-digit', month: '2-digit', year: 'numeric' });
export const dateShort = f({ day: '2-digit', month: 'short' });
export const monthYear = f({ month: 'short', year: '2-digit' });
export const time = f({ hour: '2-digit', minute: '2-digit' });
export const timeSec = f({ hour: '2-digit', minute: '2-digit', second: '2-digit' });
export const dateTime = f({ day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
export const dateTimeFull = f({
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
});
export const tzLabel = () => (prefs.get('timezone') === 'local' ? 'local' : 'UTC');

export const tone = (v) => (!ok(v) || Math.abs(v) < 1e-9 ? '' : v > 0 ? 'pos' : 'neg');
export const plural = (n, one, many) => `${int(n)} ${n === 1 ? one : many}`;
export const bytes = (v) => (ok(v) ? (v >= 1048576 ? `${num(v / 1048576, 1)} MB` : `${num(v / 1024, 0)} KB`) : DASH);
