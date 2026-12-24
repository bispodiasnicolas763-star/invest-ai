/**
 * DEMO: motor de backtest em memória, sobre preços sintéticos.
 * Sinal no fechamento da barra i, execução na abertura de i+1, para não usar informação
 * do futuro. Stop verificado dentro da barra; em gap, sai pelo preço de abertura.
 * Dimensionamento igual ao do Risk Manager: 0,5% de risco e 20% de exposição máxima.
 */
import { candles, demoAsset } from './markets.js';
import { strategyById, defaultParams } from './strategies.js';
import { atr } from '../assets/js/lib/indicators.js';
import { CORE_SETTINGS } from './core-port.js';
import { intervalMs } from '../config/markets.config.js';
import { returnsOf, drawdownSeries, sharpe, sortino, tradeStats } from '../assets/js/lib/stats.js';

const YEAR = 365 * 86_400_000;
const memo = new Map();

function metrics(equity, trades, perYear, first) {
  const r = returnsOf(equity);
  const t = tradeStats(trades.map((x) => x.net_pnl));
  return {
    total_return_pct: equity.length ? (equity.at(-1) / first - 1) * 100 : 0,
    max_drawdown_pct: equity.length ? Math.min(...drawdownSeries([first, ...equity])) : 0,
    sharpe: sharpe(r, perYear),
    sortino: sortino(r, perYear),
    profit_factor: t.profitFactor,
    win_rate_pct: t.winRate,
    expectancy: t.expectancy,
    trades: t.count,
    wins: t.wins,
    losses: t.losses,
    avg_win: t.avgWin,
    avg_loss: t.avgLoss,
    best: t.best,
    worst: t.worst,
  };
}

export function runBacktest(req) {
  const {
    strategy_id,
    asset,
    interval,
    initial_capital: capital,
    fee_rate: fee,
    slippage_rate: slip,
    oos_pct = 30,
    from = null,
    to = null,
  } = req;
  const strategy = strategyById(strategy_id);
  if (!strategy) throw new Error('Estratégia desconhecida.');
  if (!strategy.signals) {
    const e = new Error('Esta estratégia ainda não tem motor de avaliação.');
    e.code = 'NOT_IMPLEMENTED';
    throw e;
  }
  const params = { ...defaultParams(strategy), ...req.params };
  if (params.fast !== undefined && params.fast >= params.slow)
    throw new Error('A média curta precisa ser menor que a longa.');
  const key = JSON.stringify([strategy_id, params, asset, interval, capital, fee, slip, oos_pct, from, to]);
  if (memo.has(key)) return memo.get(key);

  const all = candles(asset, interval);
  if (!all) throw new Error('Ativo desconhecido.');
  const bars = all.filter((b) => (from === null || b.t >= from) && (to === null || b.t <= to));
  if (bars.length < 150)
    throw new Error(`O intervalo escolhido tem ${bars.length} barras. São necessárias pelo menos 150.`);

  const want = strategy.signals(bars, params);
  const range = atr(bars, CORE_SETTINGS.ATR_PERIOD);
  const equity = [];
  const trades = [];
  let cash = capital;
  let pos = null;
  let lock = 0;
  let costs = 0;
  let barsIn = 0;

  const close = (i, price, reason) => {
    const x = price * (pos.side === 1 ? 1 - slip : 1 + slip);
    const f = pos.qty * x * fee;
    const gross = (x - pos.entry) * pos.side * pos.qty;
    const net = gross - pos.fee - f;
    cash += gross - f;
    costs += pos.fee + f + pos.qty * (pos.entry + x) * slip;
    trades.push({
      id: trades.length + 1,
      side: pos.side === 1 ? 'LONG' : 'SHORT',
      opened_at: bars[pos.i].t,
      closed_at: bars[i].t,
      entry_price: pos.entry,
      exit_price: x,
      stop_price: pos.stop,
      quantity: pos.qty,
      gross_pnl: gross,
      net_pnl: net,
      bars: i - pos.i,
      exit_reason: reason,
    });
    pos = null;
  };

  for (let i = 0; i < bars.length; i++) {
    const b = bars[i];
    if (i > 0) {
      const w = want[i - 1];
      if (pos && w !== pos.side) close(i, b.o, 'SINAL');
      if (lock && w !== lock) lock = 0;
      if (!pos && w !== 0 && w !== lock && range[i - 1]) {
        const entry = b.o * (1 + w * slip);
        const stop = b.o - w * range[i - 1] * CORE_SETTINGS.ATR_STOP_MULTIPLIER;
        const sx = stop * (1 - w * slip);
        const perUnit = (entry - sx) * w + (entry + sx) * fee;
        const qty = Math.min(
          (capital * CORE_SETTINGS.MAX_TRADE_RISK_PERCENT) / 100 / perUnit,
          (capital * CORE_SETTINGS.MAX_EXPOSURE_PERCENT) / 100 / entry,
        );
        if (stop > 0 && perUnit > 0 && qty > 0) {
          pos = { side: w, entry, stop, qty, fee: qty * entry * fee, i };
          cash -= pos.fee;
        }
      }
      if (pos && (pos.side === 1 ? b.l <= pos.stop : b.h >= pos.stop)) {
        const s = pos.side;
        close(i, s === 1 ? Math.min(pos.stop, b.o) : Math.max(pos.stop, b.o), 'STOP');
        lock = s;
      }
    }
    if (pos) barsIn++;
    equity.push(cash + (pos ? (b.c - pos.entry) * pos.side * pos.qty : 0));
  }
  if (pos) {
    close(bars.length - 1, bars.at(-1).c, 'FIM_DO_PERIODO');
    equity[equity.length - 1] = cash;
  }

  const isCrypto = demoAsset(asset).cls === 'cripto';
  const perYear = (YEAR / intervalMs(interval)) * (isCrypto ? 1 : 5 / 7);
  const cut = oos_pct > 0 ? Math.floor(bars.length * (1 - oos_pct / 100)) : bars.length;
  const cutT = cut < bars.length ? bars[cut].t : null;
  const maxNotional = (capital * CORE_SETTINGS.MAX_EXPOSURE_PERCENT) / 100;
  const out = {
    id: `demo-${Math.abs([...key].reduce((h, c) => (Math.imul(h, 31) + c.charCodeAt(0)) | 0, 7)).toString(36)}`,
    request: {
      strategy_id,
      strategy_name: strategy.name,
      version: strategy.version,
      params,
      asset,
      interval,
      initial_capital: capital,
      fee_rate: fee,
      slippage_rate: slip,
      oos_pct,
      from: bars[0].t,
      to: bars.at(-1).t,
    },
    nature: 'HISTORICO_SINTETICO',
    bars: bars.length,
    metrics: {
      ...metrics(equity, trades, perYear, capital),
      final_equity: equity.at(-1),
      costs,
      exposure_time_pct: (barsIn / bars.length) * 100,
    },
    in_sample: metrics(
      equity.slice(0, cut),
      trades.filter((t) => cutT === null || t.closed_at < cutT),
      perYear,
      capital,
    ),
    out_of_sample:
      cutT === null
        ? null
        : metrics(
            equity.slice(cut),
            trades.filter((t) => t.closed_at >= cutT),
            perYear,
            equity[cut - 1],
          ),
    split_at: cutT,
    equity: equity.map((v, i) => [bars[i].t, v]),
    benchmark: bars.map((b) => [b.t, capital + maxNotional * (b.c / bars[0].o - 1)]),
    trades,
  };
  if (memo.size > 120) memo.delete(memo.keys().next().value);
  memo.set(key, out);
  return out;
}

export const COST = { initial_capital: 1000, fee_rate: 0.001, slippage_rate: 0.0005 };
export const quick = (strategy_id, asset = 'BTCUSDT', interval = '4h', params = {}, extra = {}) =>
  runBacktest({ strategy_id, asset, interval, params, ...COST, ...extra });
