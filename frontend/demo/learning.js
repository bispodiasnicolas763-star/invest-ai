/**
 * DEMO: experimentos calculados pelo motor demonstrativo. O veredito vem de uma regra
 * fixa aplicada aos números, não de texto escrito à mão.
 */
import { quick } from './backtest-engine.js';
import { STRATEGIES, strategyById, defaultParams } from './strategies.js';
import { returnsOf, mean, std } from '../assets/js/lib/stats.js';

const ASSETS = ['BTCUSDT', 'ETHUSDT', 'XRPUSDT'];
const DEFS = [
  {
    id: 'EXP-014',
    date: '2026-06-22',
    strategy: 'mm-rsi-nucleo',
    title: 'Custo dobrado reduz o retorno da regra do núcleo?',
    hypothesis: 'Com taxa e slippage dobrados, o retorno por barra da regra atual cai de forma mensurável.',
    expect: -1,
    base: {},
    cand: {},
    extra: { fee_rate: 0.002, slippage_rate: 0.001 },
    change: 'Taxa 0,20% e slippage 0,10%',
  },
  {
    id: 'EXP-013',
    date: '2026-06-09',
    strategy: 'mm-rsi-nucleo',
    title: 'Distância mínima de 1% melhora a regra do núcleo?',
    hypothesis: 'Exigir maior separação entre médias reduz trocas em mercado lateral e melhora o retorno.',
    expect: 1,
    base: {},
    cand: { spread: 1 },
    change: 'Distância mínima de 0,5% para 1%',
  },
  {
    id: 'EXP-012',
    date: '2026-05-26',
    strategy: 'mm-rsi-nucleo',
    title: 'Médias 10×40 superam 5×20?',
    hypothesis: 'Médias mais lentas pagam menos custo e capturam tendências mais longas.',
    expect: 1,
    base: {},
    cand: { fast: 10, slow: 40, spread: 0.8, upper: 75, lower: 25 },
    change: 'Médias 10 e 40, RSI 25 a 75',
  },
  {
    id: 'EXP-011',
    date: '2026-05-04',
    strategy: 'donchian',
    title: 'Canal de 40 períodos supera o clássico de 20?',
    hypothesis: 'Canal mais longo filtra rompimentos falsos e compensa entradas tardias.',
    expect: 1,
    base: { entry: 20, exit: 10 },
    cand: { entry: 40, exit: 15 },
    change: 'Canal 20/10 para 40/15',
  },
  {
    id: 'EXP-010',
    label: 'Médias 2×5, sem distância mínima',
    date: '2026-04-27',
    strategy: 'mm-rsi-nucleo',
    title: 'O resultado das médias 2×5 sem custo se mantém com custo cheio?',
    hypothesis: 'O ganho visto em um backtest sem custos sobrevive à taxa de 0,10% e ao slippage de 0,05%.',
    expect: 1,
    expected: 'Sem piora',
    base: { fast: 2, slow: 5, spread: 0 },
    cand: { fast: 2, slow: 5, spread: 0 },
    baseExtra: { fee_rate: 0, slippage_rate: 0 },
    change: 'Custo zero para custo cheio',
  },
  {
    id: 'EXP-009',
    date: '2026-04-13',
    strategy: 'reversao-rsi',
    title: 'Limiares extremos salvam a reversão por RSI?',
    hypothesis: 'Entrar só com RSI abaixo de 25 ou acima de 75 melhora a expectativa por operação.',
    expect: 1,
    base: { low: 30, high: 70 },
    cand: { low: 25, high: 75 },
    change: 'Limiares 30/70 para 25/75',
  },
  {
    id: 'EXP-007',
    date: '2026-03-30',
    strategy: 'momentum-ts',
    title: 'Zona neutra por volatilidade melhora o momentum?',
    hypothesis: 'Ignorar sinais fracos evita operar ruído.',
    expect: 1,
    base: { look: 60, k: 0 },
    cand: { look: 60, k: 0.8 },
    change: 'Zona neutra de 0 para 0,8σ',
  },
];

const LABEL = { 1: 'Melhora', '-1': 'Piora' };

function runOne(d) {
  const diffs = [];
  const table = [];
  for (const asset of ASSETS) {
    const a = quick(d.strategy, asset, '4h', d.base, d.baseExtra);
    const b = quick(d.strategy, asset, '4h', d.cand, d.extra);
    const ra = returnsOf(a.equity.map((x) => x[1]));
    const rb = returnsOf(b.equity.map((x) => x[1]));
    ra.forEach((x, i) => diffs.push(rb[i] - x));
    table.push({
      asset,
      baseline: {
        oos_sharpe: a.out_of_sample.sharpe,
        return_pct: a.metrics.total_return_pct,
        trades: a.metrics.trades,
      },
      candidate: {
        oos_sharpe: b.out_of_sample.sharpe,
        return_pct: b.metrics.total_return_pct,
        trades: b.metrics.trades,
      },
    });
  }
  const m = mean(diffs);
  const se = std(diffs) / Math.sqrt(diffs.length);
  const t = se > 0 ? m / se : 0;
  const verdict = Math.abs(t) < 1.96 ? 'INCONCLUSIVA' : Math.sign(t) === d.expect ? 'SUPORTADA' : 'REFUTADA';
  return {
    id: d.id,
    date: d.date,
    strategy_id: d.strategy,
    strategy_name: d.label ?? strategyById(d.strategy).name,
    title: d.title,
    hypothesis: d.hypothesis,
    change: d.change,
    expected: d.expected ?? LABEL[d.expect],
    verdict,
    effect_bps_per_bar: m * 1e4,
    ci95_bps: [(m - 1.96 * se) * 1e4, (m + 1.96 * se) * 1e4],
    t_stat: t,
    observations: diffs.length,
    results: table,
  };
}

let memo = null;
export const experiments = () => (memo ??= DEFS.map(runOne));

export function versions() {
  return STRATEGIES.filter((s) => s.signals).map((s) => ({
    strategy_id: s.id,
    strategy_name: s.name,
    versions: s.versions.map((v) => {
      const rs = ASSETS.map((a) => quick(s.id, a, '4h', v.params));
      const avg = (f) => mean(rs.map(f).filter((x) => x !== null));
      return {
        version: v.version,
        date: v.date,
        status: v.status,
        note: v.note,
        params: v.params,
        metrics: {
          return_pct: avg((r) => r.metrics.total_return_pct),
          max_drawdown_pct: Math.min(...rs.map((r) => r.metrics.max_drawdown_pct)),
          sharpe_in: avg((r) => r.in_sample.sharpe),
          sharpe_out: avg((r) => r.out_of_sample?.sharpe ?? null),
          trades: rs.reduce((n, r) => n + r.metrics.trades, 0),
          profit_factor: avg((r) => r.metrics.profit_factor),
        },
        equity: rs[0].equity.map((x, i) => [x[0], mean(rs.map((r) => r.equity[i][1]))]),
      };
    }),
  }));
}

/** Critérios propostos. Nenhuma promoção acontece pela interface. */
export const CRITERIA = [
  {
    id: 'amostra',
    label: 'Amostra mínima',
    rule: 'Pelo menos 100 operações somando os ativos',
    test: (m) => m.trades >= 100,
    show: (m) => `${m.trades} operações`,
  },
  {
    id: 'oos',
    label: 'Fora da amostra',
    rule: 'Sharpe médio acima de 0,5 no período reservado',
    test: (m) => m.oos > 0.5,
    show: (m) => m.oos.toFixed(2).replace('.', ',').replace('-', '−'),
  },
  {
    id: 'amplitude',
    label: 'Amplitude',
    rule: 'Retorno positivo em pelo menos 2 de 3 ativos',
    test: (m) => m.positive >= 2,
    show: (m) => `${m.positive} de 3 ativos`,
  },
  {
    id: 'drawdown',
    label: 'Drawdown',
    rule: 'Pior drawdown menor que 6%',
    test: (m) => m.dd > -6,
    show: (m) => `${m.dd.toFixed(2).replace('.', ',').replace('-', '−')}%`,
  },
  {
    id: 'custo',
    label: 'Estresse de custo',
    rule: 'Retorno médio positivo com custos dobrados',
    test: (m) => m.stress > 0,
    show: (m) => `${m.stress.toFixed(2).replace('.', ',').replace('-', '−')}%`,
  },
  {
    id: 'revisao',
    label: 'Revisão humana',
    rule: 'Aprovação registrada no backend por pessoa autorizada',
    test: () => null,
    show: () => 'Requer backend',
  },
];

export function criteria() {
  return STRATEGIES.filter((s) => s.signals).map((s) => {
    const p = defaultParams(s);
    const rs = ASSETS.map((a) => quick(s.id, a, '4h', p));
    const st = ASSETS.map((a) => quick(s.id, a, '4h', p, { fee_rate: 0.002, slippage_rate: 0.001 }));
    const m = {
      trades: rs.reduce((n, r) => n + r.metrics.trades, 0),
      oos: mean(rs.map((r) => r.out_of_sample.sharpe ?? 0)),
      positive: rs.filter((r) => r.metrics.total_return_pct > 0).length,
      dd: Math.min(...rs.map((r) => r.metrics.max_drawdown_pct)),
      stress: mean(st.map((r) => r.metrics.total_return_pct)),
    };
    return {
      strategy_id: s.id,
      strategy_name: s.name,
      stage: s.stage,
      checks: CRITERIA.map((c) => ({ id: c.id, label: c.label, rule: c.rule, observed: c.show(m), passed: c.test(m) })),
    };
  });
}

export const CHANGELOG = [
  {
    date: '2026-06-22',
    kind: 'evidencia',
    title: 'EXP-014 concluído',
    text: 'Teste de custo dobrado registrado para a regra do núcleo.',
  },
  {
    date: '2026-06-15',
    kind: 'estrategia',
    title: 'Pares cointegrados cadastrada como ideia',
    text: 'Sem código. Depende de motor com dois ativos.',
  },
  {
    date: '2026-05-18',
    kind: 'versao',
    title: 'mm-rsi-nucleo 0.2.0-rc2',
    text: 'Candidata com médias 10×40. Não substitui a versão vigente.',
  },
  {
    date: '2026-04-28',
    kind: 'versao',
    title: 'donchian 0.3.0',
    text: 'Canal 40/15 entra em validação por operar menos. O ganho de retorno segue sem comprovação (EXP-011).',
  },
  {
    date: '2026-04-27',
    kind: 'rejeicao',
    title: 'Médias 2×5 descartadas',
    text: 'EXP-010 mostrou que o ganho sem custo desaparece com taxa e slippage.',
  },
  {
    date: '2026-04-13',
    kind: 'rejeicao',
    title: 'reversao-rsi arquivada',
    text: 'Expectativa negativa depois de custos nos três ativos.',
  },
  {
    date: '2026-01-12',
    kind: 'versao',
    title: 'mm-rsi-nucleo 0.1.0',
    text: 'Regra inicial, igual ao código do núcleo.',
  },
];
