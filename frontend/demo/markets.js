/**
 * DEMO: preços sintéticos. Nenhum valor daqui veio de um mercado.
 * A âncora de tempo é fixa para o cenário não se confundir com atividade ao vivo.
 */
import { prng } from './prng.js';
import { intervalMs } from '../config/markets.config.js';

export const DEMO_NOW = Date.UTC(2026, 5, 30, 20, 0, 0);
export const DEMO_DAY = Date.UTC(2026, 5, 30);
const BARS = 1500;
const DAY = 86_400_000;

/** [símbolo, nome, classe, preço-âncora sintético, volatilidade diária, moeda, volume-base, no núcleo] */
export const ASSETS = [
  ['BTCUSDT', 'Bitcoin', 'cripto', 60000, 0.026, 'USDT', 900, true],
  ['ETHUSDT', 'Ethereum', 'cripto', 3000, 0.032, 'USDT', 9000, true],
  ['XRPUSDT', 'XRP', 'cripto', 0.6, 0.036, 'USDT', 4_000_000, true],
  ['SOLUSDT', 'Solana', 'cripto', 150, 0.042, 'USDT', 60_000, false],
  ['EURUSD', 'Euro / dólar', 'forex', 1.08, 0.0045, 'USD', 80_000, false],
  ['GBPUSD', 'Libra / dólar', 'forex', 1.27, 0.0052, 'USD', 60_000, false],
  ['USDJPY', 'Dólar / iene', 'forex', 150, 0.0058, 'JPY', 70_000, false],
  ['USDBRL', 'Dólar / real', 'forex', 5.4, 0.0085, 'BRL', 30_000, false],
  ['PETR4', 'Petrobras PN', 'acoes', 38, 0.018, 'BRL', 2_000_000, false],
  ['VALE3', 'Vale ON', 'acoes', 62, 0.017, 'BRL', 1_500_000, false],
  ['AAPL', 'Apple', 'acoes', 210, 0.014, 'USD', 2_500_000, false],
  ['IBOV', 'Ibovespa', 'indices', 130000, 0.011, 'pts', 400_000, false],
  ['SPX', 'S&P 500', 'indices', 5500, 0.009, 'pts', 500_000, false],
  ['NDX', 'Nasdaq 100', 'indices', 19500, 0.012, 'pts', 450_000, false],
  ['XAUUSD', 'Ouro', 'commodities', 2400, 0.0095, 'USD', 40_000, false],
  ['WTI', 'Petróleo WTI', 'commodities', 78, 0.019, 'USD', 90_000, false],
  ['NATGAS', 'Gás natural', 'commodities', 2.8, 0.034, 'USD', 50_000, false],
].map(([symbol, name, cls, anchor, vol, currency, volume, core]) => ({
  symbol,
  name,
  cls,
  anchor,
  vol,
  currency,
  volume,
  core,
}));

const bySymbol = new Map(ASSETS.map((a) => [a.symbol, a]));
export const demoAsset = (s) => bySymbol.get(s);

/** Modificadores de preço por cenário: (ativo, instante) → fator. */
let modifier = () => 1;
const cache = new Map();
export function setModifier(fn) {
  modifier = fn ?? (() => 1);
  cache.clear();
}

function raw(asset, interval) {
  const ms = intervalMs(interval);
  const rnd = prng(`${asset.symbol}:${interval}:v298`);
  const sigma = asset.vol * Math.sqrt(ms / DAY);
  let last = Math.floor(DEMO_NOW / ms) * ms;
  if (last === DEMO_NOW) last -= ms;

  const times = [];
  for (let t = last; times.length < BARS; t -= ms) {
    const wd = new Date(t).getUTCDay();
    if (asset.cls !== 'cripto' && (wd === 0 || wd === 6)) continue;
    times.unshift(t);
  }

  let drift = 0;
  let left = 0;
  let v = 1;
  let p = 0;
  const bars = [];
  for (let i = 0; i < times.length; i++) {
    if (left-- <= 0) {
      drift = rnd.pick([0.2, 0.15, 0, 0, -0.14, -0.19]);
      left = 25 + Math.floor(rnd() * 70);
    }
    const z = rnd.normal();
    v = Math.min(2.4, Math.max(0.55, 0.9 * v + 0.1 * (0.45 + 0.7 * Math.abs(z))));
    const fat = rnd() < 0.02 ? 2.2 : 1;
    const r = sigma * v * (drift + z * fat);
    const o = p;
    const c = p + r;
    bars.push({
      t: times[i],
      o,
      c,
      h: Math.max(o, c) + Math.abs(rnd.normal()) * sigma * v * 0.45,
      l: Math.min(o, c) - Math.abs(rnd.normal()) * sigma * v * 0.45,
      v: asset.volume * (ms / 3_600_000) * Math.exp(rnd.normal() * 0.35) * (0.6 + 0.6 * Math.abs(z) * v),
    });
    p = c;
  }
  const end = bars.at(-1).c;
  const px = (x) => asset.anchor * Math.exp(x - end);
  return bars.map((b) => ({ t: b.t, o: px(b.o), h: px(b.h), l: px(b.l), c: px(b.c), v: b.v }));
}

export function candles(symbol, interval = '1h') {
  const key = `${symbol}:${interval}`;
  if (!cache.has(key)) {
    const asset = demoAsset(symbol);
    if (!asset) return null;
    const ms = intervalMs(interval);
    cache.set(
      key,
      raw(asset, interval).map((b) => {
        const a = modifier(symbol, b.t);
        const z = modifier(symbol, Math.min(b.t + ms, DEMO_NOW) - 1);
        if (a === 1 && z === 1) return b;
        const o = b.o * a;
        const c = b.c * z;
        return {
          t: b.t,
          o,
          c,
          h: Math.max(o, c, b.h * Math.min(a, z)),
          l: Math.min(o, c, b.l * Math.max(a, z)),
          v: b.v * (a === z ? 1 : 3),
        };
      }),
    );
  }
  return cache.get(key);
}

export function quote(symbol) {
  const h = candles(symbol, '1h');
  const last = h.at(-1).c;
  const window = h.slice(-24);
  return {
    last,
    prev: h.at(-25).c,
    high: Math.max(...window.map((b) => b.h)),
    low: Math.min(...window.map((b) => b.l)),
    volume: window.reduce((s, b) => s + b.v, 0),
    spark: h
      .slice(-48)
      .filter((_, i) => i % 2 === 1)
      .map((b) => b.c),
  };
}
