import { html, icon, on, $ } from '../assets/js/lib/dom.js';
import { cell, deck, pageHead, seg, pressSeg, facts, linkTo, mark, markText, table } from '../components/ui.js';
import { fill, all } from '../components/states.js';
import { gateSummary, gateLimits } from '../components/gate.js';
import { pipeline } from '../components/pipeline.js';
import { LineChart } from '../components/charts/line-chart.js';
import { spark } from '../components/charts/svg.js';
import { query, isDemo } from '../services/data-service.js';
import { MODULES } from '../config/modules.registry.js';
import { label } from '../adapters/labels.js';
import { STATUS } from '../services/resource.js';
import * as F from '../assets/js/lib/format.js';

const RANGES = [
  { id: '7', label: '7 dias' },
  { id: '30', label: '30 dias' },
  { id: '0', label: 'Tudo' },
];
const HIGHLIGHT = ['BTCUSDT', 'ETHUSDT', 'XRPUSDT'];
const DAY = 86_400_000;

/** Alertas derivados do estado, do mais grave para o mais leve. */
export function alertsOf(state, positions, decisions) {
  const out = [];
  if (state.blocked)
    out.push({
      tone: 'neg',
      title: 'Risk Gate bloqueado',
      text: `${label('motivo', state.reason).label}. ${label('motivo', state.reason).help}`,
      to: 'risco',
    });
  if (state.exposureUsedPct >= 80 && state.reason !== 'LIMITE_DE_EXPOSICAO_ATINGIDO')
    out.push({
      tone: 'warn',
      title: 'Exposição perto do teto',
      text: `${F.pct(state.exposureUsedPct, 0)} do limite em uso.`,
      to: 'risco',
    });
  if (state.dailyUsedPct >= 60 && state.reason !== 'LIMITE_DIARIO_ATINGIDO')
    out.push({
      tone: 'warn',
      title: 'Perda diária elevada',
      text: `${F.pct(state.dailyUsedPct, 0)} do limite do dia em uso.`,
      to: 'risco',
    });
  for (const p of positions)
    if (p.stopDistancePct !== null && p.stopDistancePct < 1.5)
      out.push({
        tone: 'warn',
        title: `${p.asset} perto do stop`,
        text: `Faltam ${F.pct(p.stopDistancePct)} até ${F.price(p.stop)}.`,
        to: 'risco/posicoes',
      });
  const refused = decisions.filter((d) => d.simulation === 'BLOQUEADA_NA_ABERTURA').length;
  if (refused)
    out.push({
      tone: 'warn',
      title: 'Entradas recusadas na abertura',
      text: `${F.plural(refused, 'entrada aprovada', 'entradas aprovadas')} pelo risco e recusadas pelo simulador.`,
      to: 'risco/auditoria',
    });
  return out;
}

export default {
  async mount(root, { signal }) {
    const q = (id, p) => query(id, p, { signal });
    root.innerHTML = String(
      html`${pageHead({ title: 'Dashboard', lead: 'Conta simulada, limites de risco e o que o sistema fez na última varredura.' })}
      ${deck(
        cell({
          title: 'Patrimônio simulado',
          span: 8,
          slot: 'equity',
          actions: seg('range', RANGES, '0', 'Período do gráfico'),
        }),
        cell({ title: 'Risk Gate', span: 4, slot: 'gate', actions: linkTo('risco', 'Limites') }),
        cell({ title: 'Última varredura', slot: 'pipe', actions: linkTo('ai-core/decisoes', 'Decisões') }),
        cell({ title: 'Mercado', span: 5, slot: 'market', flush: true, actions: linkTo('mercados', 'Gráficos') }),
        cell({ title: 'Oportunidades', span: 4, slot: 'opp', note: 'Corte do Decision Engine: 70 pontos.' }),
        cell({ title: 'Alertas', span: 3, slot: 'alerts' }),
        cell({ title: 'Atividade recente', span: 6, slot: 'activity' }),
        cell({ title: 'Atividade da IA', span: 6, slot: 'ai', actions: linkTo('ai-core', 'AI Core') }),
        cell({ title: 'Módulos', slot: 'modules', actions: linkTo('sistema', 'System Monitor') }),
      )}`,
    );
    const slot = (n) => $(`[data-slot="${n}"]`, root);
    const opt = { signal };
    let charts = [];
    let series = [];
    let range = '0';

    const drawEquity = () => {
      const last = series.at(-1).t;
      const cut = range === '0' ? -Infinity : last - Number(range) * DAY;
      const pts = series.filter((p) => p.t >= cut);
      charts[0].set({
        series: [{ name: 'Patrimônio', color: 's1', area: true, points: pts.map((p) => ({ t: p.t, v: p.equity })) }],
      });
      charts[1].set({
        series: [
          {
            name: 'Drawdown',
            color: 'neg',
            area: true,
            width: 1.4,
            points: pts.map((p) => ({ t: p.t, v: p.drawdown })),
          },
        ],
      });
    };

    fill(
      slot('equity'),
      () => all(q('account.summary'), q('account.equity')),
      ([a]) =>
        html` <div class="hero-v">
            <b data-equity>${F.num(a.equity)}<small>${a.currency}</small></b
            ><span class="t-${F.tone(a.result) || 'mute'}"
              >${F.signed(a.result)} (${F.signedPct(a.resultPct)}) <em>desde o início</em></span
            >
          </div>
          <div class="hero-f">
            ${facts([
              ['Saldo simulado', F.num(a.cash)],
              ['Exposição', `${F.num(a.exposure)} (${F.pct(a.exposurePct, 1)})`],
              ['Resultado realizado', F.signed(a.realized), F.tone(a.realized)],
              ['Resultado aberto', F.signed(a.unrealized), F.tone(a.unrealized)],
              ['Hoje, realizado', F.signed(a.dailyRealized), F.tone(a.dailyRealized)],
              ['Drawdown atual', F.pct(-a.drawdownPct), '', 'Queda em relação ao maior patrimônio já registrado'],
              ['Pior drawdown', F.pct(-a.maxDrawdownPct)],
            ])}
          </div>
          <div data-c1></div>
          <div class="dd" data-c2></div>`,
      {
        ...opt,
        lines: 8,
        after: (el, [a, s]) => {
          series = s;
          for (const c of charts) c.destroy();
          const mk = {
            signal,
            series: [{ name: 'Patrimônio', color: 's1', points: s.map((p) => ({ t: p.t, v: p.equity })) }],
          };
          const wm = isDemo() ? 'SIMULAÇÃO, DEMO' : 'SIMULAÇÃO';
          const c1 = new LineChart($('[data-c1]', el), {
            ...mk,
            height: (w) => (w < 560 ? 200 : 250),
            label: 'Curva de patrimônio simulado',
            watermark: wm,
            minAxis: 48,
            baseline: { v: a.initial, label: 'Capital inicial' },
            onHover: (t) => c2.setHover(t),
          });
          const c2 = new LineChart($('[data-c2]', el), {
            ...mk,
            height: 96,
            max: 0,
            minAxis: 48,
            fmt: (v) => F.pct(v),
            axisFmt: (v) => F.pct(v, 1),
            label: 'Drawdown da conta simulada',
            onHover: (t) => c1.setHover(t),
          });
          charts = [c1, c2];
          drawEquity();
        },
      },
    );
    on(
      root,
      'click',
      '[data-seg="range"]',
      (_, b) => {
        range = b.dataset.v;
        pressSeg(root, 'range', range);
        if (series.length) drawEquity();
      },
      signal,
    );

    const openPositions = () =>
      q('account.positions', { status: 'OPEN' }).then((r) =>
        r?.status === STATUS.EMPTY ? { ...r, status: STATUS.READY, data: [] } : r,
      );
    fill(
      slot('gate'),
      () => all(q('risk.state'), openPositions()),
      ([s, pos]) =>
        html`${gateSummary(s)}${gateLimits(s)}
          <ul class="pos-mini" aria-label="Posições simuladas abertas">
            ${
              pos.length
                ? pos.map(
                    (p) =>
                      html`<li>
                        <span
                          ><a href="#/risco/posicoes">${p.asset}</a
                          ><small>${label('lado', p.side).label}, stop ${F.price(p.stop)}</small></span
                        ><span class="t-${F.tone(p.unrealized) || 'mute'}"
                          >${F.signed(p.unrealized)}<small>resultado aberto</small></span
                        >
                      </li>`,
                  )
                : html`<li class="mute">Nenhuma posição simulada aberta.</li>`
            }
          </ul>`,
      opt,
    );
    const scan = q('analysis.latest');
    let first = true;
    const latest = () => {
      if (first) {
        first = false;
        return scan;
      }
      return q('analysis.latest');
    };
    fill(
      slot('pipe'),
      latest,
      (r) =>
        html`${pipeline(r)}
          <p class="cap">
            Concluída em ${F.dateTimeFull(r.at)} ${F.tzLabel()}.
            ${r.errors.length ? F.plural(r.errors.length, 'erro', 'erros') : 'Sem erros.'}
          </p>`,
      opt,
    );

    fill(
      slot('market'),
      () => q('markets.assets'),
      (list) => {
        const core = list.filter((a) => HIGHLIGHT.includes(a.symbol));
        const others = ['forex', 'acoes', 'indices', 'commodities']
          .map((c) => list.find((a) => a.cls === c))
          .filter(Boolean);
        return table({
          rows: [...core, ...others],
          stack: false,
          cols: [
            {
              label: 'Ativo',
              lead: true,
              get: (a) =>
                html`<a class="link" href="#/mercados?ativo=${a.symbol}">${a.symbol}</a><small>${a.name}</small>`,
            },
            { label: 'Preço', num: true, get: (a) => F.price(a.last) },
            {
              label: '24 h',
              num: true,
              get: (a) => html`<span class="t-${F.tone(a.changePct) || 'mute'}">${F.signedPct(a.changePct)}</span>`,
            },
            {
              label: 'Tendência',
              num: true,
              cls: 'sp',
              get: (a) => spark(a.spark, { w: 72, h: 24, tone: F.tone(a.changePct) }),
            },
          ],
        });
      },
      opt,
    );

    fill(
      slot('opp'),
      () => all(q('analysis.latest')),
      ([r]) =>
        html`${[...r.results]
          .sort((a, b) => b.score - a.score)
          .map(
            (x) =>
              html`<div class="opp">
                <div class="opp-h"><span>${x.asset} ${mark('acao', x.action)}</span><span>${x.score} pontos</span></div>
                <div class="score ${x.score >= 70 ? 'on' : ''}"><i data-w="${x.score}"></i></div>
                <p>
                  ${label('decisao', x.status).label}. Regime ${label('regime', x.regime).label.toLowerCase()}, RSI
                  ${F.num(x.rsi, 1)}.
                </p>
                ${x.action !== 'AGUARDAR' ? html`<p>${x.risk?.reason ? label('motivo', x.risk.reason).label : label('risco', x.riskStatus).label}${x.risk?.status === 'BLOQUEADO' ? '' : `. ${label('simulacao', x.simulation).label}`}</p>` : ''}
              </div>`,
          )}`,
      opt,
    );

    fill(
      slot('alerts'),
      () => all(q('risk.state'), openPositions(), q('decisions.list', { limit: 60 })),
      ([s, p, d]) => {
        const list = alertsOf(s, p, d);
        return list.length
          ? html`<ul class="alerts">
              ${list.map(
                (a) =>
                  html`<li>
                    ${markText(a.title, a.tone)}
                    <p>${a.text} <a href="#/${a.to}">Ver</a></p>
                  </li>`,
              )}
            </ul>`
          : html`<p class="mk t-pos">Nenhum alerta ativo.</p>`;
      },
      opt,
    );

    fill(
      slot('activity'),
      () => all(q('account.events', { limit: 5 }), q('decisions.list', { limit: 14, only: 'direcionais' })),
      ([ev, dec]) => {
        const items = [
          ...ev.map((e) => ({
            at: e.at,
            title: `${e.asset}: posição ${e.action === 'OPEN' ? 'aberta' : 'encerrada'}`,
            text: html`${label('lado', e.side).label} a
            ${F.price(e.price)}${e.action === 'OPEN' ? '' : html`, resultado <span class="t-${F.tone(e.netPnl)}">${F.signed(e.netPnl)}</span>`}`,
          })),
          ...dec
            .filter((d) => d.risk?.status === 'BLOQUEADO')
            .slice(0, 5)
            .map((d) => ({
              at: d.at,
              title: `${d.asset}: entrada bloqueada`,
              text: label('motivo', d.risk.reason).label,
            })),
        ]
          .sort((a, b) => b.at - a.at)
          .slice(0, 7);
        return html`<ul class="feed">
          ${items.map(
            (i) =>
              html`<li>
                <time>${F.dateTime(i.at)}</time>
                <p>${i.title}<small>${i.text}</small></p>
              </li>`,
          )}
        </ul>`;
      },
      opt,
    );

    fill(
      slot('ai'),
      () => all(q('ai.reports'), q('ai.hypotheses'), q('ai.models')),
      ([rep, hyp, models]) => {
        const active = models.find((m) => m.active);
        const open = hyp.filter((h) => h.status === 'ABERTA' || h.status === 'INCONCLUSIVA').length;
        return html`${facts([
            ['Modelo ativo', active?.name ?? 'Nenhum'],
            ['Relatórios', F.int(rep.length)],
            ['Hipóteses em aberto', F.int(open)],
          ])}
          <ul class="feed">
            ${rep.slice(0, 4).map(
              (r) =>
                html`<li>
                  <time>${F.dateTime(r.at)}</time>
                  <p><a href="#/ai-core/analises?id=${r.id}">${r.title}</a><small>${r.paragraphs[0]}</small></p>
                </li>`,
            )}
          </ul>`;
      },
      opt,
    );

    fill(
      slot('modules'),
      () => q('system.modules'),
      (m) =>
        html`<ul class="mods">
          ${MODULES.map(
            (x) =>
              html`<li>
                <a href="#/${x.page}"
                  ><span>${x.name}</span>${mark('modulo', m.get(x.id)?.state ?? 'SEM_INFORMACAO')}</a
                >
              </li>`,
          )}
        </ul>`,
      opt,
    );
  },
};
