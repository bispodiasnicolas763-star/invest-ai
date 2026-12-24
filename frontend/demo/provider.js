/**
 * DEMO: responde aos mesmos contratos da API planejada, no mesmo formato bruto.
 * As respostas passam pelo mesmo UI Adapter que o backend usará.
 */
import { DEMO_NOW, ASSETS, candles, quote } from './markets.js';
import { scenario } from './scenario.js';
import { CORE_SETTINGS, ENGINE_DEFAULTS, evaluateRisk } from './core-port.js';
import { STRATEGIES } from './strategies.js';
import { runBacktest, quick } from './backtest-engine.js';
import { experiments, versions, criteria, CHANGELOG } from './learning.js';
import { ITEMS } from './knowledge.js';
import { MODELS, answer, reports, hypothesesList } from './ai.js';
import { MODULES } from '../config/modules.registry.js';

const iso = (t) => new Date(t).toISOString();

function gate() {
  const { account } = scenario();
  const s = account.state(DEMO_NOW);
  const S = CORE_SETTINGS;
  const cap = s.initial_balance;
  const daily = (cap * S.MAX_DAILY_LOSS_PERCENT) / 100;
  const loss = Math.max(0, -s.daily_net_pnl);
  const exposure = (cap * S.MAX_EXPOSURE_PERCENT) / 100;
  const reason =
    daily - loss <= 1e-12
      ? 'LIMITE_DIARIO_ATINGIDO'
      : exposure - s.reserved_exposure <= 1e-6
        ? 'LIMITE_DE_EXPOSICAO_ATINGIDO'
        : s.cash_balance <= 0
          ? 'SALDO_DISPONIVEL_INSUFICIENTE'
          : null;
  return {
    gate: { status: reason ? 'BLOQUEADO' : 'LIBERADO_PARA_SIMULACAO', reason },
    capital: cap,
    limite_diario: daily,
    perda_acumulada: loss,
    pnl_realizado_diario: s.daily_net_pnl,
    limite_exposicao: exposure,
    exposicao_atual: s.reserved_exposure,
    risco_por_operacao: (cap * S.MAX_TRADE_RISK_PERCENT) / 100,
    saldo_disponivel: s.cash_balance,
    evaluated_at: iso(DEMO_NOW),
    execution: 'DISABLED',
  };
}

const handlers = {
  health: () => ({ app: 'INVEST AI', version: '0.1.0', mode: 'SIMULATION', execution: 'DISABLED' }),
  'system.modules': () =>
    MODULES.map((m) => ({
      id: m.id,
      state: m.code === 'core' ? 'NAO_CONECTADO' : m.code === 'disabled' ? 'DESATIVADO' : 'PLANEJADO',
      detail: null,
    })),
  'system.events': () => {
    const { records, account } = scenario();
    const ev = records.slice(-90).map((r) => ({
      at: iso(Date.parse(`${r.created_at.replace(' ', 'T')}Z`)),
      level: r.reason.risk_assessment?.status === 'BLOQUEADO' ? 'aviso' : 'info',
      source: r.reason.risk_assessment ? 'risk' : 'orchestrator',
      message:
        r.reason.risk_assessment?.status === 'BLOQUEADO'
          ? `${r.asset}: entrada bloqueada, ${r.reason.risk_assessment.reason}`
          : `${r.asset}: decisão ${r.id} registrada, ${r.action}, ${r.reason.pontuacao} pontos`,
    }));
    const op = account.events.slice(-20).map((e) => ({
      at: e.created_at,
      level: 'info',
      source: 'simulation',
      message: `${e.asset}: posição simulada ${e.position_id} ${e.action === 'OPEN' ? 'aberta' : 'encerrada'}, ${e.side}`,
    }));
    return [...ev, ...op].sort((a, b) => b.at.localeCompare(a.at)).slice(0, 80);
  },
  'system.resources': () => null,

  'account.summary': () => {
    const { account, prices } = scenario();
    const last = account.snapshots.at(-1);
    return {
      ...account.valuation(prices),
      peak_equity: last.peak_equity,
      drawdown_amount: last.drawdown_amount,
      drawdown_pct: last.drawdown_pct,
      max_drawdown_pct: Math.max(...account.snapshots.map((x) => x.drawdown_pct)),
      daily_realized_pnl: account.dailyPnl(DEMO_NOW),
      currency: 'USDT',
      valued_at: last.created_at,
    };
  },
  'account.equity': ({ limit = 540 }) => scenario().account.snapshots.slice(-limit),
  'account.positions': ({ status }) => {
    const { account, prices } = scenario();
    const val = new Map(account.valuation(prices).positions.map((p) => [p.position_id, p]));
    return account.positions
      .filter((p) => !status || p.status === status)
      .map((p) => ({
        ...p,
        mark_price: val.get(p.id)?.mark_price ?? null,
        unrealized_net_pnl: val.get(p.id)?.unrealized_net_pnl ?? null,
      }))
      .reverse();
  },
  'account.events': ({ limit = 40 }) => scenario().account.events.slice(-limit).reverse(),

  'markets.assets': () => {
    scenario();
    return ASSETS.map((a) => {
      const q = quote(a.symbol);
      return {
        symbol: a.symbol,
        name: a.name,
        asset_class: a.cls,
        currency: a.currency,
        in_core: a.core,
        last: q.last,
        previous_24h: q.prev,
        high_24h: q.high,
        low_24h: q.low,
        volume_24h: q.volume,
        spark: q.spark,
      };
    });
  },
  'markets.candles': ({ asset, interval, limit = 1500 }) => {
    scenario();
    const c = candles(asset, interval);
    return c && { asset, interval, candles: c.slice(-limit).map((b) => [b.t, b.o, b.h, b.l, b.c, b.v]) };
  },
  'analysis.latest': () => {
    const { _prices, ...r } = scenario().report;
    return r;
  },
  'decisions.list': ({ limit = 60, only }) => {
    let l = scenario().records;
    if (only === 'direcionais') l = l.filter((r) => r.action !== 'AGUARDAR');
    return l
      .slice(-limit)
      .reverse()
      .map((r) => ({ ...r, reason: JSON.stringify(r.reason) }));
  },

  'risk.limits': () => ({ ...CORE_SETTINGS, ...ENGINE_DEFAULTS, source: 'config/settings.py', editable: false }),
  'risk.state': gate,
  'risk.decisions': ({ limit = 80 }) =>
    scenario()
      .records.filter((r) => r.reason.risk_assessment)
      .slice(-limit)
      .reverse()
      .map((r) => ({
        id: r.id,
        asset: r.asset,
        side: r.action === 'COMPRA' ? 'LONG' : 'SHORT',
        created_at: r.created_at,
        simulation_status: r.reason.analise.simulation_status,
        simulation_error: r.reason.analise.simulation_error,
        stop: r.reason.analise.stop_inicial,
        risk_assessment: r.reason.risk_assessment,
      })),
  'risk.evaluate': ({ entry, stop, side }) => evaluateRisk({ entry, stop, side }, scenario().account.state(DEMO_NOW)),

  'strategies.list': () => {
    scenario();
    return STRATEGIES.map(({ signals, ...s }) => ({ ...s, runnable: !!signals }));
  },
  'strategies.experiments': () => {
    scenario();
    return STRATEGIES.filter((s) => s.signals).flatMap((s) =>
      ['BTCUSDT', 'ETHUSDT', 'XRPUSDT'].map((asset) => {
        const r = quick(s.id, asset);
        return {
          id: r.id,
          strategy_id: s.id,
          strategy_name: s.name,
          version: s.version,
          asset,
          interval: '4h',
          bars: r.bars,
          metrics: r.metrics,
          oos_sharpe: r.out_of_sample.sharpe,
        };
      }),
    );
  },
  'backtests.run': (req) => {
    scenario();
    return runBacktest(req);
  },

  'ai.models': () => MODELS,
  'ai.threads': () => [],
  'ai.reports': () => reports(),
  'ai.hypotheses': () => {
    scenario();
    return hypothesesList();
  },
  'ai.message': ({ text }) => {
    scenario();
    return { model: 'respondedor-demo', ...answer(text) };
  },

  'knowledge.items': () => ITEMS,
  'knowledge.search': () => {
    const e = new Error('A busca semântica por vetores precisa de um modelo de embeddings no backend.');
    e.code = 'NOT_IMPLEMENTED';
    throw e;
  },
  'knowledge.index': () => ({
    items: ITEMS.length,
    documents_indexed: 0,
    chunks: 0,
    embedding_model: null,
    last_run: null,
  }),

  'learning.experiments': () => {
    scenario();
    return experiments();
  },
  'learning.versions': () => {
    scenario();
    return versions();
  },
  'learning.criteria': () => {
    scenario();
    return criteria();
  },
  'learning.changelog': () => CHANGELOG,
  'learning.models': () => null,
};

/** Procedência padrão por contrato. A bibliografia é real; o resto é sintético. */
const PROVENANCE = { 'knowledge.items': 'REFERENCIA', 'risk.limits': 'ESPELHO' };

export function selectScenario(id) {
  scenario(id);
}

export async function demoRequest(id, params = {}) {
  const fn = handlers[id];
  if (!fn) {
    const e = new Error('Contrato sem dado demonstrativo.');
    e.code = 'NOT_IMPLEMENTED';
    throw e;
  }
  await null;
  return { meta: { provenance: PROVENANCE[id] ?? 'DEMO', generated_at: iso(DEMO_NOW) }, data: fn(params) ?? null };
}
