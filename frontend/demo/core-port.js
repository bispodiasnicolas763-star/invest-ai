/**
 * DEMO: porta em JavaScript das fórmulas do núcleo, usada só para gerar dados
 * demonstrativos com o formato e a aritmética corretos. O núcleo Python continua sendo
 * a única autoridade: no modo API nada deste arquivo é executado.
 * tests/parity.test.mjs compara estas funções com a saída do Python real.
 */
import { mean, std } from '../assets/js/lib/stats.js';

/** Espelho de config/settings.py no commit de referência, somente leitura. */
export const CORE_SETTINGS = Object.freeze({
  MODE: 'SIMULATION',
  MAX_DAILY_LOSS_PERCENT: 1.0,
  MAX_TRADE_RISK_PERCENT: 0.5,
  MAX_EXPOSURE_PERCENT: 20.0,
  ATR_PERIOD: 14,
  ATR_STOP_MULTIPLIER: 2.0,
});
export const ENGINE_DEFAULTS = Object.freeze({ initial_balance: 1000, fee_rate: 0.001, slippage_rate: 0.0005 });
export const MINIMUM_SCORE = 70;

const round = (v, d) => Number(v.toFixed(d));

export function analyzeMarket(prices) {
  if (prices.length < 20) throw new Error('Necessario fornecer pelo menos 20 precos.');
  const short = mean(prices.slice(-5));
  const long = mean(prices.slice(-20));
  const changes = prices
    .slice(1)
    .map((p, i) => p - prices[i])
    .slice(-14);
  const gain = changes.filter((x) => x > 0).reduce((s, x) => s + x, 0) / 14;
  const loss = changes.filter((x) => x < 0).reduce((s, x) => s - x, 0) / 14;
  const rsi = loss === 0 ? (gain > 0 ? 100 : 50) : 100 - 100 / (1 + gain / loss);
  const vol = std(prices.slice(1).map((p, i) => p / prices[i] - 1)) * 100;
  const sinal = short > long && rsi < 70 ? 'POSSIVEL_ALTA' : short < long && rsi > 30 ? 'POSSIVEL_BAIXA' : 'NEUTRO';
  return {
    preco: round(prices.at(-1), 6),
    media_curta: round(short, 6),
    media_longa: round(long, 6),
    rsi: round(rsi, 2),
    volatilidade_percentual: round(vol, 4),
    sinal,
    execucao: 'DESATIVADA',
  };
}

export function evaluateStrategy(prices) {
  const r = analyzeMarket(prices);
  const spread = (Math.abs(r.media_curta - r.media_longa) / r.preco) * 100;
  const regime = spread <= 0.5 ? 'LATERAL' : r.media_curta > r.media_longa ? 'ALTA' : 'BAIXA';
  const sinal = regime === 'LATERAL' ? 'NEUTRO' : r.sinal;
  return {
    regime,
    sinal,
    rsi: r.rsi,
    diferenca_medias_percentual: round(spread, 4),
    decisao: sinal === 'NEUTRO' ? 'AGUARDAR' : 'OPORTUNIDADE_PARA_ESTUDO',
  };
}

export function decide(ativo, { rsi, volatilidade_percentual: vol, sinal, regime }) {
  let score = 0;
  const motivos = [];
  if (sinal === 'POSSIVEL_ALTA') {
    score += 35;
    motivos.push('Tendencia potencial de alta');
  } else if (sinal === 'POSSIVEL_BAIXA') {
    score += 35;
    motivos.push('Tendencia potencial de baixa');
  } else motivos.push('Sem tendencia definida');
  if (regime === 'ALTA' || regime === 'BAIXA') {
    score += 20;
    motivos.push('Regime direcional');
  }
  if (rsi >= 35 && rsi <= 65) {
    score += 20;
    motivos.push('RSI em faixa intermediaria');
  } else if (rsi >= 25 && rsi <= 75) score += 10;
  if (vol >= 0.1 && vol <= 3) {
    score += 15;
    motivos.push('Volatilidade moderada');
  } else if (vol <= 5) score += 5;
  const direcao = sinal === 'POSSIVEL_ALTA' ? 'COMPRA' : sinal === 'POSSIVEL_BAIXA' ? 'VENDA' : 'AGUARDAR';
  if (direcao === 'AGUARDAR') score = 0;
  return {
    ativo,
    direcao,
    pontuacao: score,
    status: direcao !== 'AGUARDAR' && score >= MINIMUM_SCORE ? 'OPORTUNIDADE_PARA_SIMULACAO' : 'REJEITADA',
    motivos,
    execucao: 'DESATIVADA',
  };
}

export function averageTrueRange(bars, period = CORE_SETTINGS.ATR_PERIOD) {
  const tr = [];
  for (let i = 1; i < bars.length; i++)
    tr.push(Math.max(bars[i].h - bars[i].l, Math.abs(bars[i].h - bars[i - 1].c), Math.abs(bars[i].l - bars[i - 1].c)));
  let a = tr.slice(0, period).reduce((s, x) => s + x, 0) / period;
  for (const x of tr.slice(period)) a = (a * (period - 1) + x) / period;
  return a;
}

/** RiskManager.evaluate com SimulationEngine acoplado. "account" traz o estado da conta. */
export function evaluateRisk({ entry, stop, side }, account, settings = CORE_SETTINGS) {
  const blocked = (reason, extra = {}) => ({ status: 'BLOQUEADO', reason, execution: 'DISABLED', ...extra });
  if (!(entry > 0 && stop > 0)) throw new Error('Precos devem ser positivos.');
  if (entry === stop) throw new Error('Stop deve ser diferente da entrada.');
  if (side === 'LONG' && stop >= entry) throw new Error('Stop LONG deve ficar abaixo da entrada.');
  if (side === 'SHORT' && stop <= entry) throw new Error('Stop SHORT deve ficar acima da entrada.');

  const capital = account.initial_balance;
  const dailyLimit = (capital * settings.MAX_DAILY_LOSS_PERCENT) / 100;
  const accumulated = Math.max(0, -account.daily_net_pnl);
  const remainingDaily = dailyLimit - accumulated;
  if (remainingDaily <= 1e-12) {
    return blocked('LIMITE_DIARIO_ATINGIDO', {
      limite_diario: round(dailyLimit, 4),
      perda_acumulada: round(accumulated, 4),
      pnl_realizado_diario: round(account.daily_net_pnl, 4),
    });
  }
  const riskLimit = (capital * settings.MAX_TRADE_RISK_PERCENT) / 100;
  const effective = Math.min(riskLimit, remainingDaily);
  const { fee_rate: fee, slippage_rate: slip } = account;
  const long = side === 'LONG';
  const entryX = entry * (long ? 1 + slip : 1 - slip);
  const stopX = stop * (long ? 1 - slip : 1 + slip);
  const lossPerUnit = (long ? entryX - stopX : stopX - entryX) + entryX * fee + stopX * fee;
  const exposureLimit = (capital * settings.MAX_EXPOSURE_PERCENT) / 100;
  const remainingExposure = Math.max(0, exposureLimit - account.reserved_exposure);
  if (remainingExposure <= 1e-12) {
    return blocked('LIMITE_DE_EXPOSICAO_ATINGIDO', {
      exposicao_atual: round(account.reserved_exposure, 4),
      limite_exposicao: round(exposureLimit, 4),
    });
  }
  if (account.cash_balance <= 0) return blocked('SALDO_DISPONIVEL_INSUFICIENTE');
  const quantity = Math.min(
    effective / lossPerUnit,
    remainingExposure / entryX,
    account.cash_balance / (entryX * (1 + fee)),
  );
  if (!Number.isFinite(quantity) || quantity <= 0) return blocked('QUANTIDADE_INSUFICIENTE');
  return {
    status: 'APROVADO_PARA_SIMULACAO',
    capital: round(capital, 2),
    side,
    risco_original: round(riskLimit, 4),
    risco_efetivo: round(effective, 4),
    limite_diario: round(dailyLimit, 4),
    perda_acumulada: round(accumulated, 4),
    pnl_realizado_diario: round(account.daily_net_pnl, 4),
    perda_diaria_restante: round(remainingDaily, 4),
    preco_entrada_estimado: round(entryX, 8),
    preco_stop_estimado: round(stopX, 8),
    perda_por_unidade: round(lossPerUnit, 8),
    custos_estimados: round(quantity * (entryX * fee + stopX * fee), 8),
    quantidade_calculada: round(quantity, 8),
    exposicao: round(quantity * entryX, 4),
    exposicao_atual: round(account.reserved_exposure, 4),
    exposicao_restante: round(remainingExposure, 4),
    saldo_disponivel: round(account.cash_balance, 4),
    perda_potencial: round(quantity * lossPerUnit, 4),
    execution: 'DISABLED',
  };
}

/** Conta virtual em memória com a contabilidade de SimulationEngine. */
export class DemoAccount {
  constructor(cfg = ENGINE_DEFAULTS) {
    Object.assign(this, cfg);
    this.cash_balance = cfg.initial_balance;
    this.positions = [];
    this.events = [];
    this.snapshots = [];
    this.peak = cfg.initial_balance;
  }
  open_() {
    return this.positions.filter((p) => p.status === 'OPEN');
  }
  reserved() {
    return this.open_().reduce((s, p) => s + p.entry_notional, 0);
  }
  dailyPnl(now) {
    const day = new Date(now).toISOString().slice(0, 10);
    return this.positions
      .filter((p) => p.status === 'CLOSED' && p.closed_at.slice(0, 10) === day)
      .reduce((s, p) => s + p.net_pnl, 0);
  }
  state(now) {
    return {
      initial_balance: this.initial_balance,
      cash_balance: this.cash_balance,
      reserved_exposure: this.reserved(),
      daily_net_pnl: this.dailyPnl(now),
      fee_rate: this.fee_rate,
      slippage_rate: this.slippage_rate,
    };
  }
  open(now, asset, side, quantity, market, stop) {
    if (!(quantity > 0 && market > 0)) throw new Error('Quantidade e preco devem ser positivos.');
    const price = market * (side === 'LONG' ? 1 + this.slippage_rate : 1 - this.slippage_rate);
    const notional = quantity * price;
    const fee = notional * this.fee_rate;
    const at = new Date(now).toISOString();
    if (this.reserved() + notional > (this.initial_balance * CORE_SETTINGS.MAX_EXPOSURE_PERCENT) / 100 + 1e-8)
      throw new Error('Limite de exposicao da conta excedido.');
    if (this.cash_balance + 1e-8 < notional + fee) throw new Error('Saldo virtual insuficiente.');
    this.cash_balance -= notional + fee;
    const p = {
      id: this.positions.length + 1,
      account_id: 1,
      asset,
      side,
      quantity,
      entry_price: price,
      entry_notional: notional,
      entry_fee: fee,
      opened_at: at,
      status: 'OPEN',
      closed_at: null,
      exit_price: null,
      gross_pnl: null,
      net_pnl: null,
      stop_price: stop,
    };
    this.positions.push(p);
    this.events.push({
      id: this.events.length + 1,
      account_id: 1,
      position_id: p.id,
      action: 'OPEN',
      asset,
      side,
      quantity,
      execution_price: price,
      fee,
      gross_pnl: 0,
      net_pnl: 0,
      created_at: at,
    });
    return p;
  }
  close(now, p, market) {
    const long = p.side === 'LONG';
    const price = market * (long ? 1 - this.slippage_rate : 1 + this.slippage_rate);
    const fee = p.quantity * price * this.fee_rate;
    const gross = (long ? price - p.entry_price : p.entry_price - price) * p.quantity;
    const at = new Date(now).toISOString();
    Object.assign(p, {
      status: 'CLOSED',
      closed_at: at,
      exit_price: price,
      gross_pnl: gross,
      net_pnl: gross - p.entry_fee - fee,
    });
    this.cash_balance += p.entry_notional + gross - fee;
    this.events.push({
      id: this.events.length + 1,
      account_id: 1,
      position_id: p.id,
      action: 'CLOSE',
      asset: p.asset,
      side: p.side,
      quantity: p.quantity,
      execution_price: price,
      fee,
      gross_pnl: gross,
      net_pnl: p.net_pnl,
      created_at: at,
    });
    return p;
  }
  valuation(prices) {
    let gross = 0;
    let fees = 0;
    let net = 0;
    let reserved = 0;
    const positions = this.open_().map((p) => {
      const long = p.side === 'LONG';
      const mark = prices[p.asset];
      const exit = mark * (long ? 1 - this.slippage_rate : 1 + this.slippage_rate);
      const g = (long ? exit - p.entry_price : p.entry_price - exit) * p.quantity;
      const f = p.quantity * exit * this.fee_rate;
      const n = g - p.entry_fee - f;
      gross += g;
      fees += f;
      net += n;
      reserved += p.entry_notional;
      return {
        position_id: p.id,
        asset: p.asset,
        side: p.side,
        quantity: p.quantity,
        entry_price: p.entry_price,
        mark_price: mark,
        hypothetical_exit_price: exit,
        entry_fee: p.entry_fee,
        estimated_exit_fee: f,
        unrealized_gross_pnl: g,
        unrealized_net_pnl: n,
      };
    });
    const closed = this.positions.filter((p) => p.status === 'CLOSED');
    const realized = closed.reduce((s, p) => s + p.net_pnl, 0);
    const equity = this.cash_balance + reserved + gross - fees;
    const reconciliation = this.initial_balance + realized + net;
    return {
      name: 'default',
      initial_balance: this.initial_balance,
      cash_balance: this.cash_balance,
      reserved_exposure: reserved,
      realized_net_pnl: realized,
      realized_gross_pnl: closed.reduce((s, p) => s + p.gross_pnl, 0),
      unrealized_gross_pnl: gross,
      unrealized_net_pnl: net,
      estimated_exit_fees: fees,
      equity,
      equity_reconciliation: reconciliation,
      reconciliation_difference: equity - reconciliation,
      open_positions: positions.length,
      closed_positions: closed.length,
      positions,
      execution: 'DISABLED',
    };
  }
  snapshot(now, prices) {
    const v = this.valuation(prices);
    this.peak = Math.max(this.peak, v.equity);
    const dd = Math.max(0, this.peak - v.equity);
    this.snapshots.push({
      id: this.snapshots.length + 1,
      account_id: 1,
      created_at: new Date(now).toISOString(),
      equity: v.equity,
      cash_balance: v.cash_balance,
      reserved_exposure: v.reserved_exposure,
      realized_net_pnl: v.realized_net_pnl,
      unrealized_net_pnl: v.unrealized_net_pnl,
      open_positions: v.open_positions,
      peak_equity: this.peak,
      drawdown_amount: dd,
      drawdown_pct: (dd / this.peak) * 100,
    });
  }
}
