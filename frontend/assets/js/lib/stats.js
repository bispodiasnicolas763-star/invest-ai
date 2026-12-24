/** Estatística de desempenho. Definições documentadas em docs/ARQUITETURA.md. */
export const mean = (a) => (a.length ? a.reduce((s, x) => s + x, 0) / a.length : 0);
export const std = (a) => {
  const m = mean(a);
  return a.length ? Math.sqrt(mean(a.map((x) => (x - m) ** 2))) : 0;
};

export function returnsOf(equity) {
  const out = [];
  for (let i = 1; i < equity.length; i++) out.push(equity[i] / equity[i - 1] - 1);
  return out;
}

export function drawdownSeries(equity) {
  let peak = -Infinity;
  return equity.map((v) => {
    peak = Math.max(peak, v);
    return peak > 0 ? ((v - peak) / peak) * 100 : 0;
  });
}

/** Sharpe anualizado, taxa livre de risco zero. */
export function sharpe(returns, periodsPerYear) {
  const s = std(returns);
  return s > 0 ? (mean(returns) / s) * Math.sqrt(periodsPerYear) : null;
}

/** Sortino anualizado, alvo zero, desvio calculado sobre todos os períodos. */
export function sortino(returns, periodsPerYear) {
  const d = Math.sqrt(mean(returns.map((r) => Math.min(0, r) ** 2)));
  return d > 0 ? (mean(returns) / d) * Math.sqrt(periodsPerYear) : null;
}

export function tradeStats(pnls) {
  const wins = pnls.filter((x) => x > 0);
  const losses = pnls.filter((x) => x <= 0);
  const gross = wins.reduce((s, x) => s + x, 0);
  const loss = -losses.reduce((s, x) => s + x, 0);
  return {
    count: pnls.length,
    wins: wins.length,
    losses: losses.length,
    winRate: pnls.length ? (wins.length / pnls.length) * 100 : null,
    profitFactor: loss > 0 ? gross / loss : null,
    expectancy: pnls.length ? mean(pnls) : null,
    avgWin: wins.length ? gross / wins.length : null,
    avgLoss: losses.length ? -loss / losses.length : null,
    best: pnls.length ? Math.max(...pnls) : null,
    worst: pnls.length ? Math.min(...pnls) : null,
  };
}

export function histogram(values, bins = 12) {
  if (!values.length) return [];
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const w = (hi - lo) / bins || 1;
  const out = Array.from({ length: bins }, (_, i) => ({ from: lo + i * w, to: lo + (i + 1) * w, count: 0 }));
  for (const v of values) out[Math.min(bins - 1, Math.floor((v - lo) / w))].count++;
  return out;
}
