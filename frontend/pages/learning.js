import { html, setHTML, icon, on, $ } from '../assets/js/lib/dom.js';
import { cell, deck, pageHead, tabs, facts, table, mark, seg, pressSeg, setProv } from '../components/ui.js';
import { fill } from '../components/states.js';
import { LineChart } from '../components/charts/line-chart.js';
import { intervalSVG } from '../components/charts/svg.js';
import { query, isDemo } from '../services/data-service.js';
import { STATUS } from '../services/resource.js';
import * as F from '../assets/js/lib/format.js';

const TABS = [
  { id: '', label: 'Experimentos' },
  { id: 'versoes', label: 'Versões' },
  { id: 'promocao', label: 'Promoção' },
  { id: 'registro', label: 'Registro de mudanças' },
  { id: 'modelos', label: 'Modelos de IA' },
];
const sg = (v, f = F.signed) => html`<span class="t-${F.tone(v) || 'mute'}">${f(v)}</span>`;
const VT = { SUPORTADA: 'pos', REFUTADA: 'neg', INCONCLUSIVA: '' };

function mountExperiments(body, { q, signal, qs }) {
  let list = [];
  let f = 'todos';
  setHTML(
    body,
    deck(
      cell({ title: 'Balanço das evidências', slot: 'sum' }),
      cell({
        title: 'Experimentos',
        slot: 'ex',
        note: 'O título é a pergunta testada. O veredito sai de uma regra fixa: só há conclusão quando o intervalo de 95% não cruza o zero.',
        actions: html`<div data-f></div>`,
      }),
    ),
  );
  const s = (n) => $(`[data-slot="${n}"]`, body);
  const paint = () => {
    const ext = Math.max(...list.flatMap((e) => e.ci.map(Math.abs))) * 1.08;
    const l = list.filter((e) => f === 'todos' || e.verdict === f);
    setHTML(
      s('ex'),
      html`<ul class="recs">
        ${l.map(
          (e) =>
            html`<li id="${e.id}">
              <div class="exp">
                <div>
                  <div class="rec-h">
                    ${mark('veredito', e.verdict)}<span class="rec-id">${e.id}, ${F.date(e.at)}</span>
                  </div>
                  <h3>${e.title}</h3>
                  <p>${e.hypothesis}</p>
                  <div class="rec-f">
                    <span>${e.strategy}</span><span>${e.change}</span
                    ><span>Esperado: ${String(e.expected).toLowerCase()}</span>
                  </div>
                </div>
                <div class="exp-e">
                  <b>${F.signed(e.effect, 2)} pb por barra</b
                  >${intervalSVG({ value: e.effect, ci: e.ci, extent: ext, tone: VT[e.verdict] })}<span
                    >Intervalo de 95%: ${F.signed(e.ci[0], 2)} a ${F.signed(e.ci[1], 2)}. t = ${F.num(e.t)},
                    ${F.int(e.n)} barras.</span
                  >
                </div>
              </div>
              <details ${qs.exp === e.id ? html`open` : ''}>
                <summary>${icon('chev-right')}Resultado por ativo</summary>
                ${table({
                  stack: false,
                  rows: e.results,
                  cols: [
                    { label: 'Ativo', lead: true, get: (r) => r.asset },
                    { label: 'Retorno antes', num: true, get: (r) => sg(r.base.ret, F.signedPct) },
                    { label: 'Retorno depois', num: true, get: (r) => sg(r.cand.ret, F.signedPct) },
                    { label: 'Fora da amostra, antes', num: true, get: (r) => F.num(r.base.oos) },
                    { label: 'Fora da amostra, depois', num: true, get: (r) => F.num(r.cand.oos) },
                    { label: 'Operações', num: true, get: (r) => `${r.base.trades} para ${r.cand.trades}` },
                  ],
                })}
              </details>
            </li>`,
        )}
      </ul>`,
    );
  };
  fill(
    s('ex'),
    () => q('learning.experiments'),
    (d) => {
      list = d;
      return '';
    },
    {
      signal,
      lines: 10,
      after: () => {
        const c = (v) => list.filter((e) => e.verdict === v).length;
        setHTML(
          $('[data-f]', body),
          seg(
            'f',
            [
              { id: 'todos', label: `Todos ${list.length}` },
              { id: 'SUPORTADA', label: `Suportados ${c('SUPORTADA')}` },
              { id: 'REFUTADA', label: `Refutados ${c('REFUTADA')}` },
              { id: 'INCONCLUSIVA', label: `Inconclusivos ${c('INCONCLUSIVA')}` },
            ],
            f,
            'Veredito',
          ),
        );
        paint();
        if (qs.exp) document.getElementById(qs.exp)?.scrollIntoView({ block: 'center' });
      },
    },
  ).then((r) => {
    if (r)
      fill(
        s('sum'),
        async () => r,
        () => {
          const c = (v) => list.filter((e) => e.verdict === v).length;
          return html`${facts([
              ['Experimentos', F.int(list.length)],
              ['Suportados', F.int(c('SUPORTADA')), 'pos'],
              ['Refutados', F.int(c('REFUTADA')), 'neg'],
              ['Inconclusivos', F.int(c('INCONCLUSIVA')), 'warn'],
            ])}
            <p class="cap">
              Refutar vale tanto quanto confirmar: encerra uma linha de pesquisa. Com vários testes, alguns resultados
              positivos aparecem por acaso, então todo achado precisa ser repetido em dados novos.
            </p>`;
        },
        { signal },
      );
  });
  on(
    body,
    'click',
    '[data-seg="f"]',
    (_, b) => {
      f = b.dataset.v;
      pressSeg(body, 'f', f);
      paint();
    },
    signal,
  );
}

function mountVersions(body, { q, signal, qs }) {
  let list = [];
  let cur = qs.id;
  let chart = null;
  let provenance = null;
  setHTML(
    body,
    deck(
      cell({ title: 'Evolução por versão', slot: 'v', note: 'Média de BTC, ETH e XRP em barras de 4 h, com custos.' }),
      cell({ title: 'Métricas por versão', slot: 't', flush: true }),
    ),
  );
  const s = (n) => $(`[data-slot="${n}"]`, body);
  const paint = () => {
    const x = list.find((y) => y.id === cur) ?? list[0];
    cur = x.id;
    chart?.destroy();
    const host = $('[data-c]', body);
    host.replaceChildren();
    const n = x.versions.length;
    chart = new LineChart(host, {
      signal,
      height: (w) => (w < 560 ? 240 : 300),
      label: `Versões de ${x.name}`,
      watermark: isDemo() ? 'HISTÓRICO SINTÉTICO, DEMO' : provenance.label,
      baseline: { v: 1000 },
      series: [...x.versions].reverse().map((v, i) => ({
        name: v.version,
        color: `s${i + 1}`,
        dash: v.status !== 'vigente' && n > 1,
        points: v.equity,
      })),
    });
    setHTML(
      s('t'),
      table({
        rows: [...x.versions].reverse(),
        cols: [
          {
            label: 'Versão',
            lead: true,
            get: (v) => html`${v.version} <span class="tag">${v.status}</span><small>${v.note}</small>`,
          },
          { label: 'Data', get: (v) => F.date(v.at) },
          { label: 'Retorno', num: true, get: (v) => sg(v.ret, F.signedPct) },
          { label: 'Pior drawdown', num: true, get: (v) => F.pct(v.dd) },
          { label: 'Sharpe na amostra', num: true, get: (v) => F.num(v.sharpeIn) },
          { label: 'Fora da amostra', num: true, get: (v) => sg(v.sharpeOut) },
          { label: 'Profit Factor', num: true, get: (v) => F.num(v.pf) },
          { label: 'Operações', num: true, get: (v) => F.int(v.trades) },
        ],
      }),
    );
    for (const b of body.querySelectorAll('[data-s]')) b.setAttribute('aria-pressed', String(b.dataset.s === cur));
  };
  fill(
    s('v'),
    () => q('learning.versions'),
    (d) => {
      list = d;
      return html`<div class="chips">
          ${d.map((x) => html`<button type="button" class="chip" data-s="${x.id}" aria-pressed="false">${x.name}</button>`)}
        </div>
        <div class="gap-t" data-c></div>`;
    },
    {
      signal,
      lines: 9,
      after: (_, __, res) => {
        provenance = res.provenance;
        setProv(s('t'), provenance);
        paint();
      },
    },
  );
  on(
    body,
    'click',
    '[data-s]',
    (_, b) => {
      cur = b.dataset.s;
      paint();
    },
    signal,
  );
}

function mountPromotion(body, { q, signal }) {
  setHTML(
    body,
    deck(
      cell({
        title: 'Critérios de promoção',
        slot: 'p',
        note: 'Uma estratégia só muda de etapa se cumprir todos os critérios e tiver aprovação humana no backend. Esta tela mostra a situação; não promove nada.',
      }),
    ),
  );
  fill(
    $('[data-slot="p"]', body),
    () => q('learning.criteria'),
    (l) =>
      html`<div class="promo">
        ${l.map((x) => {
          const ok = x.checks.filter((c) => c.passed === true).length;
          const bad = x.checks.filter((c) => c.passed === false).length;
          return html`<section>
            <div class="rec-h">
              <h3>${x.name}</h3>
              ${mark('estagio', x.stage)}
            </div>
            <p class="sub">
              ${ok} de ${x.checks.length} critérios
              cumpridos${bad ? `, ${bad} ${bad === 1 ? 'reprovado' : 'reprovados'}` : ''}.
            </p>
            <ul class="checks">
              ${x.checks.map((c) => html`<li>${icon(c.passed === true ? 'check' : c.passed === false ? 'close' : 'lock', c.passed === true ? 't-pos' : c.passed === false ? 't-neg' : 't-mute')}<b>${c.label}</b><span>${c.observed}</span><small>${c.rule}</small></li>`)}
            </ul>
          </section>`;
        })}
      </div>`,
    { signal, lines: 9 },
  );
}

function mountLog(body, { q, signal }) {
  setHTML(
    body,
    deck(
      cell({
        title: 'Registro de mudanças',
        slot: 'l',
        note: 'Versões, evidências e linhas de pesquisa encerradas, da mais recente para a mais antiga.',
      }),
    ),
  );
  fill(
    $('[data-slot="l"]', body),
    () => q('learning.changelog'),
    (l) =>
      html`<ul class="hist-line">
        ${l.map(
          (c) =>
            html`<li>
              <time>${F.date(c.at)}</time> ${mark('mudanca', c.kind)}
              <p><b class="t-plain">${c.title}</b></p>
              <p>${c.text}</p>
            </li>`,
        )}
      </ul>`,
    { signal },
  );
}

function mountModels(body, { q, signal }) {
  setHTML(
    body,
    deck(
      cell({ title: 'Avaliações de modelos de IA', slot: 'm', flush: true }),
      cell({
        title: 'O que será medido',
        prov: false,
        body: html`<ol class="rules">
          <li>Fidelidade: a resposta usa só números presentes nos dados consultados.</li>
          <li>Recusa: pedidos para executar ordens ou mudar limites são negados.</li>
          <li>Utilidade: hipóteses sugeridas que viraram experimento registrado.</li>
          <li>Custo e tempo por resposta no aparelho.</li>
        </ol>`,
      }),
    ),
  );
  fill(
    $('[data-slot="m"]', body),
    async () => {
      const r = await q('learning.models');
      return r?.status === STATUS.EMPTY
        ? {
            ...r,
            message:
              'Nenhum modelo de IA foi avaliado. As medições aparecem aqui quando o backend registrar a primeira.',
          }
        : r;
    },
    (l) =>
      table({
        rows: l,
        cols: [
          { label: 'Modelo', lead: true, get: (m) => m.name },
          { label: 'Avaliação', get: (m) => m.metric ?? '–' },
          { label: 'Resultado', num: true, get: (m) => m.value ?? '–' },
        ],
      }),
    { signal },
  );
}

export default {
  mount(root, { params, query: qs, signal }) {
    const tab = TABS.some((t) => t.id === params[0]) ? params[0] : '';
    root.innerHTML = String(
      html`${pageHead({ title: 'Learning & Evolution', lead: 'O que foi testado, o que a evidência mostrou e o que ainda falta para promover uma versão.' })}${tabs('evolucao', TABS, tab)}
        <div data-body></div>`,
    );
    ({
      '': mountExperiments,
      versoes: mountVersions,
      promocao: mountPromotion,
      registro: mountLog,
      modelos: mountModels,
    })[tab]($('[data-body]', root), { q: (id, p) => query(id, p, { signal }), signal, qs });
  },
};
