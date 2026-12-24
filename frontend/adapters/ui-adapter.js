/**
 * UI Adapter: traduz o formato bruto do backend (snake_case, códigos do núcleo) para os
 * modelos que as páginas usam. É a única camada que conhece os nomes de campo do Python.
 * Se um contrato mudar, só este arquivo muda.
 */
import { need, list, toTime, ContractError } from './schema.js';
import { reasonText } from './labels.js';

export { ContractError };

const riskAssessment = (r) =>
  r && {
    status: r.status,
    reason: r.reason ?? null,
    side: r.side ?? null,
    riskLimit: r.risco_original ?? null,
    effectiveRisk: r.risco_efetivo ?? null,
    dailyLimit: r.limite_diario ?? null,
    dailyLoss: r.perda_acumulada ?? null,
    dailyRemaining: r.perda_diaria_restante ?? null,
    entry: r.preco_entrada_estimado ?? null,
    stop: r.preco_stop_estimado ?? null,
    lossPerUnit: r.perda_por_unidade ?? null,
    costs: r.custos_estimados ?? null,
    quantity: r.quantidade_calculada ?? null,
    notional: r.exposicao ?? null,
    exposure: r.exposicao_atual ?? null,
    exposureRemaining: r.exposicao_restante ?? null,
    exposureLimit: r.limite_exposicao ?? null,
    cash: r.saldo_disponivel ?? null,
    potentialLoss: r.perda_potencial ?? null,
  };

const position = (p, w) => {
  need(
    p,
    {
      id: 'number',
      asset: 'string',
      side: 'string',
      quantity: 'number',
      entry_price: 'number',
      entry_notional: 'number',
      entry_fee: 'number',
      opened_at: 'string',
      status: 'string',
      stop_price: 'number?',
      mark_price: 'number?',
      exit_price: 'number?',
      net_pnl: 'number?',
      unrealized_net_pnl: 'number?',
    },
    w,
  );
  const mark = p.mark_price ?? null;
  const stop = p.stop_price ?? null;
  return {
    id: p.id,
    asset: p.asset,
    side: p.side,
    quantity: p.quantity,
    entry: p.entry_price,
    notional: p.entry_notional,
    fee: p.entry_fee,
    openedAt: toTime(p.opened_at, w),
    closedAt: toTime(p.closed_at, w),
    status: p.status,
    exit: p.exit_price ?? null,
    netPnl: p.net_pnl ?? null,
    unrealized: p.unrealized_net_pnl ?? null,
    mark,
    stop,
    /** Risco restante até o stop, sem custos, na moeda da conta. */
    riskToStop:
      stop === null
        ? null
        : Math.max(0, (p.side === 'LONG' ? p.entry_price - stop : stop - p.entry_price) * p.quantity),
    stopDistancePct: stop === null || !mark ? null : (Math.abs(mark - stop) / mark) * 100,
    closeReason: p.close_reason ?? null,
  };
};

const metrics = (m) => ({
  returnPct: m.total_return_pct ?? null,
  maxDrawdownPct: m.max_drawdown_pct ?? null,
  sharpe: m.sharpe ?? null,
  sortino: m.sortino ?? null,
  profitFactor: m.profit_factor ?? null,
  winRate: m.win_rate_pct ?? null,
  expectancy: m.expectancy ?? null,
  trades: m.trades ?? null,
  wins: m.wins ?? null,
  losses: m.losses ?? null,
  avgWin: m.avg_win ?? null,
  avgLoss: m.avg_loss ?? null,
  best: m.best ?? null,
  worst: m.worst ?? null,
  finalEquity: m.final_equity ?? null,
  costs: m.costs ?? null,
  exposureTime: m.exposure_time_pct ?? null,
});

const answer = (r, w) => {
  need(r, { title: 'string', paragraphs: 'array', facts: 'array?', refs: 'array?' }, w);
  return { title: r.title, paragraphs: r.paragraphs.map(String), facts: r.facts ?? [], refs: r.refs ?? [] };
};

const ADAPTERS = {
  health: (r) => need(r, { app: 'string', version: 'string', mode: 'string', execution: 'string' }, 'health'),
  'system.modules': (r) =>
    new Map(
      list(r, 'modules', (m, w) => {
        need(m, { id: 'string', state: 'string', detail: 'string?' }, w);
        return [m.id, { state: m.state, detail: m.detail ?? null }];
      }),
    ),
  'system.events': (r) =>
    list(r, 'events', (e, w) => {
      need(e, { at: 'string', level: 'string', source: 'string', message: 'string' }, w);
      return { at: toTime(e.at, w), level: e.level, source: e.source, message: e.message };
    }),
  'system.resources': (r) => {
    need(
      r,
      {
        cpu_pct: 'number?',
        memory_mb: 'number?',
        memory_pct: 'number?',
        disk_free_mb: 'number?',
        database_mb: 'number?',
        uptime_s: 'number?',
      },
      'resources',
    );
    return {
      cpu: r.cpu_pct ?? null,
      memory: r.memory_mb ?? null,
      memoryPct: r.memory_pct ?? null,
      disk: r.disk_free_mb ?? null,
      database: r.database_mb ?? null,
      uptime: r.uptime_s ?? null,
    };
  },

  'account.summary': (r) => {
    need(
      r,
      {
        initial_balance: 'number',
        cash_balance: 'number',
        reserved_exposure: 'number',
        realized_net_pnl: 'number',
        unrealized_net_pnl: 'number',
        equity: 'number',
        open_positions: 'number',
        closed_positions: 'number',
        peak_equity: 'number?',
        drawdown_pct: 'number?',
        drawdown_amount: 'number?',
        max_drawdown_pct: 'number?',
        daily_realized_pnl: 'number?',
      },
      'account',
    );
    const result = r.equity - r.initial_balance;
    return {
      initial: r.initial_balance,
      equity: r.equity,
      cash: r.cash_balance,
      exposure: r.reserved_exposure,
      exposurePct: (r.reserved_exposure / r.initial_balance) * 100,
      realized: r.realized_net_pnl,
      unrealized: r.unrealized_net_pnl,
      result,
      resultPct: (result / r.initial_balance) * 100,
      dailyRealized: r.daily_realized_pnl ?? null,
      peak: r.peak_equity ?? null,
      drawdownPct: r.drawdown_pct ?? null,
      drawdown: r.drawdown_amount ?? null,
      maxDrawdownPct: r.max_drawdown_pct ?? null,
      open: r.open_positions,
      closed: r.closed_positions,
      currency: r.currency ?? 'USDT',
      valuedAt: toTime(r.valued_at, 'account'),
    };
  },
  'account.equity': (r) =>
    list(r, 'equity', (s, w) => {
      need(s, { created_at: 'string', equity: 'number', drawdown_pct: 'number', reserved_exposure: 'number' }, w);
      return { t: toTime(s.created_at, w), equity: s.equity, drawdown: -s.drawdown_pct, exposure: s.reserved_exposure };
    }),
  'account.positions': (r) => list(r, 'positions', position),
  'account.events': (r) =>
    list(r, 'events', (e, w) => {
      need(
        e,
        {
          id: 'number',
          position_id: 'number',
          action: 'string',
          asset: 'string',
          side: 'string',
          quantity: 'number',
          execution_price: 'number',
          fee: 'number',
          net_pnl: 'number',
          created_at: 'string',
        },
        w,
      );
      return {
        id: e.id,
        positionId: e.position_id,
        action: e.action,
        asset: e.asset,
        side: e.side,
        quantity: e.quantity,
        price: e.execution_price,
        fee: e.fee,
        netPnl: e.net_pnl,
        at: toTime(e.created_at, w),
      };
    }),

  'markets.assets': (r) =>
    list(r, 'assets', (a, w) => {
      need(
        a,
        {
          symbol: 'string',
          name: 'string',
          asset_class: 'string',
          last: 'number',
          previous_24h: 'number',
          high_24h: 'number?',
          low_24h: 'number?',
          volume_24h: 'number?',
          spark: 'array?',
        },
        w,
      );
      return {
        symbol: a.symbol,
        name: a.name,
        cls: a.asset_class,
        currency: a.currency ?? '',
        inCore: a.in_core === true,
        last: a.last,
        changePct: (a.last / a.previous_24h - 1) * 100,
        high: a.high_24h ?? null,
        low: a.low_24h ?? null,
        volume: a.volume_24h ?? null,
        spark: a.spark ?? [],
      };
    }),
  'markets.candles': (r) => {
    need(r, { asset: 'string', interval: 'string', candles: 'array' }, 'candles');
    return {
      asset: r.asset,
      interval: r.interval,
      bars: r.candles.map((c, i) => {
        if (!Array.isArray(c) || c.length < 6 || c.slice(0, 6).some((x) => !Number.isFinite(Number(x))))
          throw new ContractError(`candles[${i}]: esperado [abertura_ms, o, h, l, c, v].`);
        const [t, o, h, l, cl, v] = c.map(Number);
        return { t, o, h, l, c: cl, v };
      }),
    };
  },
  'analysis.latest': (r) => {
    need(r, { inicio_utc: 'string', resultados: 'array', erros: 'array' }, 'analysis');
    return {
      at: toTime(r.fim_utc ?? r.inicio_utc, 'analysis'),
      errors: r.erros.map((e) => ({ asset: e.ativo, message: e.erro })),
      results: list(r.resultados, 'resultados', (x, w) => {
        need(
          x,
          {
            ativo: 'string',
            preco: 'number',
            regime: 'string',
            sinal: 'string',
            rsi: 'number',
            volatilidade: 'number',
            atr: 'number',
            pontuacao: 'number',
            direcao: 'string',
            status: 'string',
            registro_id: 'number',
            risk_status: 'string',
            simulation_status: 'string',
            stop_inicial: 'number?',
          },
          w,
        );
        return {
          asset: x.ativo,
          price: x.preco,
          regime: x.regime,
          signal: x.sinal,
          rsi: x.rsi,
          volatility: x.volatilidade,
          atr: x.atr,
          stop: x.stop_inicial ?? null,
          score: x.pontuacao,
          action: x.direcao,
          status: x.status,
          decisionId: x.registro_id,
          riskStatus: x.risk_status,
          risk: riskAssessment(x.risk_assessment),
          simulation: x.simulation_status,
          simulationError: x.simulation_error ?? null,
          dataAge: x.idade_dados_segundos ?? null,
        };
      }),
    };
  },

  'decisions.list': (r) =>
    list(r, 'decisions', (d, w) => {
      need(d, { id: 'number', asset: 'string', action: 'string', created_at: 'string' }, w);
      let j = d.reason ?? {};
      if (typeof j === 'string') {
        try {
          j = JSON.parse(j);
        } catch {
          throw new ContractError(`${w}: campo "reason" não é JSON.`);
        }
      }
      const a = j.analise ?? {};
      return {
        id: d.id,
        asset: d.asset,
        action: d.action,
        at: toTime(d.created_at, w),
        score: j.pontuacao ?? null,
        status: j.status ?? null,
        reasons: (j.motivos ?? []).map(reasonText),
        riskStatus: j.risk_status ?? null,
        risk: riskAssessment(j.risk_assessment),
        simulation: a.simulation_status ?? null,
        simulationError: a.simulation_error ?? null,
        price: a.market?.preco ?? null,
        rsi: a.market?.rsi ?? null,
        volatility: a.market?.volatilidade_percentual ?? null,
        regime: a.strategy?.regime ?? null,
        spread: a.strategy?.diferenca_medias_percentual ?? null,
        atr: a.atr ?? null,
        stop: a.stop_inicial ?? null,
      };
    }),

  'risk.limits': (r) => {
    need(
      r,
      {
        MAX_DAILY_LOSS_PERCENT: 'number',
        MAX_TRADE_RISK_PERCENT: 'number',
        MAX_EXPOSURE_PERCENT: 'number',
        ATR_PERIOD: 'number',
        ATR_STOP_MULTIPLIER: 'number',
        fee_rate: 'number?',
        slippage_rate: 'number?',
      },
      'limits',
    );
    return {
      dailyLossPct: r.MAX_DAILY_LOSS_PERCENT,
      tradeRiskPct: r.MAX_TRADE_RISK_PERCENT,
      exposurePct: r.MAX_EXPOSURE_PERCENT,
      atrPeriod: r.ATR_PERIOD,
      atrMultiplier: r.ATR_STOP_MULTIPLIER,
      feeRate: r.fee_rate ?? null,
      slippageRate: r.slippage_rate ?? null,
      mode: r.MODE ?? null,
      source: r.source ?? null,
    };
  },
  'risk.state': (r) => {
    need(
      r,
      {
        gate: 'object',
        capital: 'number',
        limite_diario: 'number',
        perda_acumulada: 'number',
        limite_exposicao: 'number',
        exposicao_atual: 'number',
        risco_por_operacao: 'number',
        saldo_disponivel: 'number',
      },
      'risk',
    );
    need(r.gate, { status: 'string', reason: 'string?' }, 'risk.gate');
    return {
      status: r.gate.status,
      blocked: r.gate.status !== 'LIBERADO_PARA_SIMULACAO',
      reason: r.gate.reason ?? null,
      capital: r.capital,
      dailyLimit: r.limite_diario,
      dailyLoss: r.perda_acumulada,
      dailyPnl: r.pnl_realizado_diario ?? null,
      dailyUsedPct: Math.min(100, (r.perda_acumulada / r.limite_diario) * 100),
      exposureLimit: r.limite_exposicao,
      exposure: r.exposicao_atual,
      exposureUsedPct: Math.min(100, (r.exposicao_atual / r.limite_exposicao) * 100),
      tradeRisk: r.risco_por_operacao,
      cash: r.saldo_disponivel,
      at: toTime(r.evaluated_at, 'risk'),
    };
  },
  'risk.decisions': (r) =>
    list(r, 'risk.decisions', (d, w) => {
      need(d, { id: 'number', asset: 'string', side: 'string', created_at: 'string', risk_assessment: 'object' }, w);
      return {
        id: d.id,
        asset: d.asset,
        side: d.side,
        at: toTime(d.created_at, w),
        stop: d.stop ?? null,
        simulation: d.simulation_status ?? null,
        simulationError: d.simulation_error ?? null,
        risk: riskAssessment(d.risk_assessment),
      };
    }),
  'risk.evaluate': (r) => {
    need(r, { status: 'string' }, 'risk.evaluate');
    return riskAssessment(r);
  },

  'strategies.list': (r) =>
    list(r, 'strategies', (s, w) => {
      need(
        s,
        {
          id: 'string',
          name: 'string',
          stage: 'string',
          version: 'string',
          rules: 'array',
          indicators: 'array',
          params: 'array',
          versions: 'array',
        },
        w,
      );
      return {
        ...s,
        origin: s.origin ?? 'desconhecida',
        runnable: s.runnable === true,
        versions: s.versions.map((v) => ({ ...v, date: toTime(v.date, w) })),
      };
    }),
  'strategies.experiments': (r) =>
    list(r, 'experiments', (x, w) => {
      need(
        x,
        {
          id: 'string',
          strategy_id: 'string',
          strategy_name: 'string',
          asset: 'string',
          interval: 'string',
          metrics: 'object',
        },
        w,
      );
      return {
        id: x.id,
        strategyId: x.strategy_id,
        strategy: x.strategy_name,
        version: x.version,
        asset: x.asset,
        interval: x.interval,
        bars: x.bars,
        metrics: metrics(x.metrics),
        oosSharpe: x.oos_sharpe ?? null,
      };
    }),
  'backtests.run': (r) => {
    need(r, { id: 'string', request: 'object', metrics: 'object', equity: 'array', trades: 'array' }, 'backtest');
    const q = r.request;
    return {
      id: r.id,
      nature: r.nature ?? null,
      bars: r.bars ?? null,
      splitAt: toTime(r.split_at, 'backtest'),
      request: {
        strategyId: q.strategy_id,
        strategy: q.strategy_name,
        version: q.version,
        params: q.params ?? {},
        asset: q.asset,
        interval: q.interval,
        capital: q.initial_capital,
        feeRate: q.fee_rate,
        slippageRate: q.slippage_rate,
        oosPct: q.oos_pct ?? 0,
        from: toTime(q.from, 'backtest'),
        to: toTime(q.to, 'backtest'),
      },
      metrics: metrics(r.metrics),
      inSample: r.in_sample ? metrics(r.in_sample) : null,
      outSample: r.out_of_sample ? metrics(r.out_of_sample) : null,
      equity: r.equity.map(([t, v]) => ({ t: toTime(t), v })),
      benchmark: (r.benchmark ?? []).map(([t, v]) => ({ t: toTime(t), v })),
      trades: r.trades.map((x) => ({
        id: x.id,
        side: x.side,
        openedAt: toTime(x.opened_at),
        closedAt: toTime(x.closed_at),
        entry: x.entry_price,
        exit: x.exit_price,
        stop: x.stop_price ?? null,
        quantity: x.quantity,
        netPnl: x.net_pnl,
        bars: x.bars ?? null,
        reason: x.exit_reason ?? null,
      })),
    };
  },

  'ai.models': (r) => list(r, 'models', (m, w) => need(m, { id: 'string', name: 'string', state: 'string' }, w)),
  'ai.threads': (r) => r,
  'ai.reports': (r) =>
    list(r, 'reports', (x, w) => {
      need(x, { id: 'string', created_at: 'string', kind: 'string' }, w);
      return { id: x.id, at: toTime(x.created_at, w), kind: x.kind, ...answer(x, w) };
    }),
  'ai.hypotheses': (r) =>
    list(r, 'hypotheses', (h, w) => need(h, { id: 'string', text: 'string', status: 'string' }, w)),
  'ai.message': (r) => ({ model: r.model ?? null, ...answer(r, 'message') }),

  'knowledge.items': (r) =>
    list(r, 'items', (x, w) => need(x, { id: 'string', type: 'string', title: 'string', topics: 'array' }, w)),
  'knowledge.search': (r) =>
    list(r, 'search', (x, w) => {
      need(x, { id: 'string', score: 'number', excerpt: 'string?' }, w);
      return x;
    }),
  'knowledge.index': (r) => {
    need(r, { items: 'number', documents_indexed: 'number', chunks: 'number' }, 'index');
    return {
      items: r.items,
      indexed: r.documents_indexed,
      chunks: r.chunks,
      model: r.embedding_model ?? null,
      lastRun: toTime(r.last_run, 'index'),
    };
  },

  'learning.experiments': (r) =>
    list(r, 'experiments', (e, w) => {
      need(
        e,
        {
          id: 'string',
          date: 'string',
          title: 'string',
          hypothesis: 'string',
          verdict: 'string',
          effect_bps_per_bar: 'number',
          ci95_bps: 'array',
          t_stat: 'number',
          observations: 'number',
          results: 'array',
        },
        w,
      );
      return {
        id: e.id,
        at: toTime(e.date, w),
        strategyId: e.strategy_id,
        strategy: e.strategy_name,
        title: e.title,
        hypothesis: e.hypothesis,
        change: e.change,
        expected: e.expected,
        verdict: e.verdict,
        effect: e.effect_bps_per_bar,
        ci: e.ci95_bps,
        t: e.t_stat,
        n: e.observations,
        results: e.results.map((x) => ({
          asset: x.asset,
          base: { oos: x.baseline.oos_sharpe, ret: x.baseline.return_pct, trades: x.baseline.trades },
          cand: { oos: x.candidate.oos_sharpe, ret: x.candidate.return_pct, trades: x.candidate.trades },
        })),
      };
    }),
  'learning.versions': (r) =>
    list(r, 'versions', (s, w) => {
      need(s, { strategy_id: 'string', strategy_name: 'string', versions: 'array' }, w);
      return {
        id: s.strategy_id,
        name: s.strategy_name,
        versions: s.versions.map((v) => ({
          version: v.version,
          at: toTime(v.date, w),
          status: v.status,
          note: v.note,
          ret: v.metrics.return_pct,
          dd: v.metrics.max_drawdown_pct,
          sharpeIn: v.metrics.sharpe_in,
          sharpeOut: v.metrics.sharpe_out,
          trades: v.metrics.trades,
          pf: v.metrics.profit_factor,
          equity: v.equity.map(([t, x]) => ({ t: toTime(t), v: x })),
        })),
      };
    }),
  'learning.criteria': (r) =>
    list(r, 'criteria', (s, w) => {
      need(s, { strategy_id: 'string', strategy_name: 'string', stage: 'string', checks: 'array' }, w);
      return { id: s.strategy_id, name: s.strategy_name, stage: s.stage, checks: s.checks };
    }),
  'learning.changelog': (r) =>
    list(r, 'changelog', (c, w) => {
      need(c, { date: 'string', kind: 'string', title: 'string', text: 'string' }, w);
      return { ...c, at: toTime(c.date, w) };
    }),
  'learning.models': (r) => list(r, 'models', (m, w) => need(m, { id: 'string', name: 'string' }, w)),
};

export const hasAdapter = (id) => id in ADAPTERS;

export function adapt(id, raw, params) {
  const fn = ADAPTERS[id];
  if (!fn) throw new ContractError(`Sem adaptador para ${id}.`);
  return fn(raw, params);
}
