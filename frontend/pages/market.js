import { html, setHTML, icon, on, $, $$, download, toCSV } from '../assets/js/lib/dom.js';
import {
  cell,
  deck,
  pageHead,
  tabs,
  seg,
  pressSeg,
  facts,
  table,
  select,
  btn,
  mark,
  markText,
} from '../components/ui.js';
import { fill, all, stateView, skeleton } from '../components/states.js';
import { openDialog, toast } from '../components/overlay.js';
import { CandleChart } from '../components/charts/candle-chart.js';
import { LineChart } from '../components/charts/line-chart.js';
import { spark } from '../components/charts/svg.js';
import { query, isDemo } from '../services/data-service.js';
import { STATUS } from '../services/resource.js';
import { MARKET_CLASSES, INTERVALS, classById } from '../config/markets.config.js';
import { replaceURL } from '../assets/js/lib/router.js';
import { sma, ema, bollinger, rsi, atr, macd, rollingVol } from '../assets/js/lib/indicators.js';
import { mean, std } from '../assets/js/lib/stats.js';
import * as F from '../assets/js/lib/format.js';

const TABS = [
  { id: '', label: 'Gráfico' },
  { id: 'comparar', label: 'Comparar ativos' },
  { id: 'historico', label: 'Histórico' },
  { id: 'cobertura', label: 'Classes e fontes' },
];
const OVER = [
  { id: 'sma5', label: 'Média 5', color: 's2' },
  { id: 'sma20', label: 'Média 20', color: 's3' },
  { id: 'ema50', label: 'MME 50', color: 's4' },
  { id: 'bb', label: 'Bollinger', color: 'info' },
];
const LOWER = [
  { id: 'rsi', label: 'RSI 14' },
  { id: 'macd', label: 'MACD' },
  { id: 'atr', label: 'ATR 14' },
  { id: 'vol', label: 'Volatilidade' },
  { id: 'none', label: 'Nenhum' },
];
const view = {
  type: 'velas',
  over: new Set(['sma5', 'sma20']),
  lower: 'rsi',
  compare: ['BTCUSDT', 'ETHUSDT', 'XRPUSDT'],
  days: 30,
};
const DAY = 86_400_000;

/** Mesma leitura do núcleo (MarketIntelligence + StrategyLab) sobre as últimas 100 barras. */
function reading(bars) {
  const c = bars.slice(-100).map((b) => b.c);
  const p = c.at(-1);
  const f = mean(c.slice(-5));
  const s = mean(c.slice(-20));
  const r = rsi(c, 14).at(-1);
  const gap = (Math.abs(f - s) / p) * 100;
  const regime = gap <= 0.5 ? 'LATERAL' : f > s ? 'ALTA' : 'BAIXA';
  const rets = c.slice(1).map((x, i) => (x / c[i] - 1) * 100);
  return {
    fast: f,
    slow: s,
    rsi: r,
    gap,
    regime,
    signal: regime === 'ALTA' && r < 70 ? 'POSSIVEL_ALTA' : regime === 'BAIXA' && r > 30 ? 'POSSIVEL_BAIXA' : 'NEUTRO',
    vol: std(rets),
    atr: atr(bars.slice(-100), 14).at(-1),
    price: p,
  };
}

function lowerPanel(id, bars, dp) {
  const c = bars.map((b) => b.c);
  if (id === 'rsi')
    return {
      label: 'RSI 14',
      series: [{ values: rsi(c, 14), color: 's1' }],
      min: 0,
      max: 100,
      guides: [30, 70],
      fmt: (v) => F.num(v, 0),
    };
  if (id === 'atr')
    return { label: 'ATR 14', series: [{ values: atr(bars, 14), color: 's2' }], fmt: (v) => F.num(v, dp) };
  if (id === 'vol')
    return {
      label: 'Volatilidade 20 (%)',
      series: [{ values: rollingVol(c, 20), color: 's4' }],
      fmt: (v) => F.num(v, 2),
    };
  if (id === 'macd') {
    const m = macd(c);
    return {
      label: 'MACD 12, 26, 9',
      hist: m.hist,
      series: [
        { values: m.line, color: 's1' },
        { values: m.signal, color: 's2' },
      ],
      fmt: (v) => F.num(v, dp),
    };
  }
  return null;
}

function options(assets) {
  return MARKET_CLASSES.map((c) => ({
    group: c.label,
    options: assets.filter((a) => a.cls === c.id).map((a) => ({ id: a.symbol, label: `${a.symbol}, ${a.name}` })),
  })).filter((g) => g.options.length);
}

function mountChart(root, body, ctx) {
  const { signal, q, state } = ctx;
  let chart = null;
  let bars = [];
  let assets = [];
  let seq = 0;
  setHTML(
    body,
    deck(
      cell({
        title: 'Ativo',
        span: 9,
        slot: 'main',
        actions: html`${btn('Avisos de leitura', { kind: 'ghost small', act: 'help', ic: 'info' })}`,
      }),
      cell({ title: 'Lista de ativos', span: 3, slot: 'watch', flush: true, cls: 'watch' }),
      cell({
        title: 'Leitura técnica',
        span: 6,
        slot: 'read',
        note: 'Mesmas fórmulas do núcleo: regime por médias 5 e 20, RSI 14 e ATR 14.',
      }),
      cell({ title: 'Variação por período', span: 6, slot: 'chg' }),
    ),
  );
  const slot = (n) => $(`[data-slot="${n}"]`, body);

  const legend = (i) => {
    const el = $('[data-ohlc]', body);
    if (!el || !bars.length) return;
    const b = bars[i ?? bars.length - 1];
    const p = bars[(i ?? bars.length - 1) - 1]?.c ?? b.o;
    const ch = (b.c / p - 1) * 100;
    setHTML(
      el,
      html`<span>${F.dateTimeFull(b.t)}</span><span>A <b>${F.price(b.o)}</b></span
        ><span>Máx <b>${F.price(b.h)}</b></span
        ><span>Mín <b>${F.price(b.l)}</b></span
        ><span>F <b>${F.price(b.c)}</b></span
        ><span class="t-${F.tone(ch) || 'mute'}">${F.signedPct(ch)}</span><span>Vol <b>${F.compact(b.v)}</b></span>`,
    );
  };
  const config = () => {
    const c = bars.map((b) => b.c);
    const dp = F.priceDigits(c.at(-1));
    const o = [];
    if (view.over.has('sma5')) o.push({ values: sma(c, 5), color: 's2' });
    if (view.over.has('sma20')) o.push({ values: sma(c, 20), color: 's3' });
    if (view.over.has('ema50')) o.push({ values: ema(c, 50), color: 's4' });
    return {
      bars,
      type: view.type,
      overlays: o,
      band: view.over.has('bb') ? bollinger(c) : null,
      lower: lowerPanel(view.lower, bars, dp),
      fmt: (v) => F.price(v, dp),
    };
  };

  const load = async () => {
    const my = ++seq;
    const { asset, interval } = state;
    replaceURL('mercados', { ativo: asset, intervalo: interval });
    for (const a of $$('.watch a', body)) {
      if (a.dataset.asset === asset) a.setAttribute('aria-current', 'true');
      else a.removeAttribute('aria-current');
    }
    await fill(
      slot('main'),
      () => all(q('markets.candles', { asset, interval }), q('markets.assets')),
      ([d, list]) => {
        const a = list.find((x) => x.symbol === asset);
        return html`<div class="quote">
            <div class="quote-n">${asset}<small>${a?.name ?? ''}, ${classById(a?.cls)?.label ?? ''}</small></div>
            <div class="quote-p">
              <b>${F.price(a?.last)}</b
              ><span class="t-${F.tone(a?.changePct) || 'mute'}">${F.signedPct(a?.changePct)} em 24 h</span>
            </div>
            ${facts([
              ['Máxima 24 h', F.price(a?.high)],
              ['Mínima 24 h', F.price(a?.low)],
              ['Volume 24 h', F.compact(a?.volume)],
            ])}
          </div>
          <div class="tools">
            ${select({ name: 'asset', options: options(list), value: asset })}${seg(
              'int',
              INTERVALS.map((i) => ({ id: i.id, label: i.id })),
              interval,
              'Intervalo',
            )}${seg(
              'type',
              [
                { id: 'velas', label: 'Candles' },
                { id: 'linha', label: 'Linha' },
              ],
              view.type,
              'Tipo de gráfico',
            )}
            <div class="seg" role="group" aria-label="Aproximação">
              <button type="button" data-zoom="1.3" aria-label="Afastar">${icon('zoom-out')}</button
              ><button type="button" data-zoom="0.77" aria-label="Aproximar">${icon('zoom-in')}</button>
            </div>
          </div>
          <div class="chips" role="group" aria-label="Indicadores sobre o preço">
            ${OVER.map((o) => html`<button type="button" class="chip" data-over="${o.id}" aria-pressed="${view.over.has(o.id) ? 'true' : 'false'}"><i data-c="${o.color}"></i>${o.label}</button>`)}
          </div>
          <div class="tools">${seg('low', LOWER, view.lower, 'Indicador inferior')}</div>
          <div class="ohlc" data-ohlc></div>
          <div class="chart" data-chart></div>
          <p class="cap">
            Arraste para mover, use dois dedos ou os botões para aproximar. Com foco no gráfico, use as setas do
            teclado.
          </p>`;
      },
      {
        signal,
        lines: 10,
        after: (el, [d]) => {
          if (my !== seq) return;
          bars = d.bars;
          chart?.destroy();
          chart = new CandleChart($('[data-chart]', el), {
            ...config(),
            signal,
            height: (w) => (w < 560 ? 400 : 500),
            label: `Gráfico de ${asset}, intervalo ${interval}`,
            watermark: isDemo() ? `${asset} ${interval}, DEMO` : `${asset} ${interval}`,
            onHover: legend,
          });
          legend(null);
          renderSide();
        },
      },
    );
    if (my === seq && !$('[data-chart]', body)) {
      bars = [];
      for (const n of ['read', 'chg']) setHTML(slot(n), html`<p class="none">Sem candles para calcular.</p>`);
    }
  };

  const renderSide = () => {
    const r = reading(bars);
    fill(
      slot('read'),
      async () => ({ status: STATUS.READY, data: r, provenance: null }),
      () =>
        html`${facts([
          ['Regime', mark('regime', r.regime)],
          ['Sinal', mark('sinal', r.signal)],
          ['RSI 14', F.num(r.rsi, 1)],
          ['Média 5', F.price(r.fast)],
          ['Média 20', F.price(r.slow)],
          ['Distância', F.pct(r.gap)],
          ['ATR 14', F.price(r.atr)],
          ['Volatilidade', F.pct(r.vol), '', 'Desvio-padrão dos retornos das últimas 100 barras'],
        ])}`,
      { signal },
    ).then(() => copyProv('read'));
    const last = bars.at(-1);
    const rows = [
      ['1 dia', DAY],
      ['7 dias', 7 * DAY],
      ['30 dias', 30 * DAY],
      ['90 dias', 90 * DAY],
    ].map(([n, ms]) => {
      const from = bars.find((b) => b.t >= last.t - ms);
      const ok = bars[0].t <= last.t - ms;
      const seg2 = bars.filter((b) => b.t >= last.t - ms);
      return {
        n,
        ch: ok ? (last.c / from.c - 1) * 100 : null,
        hi: ok ? Math.max(...seg2.map((b) => b.h)) : null,
        lo: ok ? Math.min(...seg2.map((b) => b.l)) : null,
      };
    });
    setHTML(
      slot('chg'),
      table({
        rows,
        stack: false,
        cols: [
          { label: 'Período', lead: true, get: (x) => x.n },
          {
            label: 'Variação',
            num: true,
            get: (x) => html`<span class="t-${F.tone(x.ch) || 'mute'}">${F.signedPct(x.ch)}</span>`,
          },
          { label: 'Máxima', num: true, get: (x) => F.price(x.hi) },
          { label: 'Mínima', num: true, get: (x) => F.price(x.lo) },
        ],
      }),
    );
    copyProv('chg');
  };
  const copyProv = (n) => {
    const from = slot('main')?.closest('.cell').querySelector('[data-prov]');
    const to = slot(n)?.closest('.cell').querySelector('[data-prov]');
    if (from && to) to.innerHTML = from.innerHTML;
  };

  fill(
    slot('watch'),
    () => q('markets.assets'),
    (list) => {
      assets = list;
      return html`${MARKET_CLASSES.map((c) => {
        const l = list.filter((a) => a.cls === c.id);
        return l.length
          ? html`<div class="watch-g">${c.label}</div>
              ${l.map(
                (a) =>
                  html`<a
                    href="#/mercados?ativo=${a.symbol}"
                    data-asset="${a.symbol}"
                    ${a.symbol === state.asset ? html`aria-current="true"` : ''}
                    ><span><b>${a.symbol}</b><small>${a.name}</small></span
                    >${spark(a.spark, { w: 64, h: 24, tone: F.tone(a.changePct) })}<span
                      class="t-${F.tone(a.changePct) || 'mute'}"
                      >${F.price(a.last)}<small>${F.signedPct(a.changePct)}</small></span
                    ></a
                  >`,
              )}`
          : '';
      })}`;
    },
    { signal, lines: 9 },
  );
  load();

  on(
    body,
    'click',
    '[data-asset]',
    (e, a) => {
      e.preventDefault();
      state.asset = a.dataset.asset;
      load();
      if (window.innerWidth < 1000) slot('main').closest('.cell').scrollIntoView({ block: 'start' });
    },
    signal,
  );
  on(
    body,
    'change',
    '#f-asset',
    (_, s) => {
      state.asset = s.value;
      load();
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-seg="int"]',
    (_, b) => {
      state.interval = b.dataset.v;
      load();
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-seg="type"]',
    (_, b) => {
      view.type = b.dataset.v;
      pressSeg(body, 'type', view.type);
      chart?.set({ type: view.type });
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-seg="low"]',
    (_, b) => {
      view.lower = b.dataset.v;
      pressSeg(body, 'low', view.lower);
      chart?.set(config());
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-over]',
    (_, b) => {
      const id = b.dataset.over;
      if (!view.over.delete(id)) view.over.add(id);
      b.setAttribute('aria-pressed', String(view.over.has(id)));
      chart?.set(config());
    },
    signal,
  );
  on(body, 'click', '[data-zoom]', (_, b) => chart?.zoom(Number(b.dataset.zoom)), signal);
  on(
    body,
    'click',
    '[data-act="help"]',
    () =>
      openDialog({
        title: 'Como ler este gráfico',
        body: html`<div class="stack-v">
          <p>
            No modo demonstrativo os preços são sintéticos, gerados por uma semente fixa. Eles não representam nenhum
            mercado.
          </p>
          <p>
            O RSI do núcleo usa média simples de 14 variações, não a suavização de Wilder. Por isso o valor difere do de
            outras plataformas.
          </p>
          <p>Indicadores descrevem o passado do preço. Nenhum deles prevê resultado.</p>
        </div>`,
      }),
    signal,
  );
}

function mountCompare(body, { signal, q }) {
  setHTML(
    body,
    deck(
      cell({
        title: 'Desempenho relativo',
        slot: 'cmp',
        actions: seg(
          'days',
          [
            { id: '7', label: '7 dias' },
            { id: '30', label: '30 dias' },
            { id: '90', label: '90 dias' },
          ],
          String(view.days),
          'Janela',
        ),
        note: 'Variação percentual desde o início da janela. Escolha de 2 a 5 ativos.',
      }),
      cell({ title: 'Comparação', span: 7, slot: 'tab', flush: true }),
      cell({
        title: 'Correlação dos retornos de 4 h',
        span: 5,
        slot: 'cor',
        note: 'De −1 a 1. Valores altos indicam que os ativos se movem juntos e diversificam pouco.',
      }),
    ),
  );
  const slot = (n) => $(`[data-slot="${n}"]`, body);
  let chart = null;
  const load = () =>
    fill(
      slot('cmp'),
      async () => {
        const list = await q('markets.assets');
        if (list?.status !== STATUS.READY) return list;
        view.compare = view.compare.filter((s) => list.data.some((a) => a.symbol === s));
        const r = await all(...view.compare.map((asset) => q('markets.candles', { asset, interval: '4h' })));
        return r?.status === STATUS.READY ? { ...r, data: { list: list.data, sets: r.data } } : r;
      },
      ({ list }) =>
        html`<div class="chips">
            ${list.map((a) => html`<button type="button" class="chip" data-cmp="${a.symbol}" aria-pressed="${view.compare.includes(a.symbol) ? 'true' : 'false'}">${a.symbol}</button>`)}
          </div>
          <div class="tools"></div>
          <div data-chart></div>`,
      {
        signal,
        lines: 8,
        quiet: true,
        after: (el, { list, sets }) => {
          const end = Math.max(...sets.map((s) => s.bars.at(-1).t));
          const from = end - view.days * DAY;
          const cut = sets.map((s) => ({ asset: s.asset, bars: s.bars.filter((b) => b.t >= from) }));
          chart?.destroy();
          chart = new LineChart($('[data-chart]', el), {
            signal,
            height: (w) => (w < 560 ? 260 : 340),
            label: 'Comparação de desempenho',
            fmt: (v) => F.signedPct(v),
            axisFmt: (v) => F.pct(v, 0),
            watermark: isDemo() ? 'DEMO' : '',
            baseline: { v: 0 },
            series: cut.map((s, i) => ({
              name: s.asset,
              color: `s${i + 1}`,
              points: s.bars.map((b) => ({ t: b.t, v: (b.c / s.bars[0].c - 1) * 100 })),
            })),
          });
          const rets = cut.map((s) => {
            const m = new Map();
            s.bars.forEach((b, i) => {
              if (i) m.set(b.t, b.c / s.bars[i - 1].c - 1);
            });
            return m;
          });
          setHTML(
            slot('tab'),
            table({
              rows: cut,
              cols: [
                {
                  label: 'Ativo',
                  lead: true,
                  get: (s) =>
                    html`<a class="link" href="#/mercados?ativo=${s.asset}">${s.asset}</a
                      ><small>${list.find((a) => a.symbol === s.asset)?.name}</small>`,
                },
                {
                  label: 'Variação',
                  num: true,
                  get: (s) => {
                    const v = (s.bars.at(-1).c / s.bars[0].c - 1) * 100;
                    return html`<span class="t-${F.tone(v)}">${F.signedPct(v)}</span>`;
                  },
                },
                { label: 'Volatilidade por barra', num: true, get: (_, i) => F.pct(std([...rets[i].values()]) * 100) },
                {
                  label: 'Maior queda',
                  num: true,
                  get: (s) => {
                    let pk = 0;
                    let dd = 0;
                    for (const b of s.bars) {
                      pk = Math.max(pk, b.c);
                      dd = Math.min(dd, (b.c / pk - 1) * 100);
                    }
                    return F.pct(dd);
                  },
                },
              ],
            }),
          );
          const cor = (a, b) => {
            const k = [...a.keys()].filter((t) => b.has(t));
            const x = k.map((t) => a.get(t));
            const y = k.map((t) => b.get(t));
            const mx = mean(x);
            const my = mean(y);
            return mean(x.map((v, i) => (v - mx) * (y[i] - my))) / (std(x) * std(y));
          };
          setHTML(
            slot('cor'),
            html`<div class="tw">
              <table class="heat">
                <thead>
                  <tr>
                    <th></th>
                    ${cut.map((s) => html`<th>${s.asset.replace('USDT', '')}</th>`)}
                  </tr>
                </thead>
                <tbody>
                  ${cut.map(
                    (s, i) =>
                      html`<tr>
                        <th>${s.asset.replace('USDT', '')}</th>
                        ${cut.map((_, j) => {
                          const v = i === j ? 1 : cor(rets[i], rets[j]);
                          return html`<td class="a${Math.min(4, Math.floor(Math.abs(v) * 5))} ${v < 0 ? 'neg' : ''}">
                            <i></i><span>${F.num(v)}</span>
                          </td>`;
                        })}
                      </tr>`,
                  )}
                </tbody>
              </table>
            </div>`,
          );
          const tag = slot('cmp').closest('.cell').querySelector('[data-prov]').innerHTML;
          for (const n of ['tab', 'cor']) slot(n).closest('.cell').querySelector('[data-prov]').innerHTML = tag;
        },
      },
    );
  load();
  on(
    body,
    'click',
    '[data-cmp]',
    (_, b) => {
      const s = b.dataset.cmp;
      const on1 = view.compare.includes(s);
      if (on1 && view.compare.length <= 2) return toast('Mantenha pelo menos dois ativos na comparação.', 'warn');
      if (!on1 && view.compare.length >= 5)
        return toast('O limite é de cinco ativos. Remova um para incluir outro.', 'warn');
      view.compare = on1 ? view.compare.filter((x) => x !== s) : [...view.compare, s];
      load();
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-seg="days"]',
    (_, b) => {
      view.days = Number(b.dataset.v);
      pressSeg(body, 'days', b.dataset.v);
      load();
    },
    signal,
  );
}

function mountHistory(body, { signal, q, state }) {
  let bars = [];
  let n = 60;
  setHTML(
    body,
    deck(
      cell({
        title: 'Histórico de candles',
        slot: 'h',
        flush: true,
        actions: html`<div data-pick></div>
          ${seg(
            'int',
            INTERVALS.map((i) => ({ id: i.id, label: i.id })),
            state.interval,
            'Intervalo',
          )}${btn('CSV', { kind: 'small', ic: 'download', act: 'csv' })}`,
      }),
    ),
  );
  const el = $('[data-slot="h"]', body);
  q('markets.assets').then((r) => {
    if (r?.status === STATUS.READY)
      setHTML($('[data-pick]', body), select({ name: 'asset', options: options(r.data), value: state.asset }));
  });
  const paint = () =>
    html`${table({
      rows: bars.slice(-n).reverse(),
      cols: [
        { label: 'Abertura do candle', lead: true, get: (b) => F.dateTimeFull(b.t) },
        { label: 'Abertura', num: true, get: (b) => F.price(b.o) },
        { label: 'Máxima', num: true, get: (b) => F.price(b.h) },
        { label: 'Mínima', num: true, get: (b) => F.price(b.l) },
        { label: 'Fechamento', num: true, get: (b) => F.price(b.c) },
        {
          label: 'Variação',
          num: true,
          get: (b) => {
            const v = (b.c / b.o - 1) * 100;
            return html`<span class="t-${F.tone(v) || 'mute'}">${F.signedPct(v)}</span>`;
          },
        },
        { label: 'Volume', num: true, get: (b) => F.compact(b.v) },
      ],
    })}${n < bars.length ? html`<p class="none">Mostrando ${F.int(Math.min(n, bars.length))} de ${F.int(bars.length)}. ${btn('Mostrar mais', { kind: 'small', act: 'more' })}</p>` : ''}`;
  const load = () => {
    n = 60;
    bars = [];
    replaceURL('mercados/historico', { ativo: state.asset, intervalo: state.interval });
    return fill(
      el,
      () => q('markets.candles', { asset: state.asset, interval: state.interval }),
      (d) => {
        bars = d.bars;
        return paint();
      },
      { signal, lines: 10 },
    );
  };
  load();
  on(
    body,
    'click',
    '[data-act="more"]',
    () => {
      n += 120;
      setHTML(el, paint());
    },
    signal,
  );
  on(
    body,
    'change',
    '#f-asset',
    (_, s) => {
      state.asset = s.value;
      load();
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-seg="int"]',
    (_, b) => {
      state.interval = b.dataset.v;
      pressSeg(body, 'int', state.interval);
      load();
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-act="csv"]',
    () => {
      if (!bars.length) return toast('Não há candles para exportar.', 'warn');
      const p = isDemo() ? 'DEMO' : 'BACKEND';
      download(
        `${p.toLowerCase()}_${state.asset}_${state.interval}.csv`,
        toCSV(
          bars.map((b) => ({
            procedencia: p,
            ativo: state.asset,
            intervalo: state.interval,
            abertura_utc: new Date(b.t).toISOString(),
            open: b.o,
            high: b.h,
            low: b.l,
            close: b.c,
            volume: b.v,
          })),
        ),
        'text/csv',
      );
      toast(`${F.int(bars.length)} candles exportados.`);
    },
    signal,
  );
}

function mountCoverage(body, { signal, q }) {
  setHTML(
    body,
    deck(
      cell({ title: 'Classes de mercado', slot: 'c', flush: true }),
      cell({
        title: 'Como acrescentar um mercado',
        prov: false,
        body: html`<ol class="rules">
          <li>O backend passa a coletar o ativo e grava candles no formato já usado pelo Market Data Feed.</li>
          <li>O contrato <code>GET /markets/assets</code> devolve o ativo com a classe correspondente.</li>
          <li>
            Se a classe for nova, inclua uma linha em <code>config/markets.config.js</code>. Lista, busca e gráficos
            passam a mostrá-la.
          </li>
        </ol>`,
      }),
    ),
  );
  fill(
    $('[data-slot="c"]', body),
    () => q('markets.assets'),
    (list) =>
      table({
        rows: [
          ...MARKET_CLASSES.map((c) => ({ ...c, items: list.filter((a) => a.cls === c.id) })),
          { id: 'futuro', label: 'Mercados futuros', core: false, items: [], future: true },
        ],
        cols: [
          { label: 'Classe', lead: true, get: (c) => c.label },
          {
            label: 'Ativos nesta tela',
            full: true,
            get: (c) =>
              c.future
                ? 'Espaço reservado para novas classes'
                : html`${c.items.map((a, i) => html`${i ? ', ' : ''}<a href="#/mercados?ativo=${a.symbol}">${a.symbol}</a>`)}`,
          },
          {
            label: 'Coleta no núcleo',
            get: (c) => (c.core ? markText('Implementada no código', 'pos') : markText('Não implementada', 'mute')),
          },
          { label: 'Fonte no núcleo', get: (c) => (c.core ? 'Binance, dados públicos' : '–') },
        ],
      }),
    { signal },
  );
}

export default {
  async mount(root, { params, query: qs, signal }) {
    const tab = TABS.some((t) => t.id === params[0]) ? params[0] : '';
    const q = (id, p) => query(id, p, { signal });
    root.innerHTML = String(
      html`${pageHead({ title: 'Market Intelligence', lead: 'Preço, volume, indicadores e comparação entre classes de ativos.' })}${tabs('mercados', TABS, tab)}
        <div data-body></div>`,
    );
    const body = $('[data-body]', root);
    setHTML(body, html`<div class="pad-x">${skeleton(9)}</div>`);
    const list = await q('markets.assets');
    if (signal.aborted || !list) return;
    if (list.status !== STATUS.READY) {
      setHTML(body, html`<div class="page">${stateView(list)}</div>`);
      on(body, 'click', '[data-act="retry"]', () => window.dispatchEvent(new HashChangeEvent('hashchange')), signal);
      return;
    }
    const state = {
      asset: list.data.some((a) => a.symbol === qs.ativo) ? qs.ativo : list.data[0].symbol,
      interval: INTERVALS.some((i) => i.id === qs.intervalo) ? qs.intervalo : '4h',
    };
    const ctx = { signal, q, state };
    if (tab === 'comparar') mountCompare(body, ctx);
    else if (tab === 'historico') mountHistory(body, ctx);
    else if (tab === 'cobertura') mountCoverage(body, ctx);
    else mountChart(root, body, ctx);
  },
};
