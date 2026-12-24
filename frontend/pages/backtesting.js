import { html, setHTML, icon, on, $, download, toCSV } from '../assets/js/lib/dom.js';
import {
  cell,
  deck,
  pageHead,
  tabs,
  facts,
  table,
  btn,
  mark,
  markText,
  field,
  numberInput,
  select,
  provTag,
} from '../components/ui.js';
import { skeleton, stateView } from '../components/states.js';
import { toast, confirmDialog } from '../components/overlay.js';
import { LineChart } from '../components/charts/line-chart.js';
import { histogramSVG } from '../components/charts/svg.js';
import { query, isDemo } from '../services/data-service.js';
import { STATUS } from '../services/resource.js';
import { runs, drafts } from '../state/local-records.js';
import { MARKET_CLASSES, INTERVALS } from '../config/markets.config.js';
import { label } from '../adapters/labels.js';
import { drawdownSeries } from '../assets/js/lib/stats.js';
import { paramFields, readParams } from './strategy-lab.js';
import * as F from '../assets/js/lib/format.js';

const TABS = [
  { id: '', label: 'Novo teste' },
  { id: 'historico', label: 'Execuções' },
];
const sg = (v, f = F.signed) => html`<span class="t-${F.tone(v) || 'mute'}">${f(v)}</span>`;

/** Natureza do dado em três níveis, sempre visível junto do resultado. */
const nature = () =>
  html`<ul class="nat">
    <li class="on">
      ${markText(isDemo() ? 'Histórico sintético' : 'Histórico', 'warn')}<small
        >${isDemo() ? 'Preços gerados por semente fixa. É o que esta tela usa agora.' : 'Preços passados fornecidos pelo backend.'}</small
      >
    </li>
    <li>${markText('Simulado', 'info')}<small>Conta virtual do núcleo, em Risk Management.</small></li>
    <li>${markText('Real', 'neg')}<small>Desativado. Nenhum resultado aqui veio de dinheiro real.</small></li>
  </ul>`;

function bins(v, n = 14) {
  if (!v.length) return [];
  const lo = Math.min(...v, 0);
  const hi = Math.max(...v, 0);
  const w = (hi - lo) / n || 1;
  const k0 = Math.floor(lo / w);
  const k1 = Math.max(k0 + 1, Math.ceil(hi / w));
  return Array.from({ length: k1 - k0 }, (_, i) => {
    const from = (k0 + i) * w;
    const to = from + w;
    return { from, to, count: v.filter((x) => x >= from && (x < to || (i === k1 - k0 - 1 && x <= to))).length };
  });
}

/** Observações derivadas dos números, não texto fixo. */
function remarks(r) {
  const m = r.metrics;
  const o = [];
  if (m.trades < 30) o.push(['warn', `Só ${m.trades} operações. Amostra pequena: as métricas têm incerteza alta.`]);
  if (r.inSample?.sharpe != null && r.outSample?.sharpe != null) {
    const a = r.inSample.sharpe;
    const b = r.outSample.sharpe;
    if (a > 0.3 && b < a * 0.5)
      o.push([
        'warn',
        `O Sharpe cai de ${F.num(a)} na amostra para ${F.num(b)} fora dela. Sinal de sobreajuste ou de mudança de regime.`,
      ]);
    else if (b > a)
      o.push([
        'info',
        `O Sharpe fora da amostra (${F.num(b)}) é maior que o da amostra (${F.num(a)}). Pode ser acaso do período; confirme em outros ativos.`,
      ]);
  }
  if (m.costs !== null && m.finalEquity !== null) {
    const net = m.finalEquity - r.request.capital;
    if (net < 0 && net + m.costs > 0)
      o.push(['neg', `As mesmas operações dariam resultado positivo sem os ${F.num(m.costs)} de custo.`]);
  }
  if (m.profitFactor !== null && m.profitFactor < 1)
    o.push(['neg', `Profit Factor de ${F.num(m.profitFactor)}: as perdas somam mais que os ganhos.`]);
  if (!o.length) o.push(['info', 'Nenhum sinal óbvio de problema. Isso não prova que a estratégia funciona.']);
  return o;
}

function resultView(r) {
  const m = r.metrics;
  const q = r.request;
  return html`<div class="stack-v">
    ${nature()}
    <div class="hero-v">
      <b>${F.signedPct(m.returnPct)}</b
      ><span class="mute">${F.num(q.capital)} para ${F.num(m.finalEquity)}, custos já descontados</span>
    </div>
    ${facts([
      ['Drawdown máximo', F.pct(m.maxDrawdownPct)],
      ['Profit Factor', F.num(m.profitFactor), '', 'Soma dos ganhos dividida pela soma das perdas'],
      ['Sharpe', F.num(m.sharpe), '', 'Anualizado, taxa livre de risco zero'],
      ['Sortino', F.num(m.sortino), '', 'Como o Sharpe, contando só a variação negativa'],
      ['Taxa de acerto', F.pct(m.winRate, 1)],
      ['Expectativa', F.signed(m.expectancy), '', 'Resultado médio por operação, já com custos'],
      ['Operações', F.int(m.trades)],
      ['Custos', F.num(m.costs)],
      ['Tempo em posição', F.pct(m.exposureTime, 0)],
    ])}
    <div data-eq></div>
    <div data-dd></div>
    <ul class="alerts">
      ${remarks(r).map(
        ([t, x]) =>
          html`<li>
            <span class="mk t-${t} mk-w"><span>${x}</span></span>
          </li>`,
      )}
    </ul>
  </div>`;
}

const reportMD = (r) => {
  const m = r.metrics;
  const q = r.request;
  const L = (k, v) => `| ${k} | ${v} |`;
  return `# Relatório de backtest ${r.id}\n\n> ${isDemo() ? 'DEMO: histórico sintético. Não representa mercado real.' : 'Histórico fornecido pelo backend local.'}\n\n## Configuração\n\n| Campo | Valor |\n|---|---|\n${[
    L('Estratégia', `${q.strategy} ${q.version ?? ''}`),
    L(
      'Parâmetros',
      Object.entries(q.params)
        .map(([k, v]) => `${k}=${v}`)
        .join(', '),
    ),
    L('Ativo e intervalo', `${q.asset}, ${q.interval}`),
    L('Período', `${new Date(q.from).toISOString()} a ${new Date(q.to).toISOString()}`),
    L('Capital', F.num(q.capital)),
    L('Taxa', F.pct(q.feeRate * 100, 3)),
    L('Slippage', F.pct(q.slippageRate * 100, 3)),
    L('Reserva fora da amostra', F.pct(q.oosPct, 0)),
  ].join('\n')}\n\n## Resultado\n\n| Métrica | Total | Na amostra | Fora da amostra |\n|---|---|---|---|\n${metricRows(
    r,
  )
    .map((x) => `| ${x[0]} | ${x[1]} | ${x[2]} | ${x[3]} |`)
    .join('\n')}\n\nCustos: ${F.num(m.costs)}\n\n## Observações\n\n${remarks(r)
    .map((x) => `- ${x[1]}`)
    .join('\n')}\n`;
};
const metricRows = (r) => {
  const c = [r.metrics, r.inSample, r.outSample];
  const f = (name, g, fmt) => [name, ...c.map((x) => (x ? fmt(g(x)) : '–'))];
  return [
    f('Retorno', (x) => x.returnPct, F.signedPct),
    f('Drawdown máximo', (x) => x.maxDrawdownPct, F.pct),
    f('Sharpe', (x) => x.sharpe, F.num),
    f('Sortino', (x) => x.sortino, F.num),
    f('Profit Factor', (x) => x.profitFactor, F.num),
    f(
      'Taxa de acerto',
      (x) => x.winRate,
      (v) => F.pct(v, 1),
    ),
    f('Expectativa', (x) => x.expectancy, F.signed),
    f('Ganho médio', (x) => x.avgWin, F.signed),
    f('Perda média', (x) => x.avgLoss, F.signed),
    f('Melhor operação', (x) => x.best, F.signed),
    f('Pior operação', (x) => x.worst, F.signed),
    f('Operações', (x) => x.trades, F.int),
  ];
};

async function mountRun(body, { q, signal, qs }) {
  setHTML(body, skeleton(8));
  const [ls, la] = await Promise.all([q('strategies.list'), q('markets.assets')]);
  if (!ls || !la) return;
  const bad = [ls, la].find((r) => r.status !== STATUS.READY);
  if (bad) {
    setHTML(body, html`<div class="pad-x">${stateView(bad)}</div>`);
    on(body, 'click', '[data-act="retry"]', () => mountRun(body, { q, signal, qs }), signal);
    return;
  }
  const lib = ls.data;
  const draft = drafts.get(qs.rascunho);
  const saved = runs.get(qs.execucao);
  const first = saved?.req.strategy_id ?? draft?.base ?? qs.estrategia;
  const start = lib.find((x) => x.id === first && x.runnable) ?? lib.find((x) => x.runnable);
  const initial = saved?.req ?? {};
  const assetOptions = MARKET_CLASSES.map((c) => ({
    group: c.label,
    options: la.data.filter((a) => a.cls === c.id).map((a) => ({ id: a.symbol, label: `${a.symbol}, ${a.name}` })),
  })).filter((g) => g.options.length);
  const day = (t) => (t ? new Date(t).toISOString().slice(0, 10) : '');
  setHTML(
    body,
    html`${deck(
        cell({
          title: 'Configuração',
          span: 4,
          prov: false,
          body: html`<form class="form" novalidate>
            ${draft ? html`<p class="decl"><b>Rascunho:</b> ${draft.name}. Usa a regra base com os parâmetros do rascunho.</p>` : ''}
            ${field({ label: 'Estratégia', name: 'strategy', input: select({ name: 'strategy', value: start.id, options: lib.map((x) => ({ id: x.id, label: x.runnable ? x.name : `${x.name} (sem código)`, disabled: !x.runnable })) }) })}
            <div class="grid2">
              ${field({ label: 'Ativo', name: 'asset', input: select({ name: 'asset', options: assetOptions, value: initial.asset ?? 'BTCUSDT' }) })}${field({ label: 'Intervalo', name: 'interval', input: select({ name: 'interval', options: INTERVALS.map((i) => ({ id: i.id, label: i.id })), value: initial.interval ?? '4h' }) })}
            </div>
            <div class="grid2">
              ${field({ label: 'De', name: 'from', input: html`<div class="inp"><input id="f-from" name="from" type="date" value="${day(initial.from)}" /></div>` })}${field({ label: 'Até', name: 'to', input: html`<div class="inp"><input id="f-to" name="to" type="date" value="${day(initial.to)}" /></div>` })}
            </div>
            <small class="mute" data-span></small>
            <div class="grid2">
              ${field({ label: 'Capital inicial', name: 'capital', input: numberInput({ name: 'capital', value: initial.initial_capital ?? 1000, min: 10, max: 1e9 }) })}${field({ label: 'Taxa por ordem', name: 'fee', input: numberInput({ name: 'fee', value: initial.fee_rate !== undefined ? +(initial.fee_rate * 100).toFixed(4) : 0.1, min: 0, max: 5, unit: '%' }) })}
            </div>
            <div class="grid2">
              ${field({ label: 'Slippage', name: 'slip', input: numberInput({ name: 'slip', value: initial.slippage_rate !== undefined ? +(initial.slippage_rate * 100).toFixed(4) : 0.05, min: 0, max: 5, unit: '%' }) })}${field({ label: 'Reserva fora da amostra', name: 'oos', input: numberInput({ name: 'oos', value: initial.oos_pct ?? 30, min: 0, max: 60, unit: '%' }) })}
            </div>
            <details ${draft || saved ? html`open` : ''}>
              <summary>${icon('chev-right')}Parâmetros da estratégia</summary>
              <div class="grid2 gap-s" data-params></div>
            </details>
            <p class="form-e" role="alert" data-err></p>
            <div class="form-f">${btn('Executar backtest', { kind: 'primary', ic: 'play', type: 'submit' })}</div>
            <p class="cap">
              Posição limitada como no Risk Manager: 0,5% de risco e 20% de exposição. O sinal usa o fechamento e a
              execução ocorre na abertura seguinte.
            </p>
          </form>`,
        }),
        cell({
          title: 'Resultado',
          span: 8,
          slot: 'res',
          actions: html`<span data-tools hidden class="row"
            >${btn('Relatório', { kind: 'small', ic: 'download', act: 'md' })}${btn('Operações', { kind: 'small', ic: 'download', act: 'csv' })}</span
          >`,
        }),
      )}
      <div data-more></div>`,
  );
  const form = $('form', body);
  const res = $('[data-slot="res"]', body);
  const more = $('[data-more]', body);
  let result = null;
  let provenance = null;
  let charts = [];
  const params = (v) =>
    setHTML($('[data-params]', body), paramFields(lib.find((x) => x.id === form.strategy.value)?.params ?? [], v));
  params(saved?.req.params ?? draft?.values);
  form.strategy.addEventListener('change', () => params(), { signal });
  const span = async () => {
    const r = await q('markets.candles', { asset: form.asset.value, interval: form.interval.value });
    const el = $('[data-span]', body);
    if (!r || !el) return;
    if (r.status !== STATUS.READY) {
      el.textContent = 'Período disponível não informado.';
      return;
    }
    const b = r.data.bars;
    const a = day(b[0].t);
    const z = day(b.at(-1).t);
    for (const f of [form.from, form.to]) {
      f.min = a;
      f.max = z;
      if (f.value && (f.value < a || f.value > z)) f.value = '';
    }
    el.textContent = `Disponível: ${F.date(b[0].t)} a ${F.date(b.at(-1).t)}, ${F.int(b.length)} barras. Vazio usa tudo.`;
  };
  span();
  form.asset.addEventListener('change', span, { signal });
  form.interval.addEventListener('change', span, { signal });

  const run = async () => {
    const err = $('[data-err]', body);
    const st = lib.find((x) => x.id === form.strategy.value);
    const p = readParams(form, st.params);
    const v = (n) => Number(form[n].value);
    const blank = (n) => form[n].value.trim() === '';
    const from = form.from.value ? Date.parse(`${form.from.value}T00:00:00Z`) : null;
    const to = form.to.value ? Date.parse(`${form.to.value}T23:59:59Z`) : null;
    const m =
      blank('capital') || !(v('capital') >= 10)
        ? 'O capital inicial precisa ser de pelo menos 10.'
        : blank('fee') || !(v('fee') >= 0 && v('fee') <= 5)
          ? 'A taxa precisa ficar entre 0% e 5%.'
          : blank('slip') || !(v('slip') >= 0 && v('slip') <= 5)
            ? 'O slippage precisa ficar entre 0% e 5%.'
            : blank('oos') || !(v('oos') >= 0 && v('oos') <= 60)
              ? 'A reserva fora da amostra precisa ficar entre 0% e 60%.'
              : from && to && from >= to
                ? 'A data inicial precisa ser anterior à final.'
                : p.error;
    err.textContent = m ?? '';
    if (m) {
      if (p.error === m) $('details', body).open = true;
      return;
    }
    const req = {
      strategy_id: st.id,
      params: p.values,
      asset: form.asset.value,
      interval: form.interval.value,
      from,
      to,
      initial_capital: v('capital'),
      fee_rate: v('fee') / 100,
      slippage_rate: v('slip') / 100,
      oos_pct: v('oos'),
    };
    const go = $('button[type="submit"]', form);
    go.disabled = true;
    go.setAttribute('aria-busy', 'true');
    setHTML(res, skeleton(8));
    setHTML(more, '');
    $('[data-tools]', body).hidden = true;
    await new Promise((r) => {
      setTimeout(r, 30);
    });
    const r = await q('backtests.run', req);
    if (!r) return;
    go.disabled = false;
    go.removeAttribute('aria-busy');
    for (const c of charts) c.destroy();
    charts = [];
    const tag = res.closest('.cell').querySelector('[data-prov]');
    if (r.status !== STATUS.READY) {
      setHTML(tag, '');
      setHTML(res, stateView(r));
      result = null;
      return;
    }
    result = r.data;
    provenance = r.provenance;
    setHTML(tag, provTag(provenance));
    setHTML(res, resultView(result));
    $('[data-tools]', body).hidden = false;
    const wm = isDemo() ? 'HISTÓRICO SINTÉTICO, DEMO' : provenance.label;
    const split = result.splitAt ? { t: result.splitAt, label: 'Fora da amostra' } : null;
    let a;
    let b;
    a = new LineChart($('[data-eq]', res), {
      signal,
      height: (w) => (w < 560 ? 230 : 290),
      minAxis: 50,
      label: 'Curva de patrimônio do backtest',
      watermark: wm,
      split,
      baseline: { v: result.request.capital },
      series: [
        { name: 'Estratégia', color: 's1', area: true, points: result.equity },
        ...(result.benchmark.length
          ? [{ name: 'Comprar e manter 20%', color: 'tx3', dash: true, width: 1.3, points: result.benchmark }]
          : []),
      ],
      onHover: (t) => b.setHover(t),
    });
    const dd = drawdownSeries(result.equity.map((x) => x.v));
    b = new LineChart($('[data-dd]', res), {
      signal,
      height: 104,
      max: 0,
      minAxis: 50,
      label: 'Drawdown do backtest',
      fmt: (x) => F.pct(x),
      axisFmt: (x) => F.pct(x, 1),
      split: split && { t: split.t },
      series: [
        {
          name: 'Drawdown',
          color: 'neg',
          area: true,
          width: 1.4,
          points: result.equity.map((x, i) => ({ t: x.t, v: dd[i] })),
        },
      ],
      onHover: (t) => a.setHover(t),
    });
    charts = [a, b];
    renderMore();
    runs.put({
      id: result.id,
      at: Date.now(),
      req,
      name: `${result.request.strategy}${draft ? `, rascunho ${draft.name}` : ''}`,
      provenance: r.provenance.id,
      summary: {
        ret: result.metrics.returnPct,
        dd: result.metrics.maxDrawdownPct,
        sharpe: result.metrics.sharpe,
        oos: result.outSample?.sharpe ?? null,
        pf: result.metrics.profitFactor,
        trades: result.metrics.trades,
      },
    });
  };
  let n = 20;
  const renderMore = () => {
    n = 20;
    const r = result;
    setHTML(
      more,
      html`${deck(
        cell({
          title: 'Relatório detalhado',
          span: 7,
          flush: true,
          body: table({
            stack: false,
            rows: metricRows(r),
            cols: [
              { label: 'Métrica', lead: true, get: (x) => x[0] },
              { label: 'Total', num: true, get: (x) => x[1] },
              { label: 'Na amostra', num: true, get: (x) => x[2] },
              { label: 'Fora da amostra', num: true, get: (x) => x[3] },
            ],
          }),
        }),
        cell({
          title: 'Resultado por operação',
          span: 5,
          body: html`${histogramSVG(bins(r.trades.map((t) => t.netPnl)), { label: 'Distribuição do resultado por operação', fmt: (v) => F.num(v, 1) })}
            <p class="cap">Quantidade de operações por faixa de resultado líquido.</p>
            ${facts(
              [
                ['Período', `${F.date(r.request.from)} a ${F.date(r.request.to)}`],
                ['Barras', F.int(r.bars)],
                ['Taxa e slippage', `${F.pct(r.request.feeRate * 100, 2)} e ${F.pct(r.request.slippageRate * 100, 2)}`],
                ['Identificador', r.id],
              ],
              'rows',
            )}`,
        }),
        cell({ title: 'Operações', flush: true, slot: 'tr' }),
      )}`,
    );
    for (const t of more.querySelectorAll('[data-prov]')) setHTML(t, provTag(provenance));
    trades();
  };
  const trades = () =>
    setHTML(
      $('[data-slot="tr"]', body),
      html`${table({
        rows: [...result.trades].reverse().slice(0, n),
        empty: 'A estratégia não abriu operações neste período.',
        cols: [
          {
            label: 'Operação',
            lead: true,
            get: (t) => html`<span class="sub">${t.id}</span>&ensp;${mark('lado', t.side)}`,
          },
          { label: 'Abertura', get: (t) => F.dateTime(t.openedAt) },
          { label: 'Encerramento', get: (t) => F.dateTime(t.closedAt) },
          { label: 'Entrada', num: true, get: (t) => F.price(t.entry) },
          { label: 'Saída', num: true, get: (t) => F.price(t.exit) },
          { label: 'Barras', num: true, get: (t) => F.int(t.bars) },
          { label: 'Motivo da saída', get: (t) => label('saida', t.reason).label },
          { label: 'Resultado', num: true, get: (t) => sg(t.netPnl) },
        ],
      })}${n < result.trades.length ? html`<p class="none">Mostrando ${n} de ${result.trades.length}. ${btn('Mostrar mais', { kind: 'small', act: 'more' })}</p>` : ''}`,
    );
  on(
    body,
    'submit',
    'form',
    (e) => {
      e.preventDefault();
      run();
    },
    signal,
  );
  on(body, 'click', '[data-act="retry"]', run, signal);
  on(
    body,
    'click',
    '[data-act="more"]',
    () => {
      n += 40;
      trades();
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-act="md"]',
    () => {
      download(`backtest_${result.id}.md`, reportMD(result), 'text/markdown');
      toast('Relatório exportado.');
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-act="csv"]',
    () => {
      if (!result.trades.length) return toast('Não há operações para exportar.', 'warn');
      download(
        `backtest_${result.id}_operacoes.csv`,
        toCSV(
          result.trades.map((t) => ({
            procedencia: isDemo() ? 'DEMO_HISTORICO_SINTETICO' : 'HISTORICO',
            id: t.id,
            lado: t.side,
            abertura_utc: new Date(t.openedAt).toISOString(),
            encerramento_utc: new Date(t.closedAt).toISOString(),
            entrada: t.entry,
            saida: t.exit,
            quantidade: t.quantity,
            resultado_liquido: t.netPnl,
            motivo: t.reason,
          })),
        ),
        'text/csv',
      );
      toast('Operações exportadas.');
    },
    signal,
  );
  run();
}

function mountHistory(body, { signal }) {
  setHTML(
    body,
    deck(
      cell({
        title: 'Execuções neste navegador',
        slot: 'h',
        flush: true,
        actions: btn('Limpar', { kind: 'small', act: 'clear', ic: 'trash' }),
      }),
    ),
  );
  const paint = () => {
    setHTML(body.querySelector('[data-prov]'), provTag('LOCAL'));
    setHTML(
      $('[data-slot="h"]', body),
      table({
        rows: runs.list(),
        empty: 'Nenhum backtest executado ainda.',
        cols: [
          {
            label: 'Estratégia',
            lead: true,
            get: (r) =>
              html`<a class="link" href="#/backtesting?execucao=${r.id}">${r.name}</a
                ><small>${r.req.asset}, ${r.req.interval}</small>`,
          },
          { label: 'Executado em', get: (r) => F.dateTime(r.at) },
          { label: 'Dados', get: (r) => provTag(r.provenance) },
          { label: 'Retorno', num: true, get: (r) => sg(r.summary.ret, F.signedPct) },
          { label: 'Drawdown', num: true, get: (r) => F.pct(r.summary.dd) },
          { label: 'Sharpe', num: true, get: (r) => F.num(r.summary.sharpe) },
          { label: 'Fora da amostra', num: true, get: (r) => F.num(r.summary.oos) },
          { label: 'Profit Factor', num: true, get: (r) => F.num(r.summary.pf) },
          { label: 'Operações', num: true, get: (r) => F.int(r.summary.trades) },
        ],
      }),
    );
  };
  paint();
  on(
    body,
    'click',
    '[data-act="clear"]',
    async () => {
      if (!runs.list().length) return toast('A lista já está vazia.', 'warn');
      if (
        await confirmDialog({
          title: 'Limpar execuções',
          text: 'O resumo das execuções será apagado deste navegador. As estratégias não mudam.',
          confirm: 'Limpar',
          danger: true,
        })
      ) {
        runs.clear();
        paint();
      }
    },
    signal,
  );
}

export default {
  async mount(root, { params, query: qs, signal }) {
    const tab = TABS.some((t) => t.id === params[0]) ? params[0] : '';
    root.innerHTML = String(
      html`${pageHead({ title: 'Backtesting', lead: 'Teste uma regra em preços passados, com taxa, slippage e período reservado para conferência.' })}${tabs('backtesting', TABS, tab)}
        <div data-body></div>`,
    );
    await (tab === 'historico' ? mountHistory : mountRun)($('[data-body]', root), {
      q: (id, p) => query(id, p, { signal }),
      signal,
      qs,
    });
  },
};
