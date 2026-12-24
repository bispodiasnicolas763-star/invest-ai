/**
 * Indicadores para visualização. RSI e ATR seguem as fórmulas do núcleo
 * (core/intelligence/market.py e atr.py) para que gráfico e decisão coincidam.
 * Todas as funções devolvem uma série alinhada à entrada, com null no aquecimento.
 */
export function sma(v, n) {
  const out = new Array(v.length).fill(null);
  let s = 0;
  for (let i = 0; i < v.length; i++) {
    s += v[i];
    if (i >= n) s -= v[i - n];
    if (i >= n - 1) out[i] = s / n;
  }
  return out;
}

export function ema(v, n) {
  const out = new Array(v.length).fill(null);
  if (v.length < n) return out;
  const k = 2 / (n + 1);
  let e = v.slice(0, n).reduce((a, b) => a + b, 0) / n;
  out[n - 1] = e;
  for (let i = n; i < v.length; i++) {
    e = v[i] * k + e * (1 - k);
    out[i] = e;
  }
  return out;
}

export function rollingStd(v, n) {
  const m = sma(v, n);
  return v.map((_, i) => {
    if (m[i] === null) return null;
    let s = 0;
    for (let j = i - n + 1; j <= i; j++) s += (v[j] - m[i]) ** 2;
    return Math.sqrt(s / n);
  });
}

export function bollinger(v, n = 20, k = 2) {
  const mid = sma(v, n);
  const sd = rollingStd(v, n);
  return {
    mid,
    upper: mid.map((m, i) => (m === null ? null : m + k * sd[i])),
    lower: mid.map((m, i) => (m === null ? null : m - k * sd[i])),
  };
}

/** RSI com média simples das últimas n variações, como no núcleo. */
export function rsi(v, n = 14) {
  return v.map((_, i) => {
    if (i < n) return null;
    let g = 0;
    let l = 0;
    for (let j = i - n + 1; j <= i; j++) {
      const c = v[j] - v[j - 1];
      if (c > 0) g += c;
      else l -= c;
    }
    if (l === 0) return g > 0 ? 100 : 50;
    return 100 - 100 / (1 + g / l);
  });
}

/** ATR com suavização de Wilder, como no núcleo. */
export function atr(candles, n = 14) {
  const out = new Array(candles.length).fill(null);
  let a = 0;
  for (let i = 1; i < candles.length; i++) {
    const { h, l } = candles[i];
    const p = candles[i - 1].c;
    const tr = Math.max(h - l, Math.abs(h - p), Math.abs(l - p));
    if (i <= n) {
      a += tr / n;
      if (i === n) out[i] = a;
    } else {
      a = (a * (n - 1) + tr) / n;
      out[i] = a;
    }
  }
  return out;
}

export function macd(v, fast = 12, slow = 26, signal = 9) {
  const f = ema(v, fast);
  const s = ema(v, slow);
  const line = v.map((_, i) => (s[i] === null || f[i] === null ? null : f[i] - s[i]));
  const start = line.findIndex((x) => x !== null);
  const sig = new Array(v.length).fill(null);
  if (start >= 0)
    ema(line.slice(start), signal).forEach((x, i) => {
      sig[start + i] = x;
    });
  return { line, signal: sig, hist: line.map((x, i) => (x === null || sig[i] === null ? null : x - sig[i])) };
}

/** Volatilidade móvel dos retornos, em %. */
export function rollingVol(v, n = 20) {
  const r = v.map((x, i) => (i ? x / v[i - 1] - 1 : 0));
  return rollingStd(r, n).map((x, i) => (i < n || x === null ? null : x * 100));
}
