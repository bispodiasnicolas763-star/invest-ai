/**
 * DEMO: roda um "orquestrador" em memória sobre 90 dias de candles sintéticos de 4h e
 * guarda conta, decisões e bloqueios. Patrimônio, exposição, risco e histórico saem da
 * mesma simulação, portanto sempre fecham entre si.
 *
 * Diferença em relação ao núcleo: além do stop, o cenário encerra a posição quando o
 * regime deixa de apontar para o lado dela. O núcleo hoje só encerra por stop.
 */
import { DEMO_NOW, candles, setModifier } from './markets.js';
import {
  analyzeMarket,
  evaluateStrategy,
  decide,
  averageTrueRange,
  evaluateRisk,
  DemoAccount,
  CORE_SETTINGS,
} from './core-port.js';

const TRACKED = ['BTCUSDT', 'ETHUSDT', 'XRPUSDT'];
const INTERVAL = '4h';
const MS = 14_400_000;
const STEPS = 540;
const WINDOW = 120;

function analyze(asset, i, at, account, records) {
  const bars = candles(asset, INTERVAL).slice(i - WINDOW + 1, i + 1);
  const prices = bars.map((b) => b.c);
  const market = analyzeMarket(prices);
  const strategy = evaluateStrategy(prices);
  const atr = averageTrueRange(bars);
  const decision = decide(asset, { ...market, sinal: strategy.sinal, regime: strategy.regime });
  const side = decision.direcao === 'COMPRA' ? 'LONG' : decision.direcao === 'VENDA' ? 'SHORT' : null;
  const stop = side ? market.preco + (side === 'LONG' ? -1 : 1) * atr * CORE_SETTINGS.ATR_STOP_MULTIPLIER : null;

  let risk = null;
  let position = null;
  let error = null;
  let riskStatus = side ? 'STOP_DEFINIDO_RISCO_NAO_AVALIADO' : 'NAO_APLICAVEL_SEM_DIRECAO';
  let simStatus = 'NAO_APLICAVEL';

  if (decision.status === 'OPORTUNIDADE_PARA_SIMULACAO') {
    risk = evaluateRisk({ entry: market.preco, stop, side }, account.state(at));
    riskStatus = risk.status;
    if (risk.status === 'BLOQUEADO') simStatus = 'BLOQUEADA_RISCO';
    else if (account.open_().some((p) => p.asset === asset)) {
      simStatus = 'BLOQUEADA_POSICAO_JA_ABERTA';
      error = `Ja existe uma posicao aberta para ${asset}.`;
    } else {
      try {
        position = account.open(at, asset, side, risk.quantidade_calculada, market.preco, stop);
        simStatus = 'POSICAO_SIMULADA_ABERTA';
      } catch (e) {
        simStatus = 'BLOQUEADA_NA_ABERTURA';
        error = e.message;
      }
    }
  }

  const id = records.length + 1;
  records.push({
    id,
    asset,
    action: decision.direcao,
    created_at: new Date(at).toISOString().slice(0, 19).replace('T', ' '),
    reason: {
      pontuacao: decision.pontuacao,
      status: decision.status,
      motivos: decision.motivos,
      analise: {
        market,
        strategy,
        atr,
        atr_period: 14,
        atr_stop_multiplier: 2,
        stop_inicial: stop,
        risk_status: riskStatus,
        risk_assessment: risk,
        simulation_status: simStatus,
        simulation_error: error,
        execution: 'DISABLED',
      },
      risk_status: riskStatus,
      risk_assessment: risk,
      execution: 'DISABLED',
    },
  });

  return {
    ativo: asset,
    preco: market.preco,
    regime: strategy.regime,
    sinal: strategy.sinal,
    rsi: market.rsi,
    volatilidade: market.volatilidade_percentual,
    atr,
    atr_period: 14,
    atr_stop_multiplier: 2,
    stop_inicial: stop,
    idade_ohlc_segundos: 0,
    pontuacao: decision.pontuacao,
    direcao: decision.direcao,
    status: decision.status,
    registro_id: id,
    candles_novos: 1,
    idade_dados_segundos: 0,
    risk_status: riskStatus,
    risk_assessment: risk,
    elegivel_para_simulacao: position !== null,
    simulation_status: simStatus,
    simulation_position: position ? { ...position } : null,
    simulation_error: error,
    execution: 'DISABLED',
  };
}

function simulate() {
  const account = new DemoAccount();
  const records = [];
  let report = null;
  const n = candles(TRACKED[0], INTERVAL).length;
  for (let i = n - STEPS; i < n; i++) {
    const at = candles(TRACKED[0], INTERVAL)[i].t + MS;
    const prices = Object.fromEntries(TRACKED.map((a) => [a, candles(a, INTERVAL)[i].c]));
    for (const p of account.open_()) {
      const hit = p.side === 'LONG' ? prices[p.asset] <= p.stop_price : prices[p.asset] >= p.stop_price;
      const { regime } = evaluateStrategy(
        candles(p.asset, INTERVAL)
          .slice(i - WINDOW + 1, i + 1)
          .map((b) => b.c),
      );
      const against = regime !== (p.side === 'LONG' ? 'ALTA' : 'BAIXA');
      if (hit || against) {
        account.close(at, p, prices[p.asset]);
        p.close_reason = hit ? 'STOP' : 'REGIME';
      }
    }
    const resultados = TRACKED.map((a) => analyze(a, i, at, account, records));
    account.snapshot(at, prices);
    report = {
      sistema: 'INVEST AI',
      modo: 'SIMULATION',
      inicio_utc: new Date(at).toISOString(),
      execucao_real: 'DISABLED',
      resultados,
      erros: [],
      fim_utc: new Date(at + 2100).toISOString(),
      _prices: prices,
    };
  }
  return { account, records, report, prices: report._prices };
}

const smooth = (x) => {
  const y = Math.min(1, Math.max(0, x));
  return y * y * (3 - 2 * y);
};
const HOUR = 3_600_000;

function build(id) {
  setModifier(null);
  if (id === 'exposicao-maxima') {
    setModifier((s, t) => (TRACKED.includes(s) ? 1 + 0.09 * smooth((t - (DEMO_NOW - 80 * HOUR)) / (78 * HOUR)) : 1));
  } else if (id === 'limite-diario') {
    const base = simulate();
    const at = DEMO_NOW - 6 * HOUR;
    const open = base.account.positions
      .filter((p) => Date.parse(p.opened_at) < at && (!p.closed_at || Date.parse(p.closed_at) > at))
      .sort((a, b) => b.entry_notional - a.entry_notional)[0];
    if (open) {
      const f = open.side === 'LONG' ? 0.93 : 1.07;
      setModifier((s, t) => (s === open.asset && t >= at ? f : 1));
    }
  }
  return simulate();
}

let current = null;
let currentId = null;
export function scenario(id = currentId ?? 'normal') {
  if (id !== currentId) {
    current = build(id);
    currentId = id;
  }
  return current;
}
