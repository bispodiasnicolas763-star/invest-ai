import { html, setHTML, icon, on, $, download } from '../assets/js/lib/dom.js';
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
  select,
  provTag,
  seg,
  pressSeg,
  setProv,
} from '../components/ui.js';
import { fill, all, skeleton } from '../components/states.js';
import { confirmDialog, toast } from '../components/overlay.js';
import { LineChart } from '../components/charts/line-chart.js';
import { query, isDemo } from '../services/data-service.js';
import { STATUS } from '../services/resource.js';
import { drafts } from '../state/local-records.js';
import { label } from '../adapters/labels.js';
import { go, replaceURL } from '../assets/js/lib/router.js';
import * as F from '../assets/js/lib/format.js';

const TABS = [
  { id: '', label: 'Biblioteca' },
  { id: 'comparar', label: 'Comparar' },
  { id: 'experimentos', label: 'Avaliações' },
  { id: 'nova', label: 'Cadastrar' },
];
const STAGES = ['ideia', 'pesquisa', 'backtest', 'validacao', 'simulacao', 'arquivada'];
const ORIGIN = {
  core: ['No código do núcleo', 'pos'],
  demo: ['Exemplo demonstrativo', 'warn'],
  local: ['Rascunho local', 'info'],
};
const pv = (p, v) => `${F.num(v, p.step < 1 ? 1 : 0)}${p.unit && p.unit !== '%' ? ` ${p.unit}` : p.unit}`;
const asDraft = (d) => ({
  ...d,
  stage: 'rascunho',
  origin: 'local',
  version: 'rascunho',
  runnable: !!d.base,
  versions: [],
  indicators: d.indicators ?? [],
  params: d.params ?? [],
});
const sg = (v, f = F.signed) => html`<span class="t-${F.tone(v) || 'mute'}">${f(v)}</span>`;

function mountLibrary(body, { q, signal, qs }) {
  setHTML(
    body,
    deck(
      cell({
        title: 'Etapas de desenvolvimento',
        slot: 'st',
        flush: true,
        note: 'Uma estratégia só avança com evidência. A promoção acontece no backend, com revisão humana.',
      }),
      cell({ title: 'Estratégias', span: 4, slot: 'list', flush: true }),
      cell({ title: 'Ficha', span: 8, slot: 'sheet' }),
    ),
  );
  const s = (n) => $(`[data-slot="${n}"]`, body);
  let list = [];
  let provenance = null;
  let current = qs.id;
  const nav = () => {
    const cur = (x) => (x.id === current ? html`aria-current="true"` : '');
    setHTML(
      s('st'),
      html`<div class="stages">
        ${STAGES.map((k) => {
          const l = list.filter((x) => x.stage === k);
          return html`<div class="stage">
            <h3>${label('estagio', k).label}<b>${l.length}</b></h3>
            ${l.map((x) => html`<a href="#/estrategias?id=${x.id}" data-id="${x.id}" ${cur(x)}>${x.name}</a>`)}
          </div>`;
        })}
      </div>`,
    );
    setHTML(
      s('list'),
      html`<div class="slist">
        ${list.map(
          (x) =>
            html`<a href="#/estrategias?id=${x.id}" data-id="${x.id}" ${cur(x)}
              ><b>${x.name}</b><small>${x.family}, ${x.version}</small>
              <div class="row">
                ${mark('estagio', x.stage)}${markText(...(ORIGIN[x.origin] ?? ['Origem não informada', 'neg']))}
              </div></a
            >`,
        )}
      </div>`,
    );
  };
  const sheet = async () => {
    const x = list.find((y) => y.id === current) ?? list[0];
    if (!x) return;
    current = x.id;
    replaceURL('estrategias', { id: x.id });
    nav();
    await fill(
      s('sheet'),
      async () =>
        x.origin === 'local'
          ? { status: STATUS.READY, data: [], provenance: 'LOCAL' }
          : q('strategies.experiments').then((r) =>
              r?.status === STATUS.EMPTY ? { ...r, status: STATUS.READY, data: [], provenance } : r,
            ),
      (ex) => {
        const mine = ex.filter((e) => e.strategyId === x.id);
        return html`<div class="stack-v">
          <div class="rec-h">
            <h3 class="sheet-t">${x.name}</h3>
            ${mark('estagio', x.stage)}
          </div>
          <p class="sub">${x.summary}</p>
          ${facts([['Família', x.family], ['Versão', x.version], ['Origem', (ORIGIN[x.origin] ?? ['Não informada'])[0]], x.path ? ['Arquivo', html`<code>${x.path}</code>`] : null])}
          <div class="form-f">
            ${x.runnable ? html`<a class="btn primary" href="#/backtesting?estrategia=${x.base ?? x.id}${x.origin === 'local' ? `&rascunho=${x.id}` : ''}">${icon('play')}<span>Testar no Backtesting</span></a>` : html`<button type="button" class="btn" disabled title="Esta estratégia ainda não tem código executável">${icon('ban')}<span>Backtest indisponível: sem código</span></button>`}${
              x.origin === 'local'
                ? html`<a class="btn" href="#/estrategias/nova?rascunho=${x.id}">${icon('edit')}<span>Editar</span></a
                    >${btn('Excluir', { kind: 'danger', act: 'del', ic: 'trash' })}`
                : html`<a class="btn" href="#/estrategias/nova?base=${x.id}"
                    >${icon('copy')}<span>Criar variação</span></a
                  >`
            }${btn('JSON', { kind: 'ghost', act: 'json', ic: 'download' })}
          </div>
          <div class="split">
            <section>
              <h3>Regras</h3>
              <ol class="rules">
                ${x.rules.map((r) => html`<li>${r}</li>`)}
              </ol>
            </section>
            <section>
              <h3>Indicadores</h3>
              <div class="chips gap-s">
                ${x.indicators.length ? x.indicators.map((i) => html`<span class="tag">${i}</span>`) : html`<span class="mute">Nenhum informado</span>`}
              </div>
              ${
                x.params.length
                  ? html`<h3 class="gap-t">Parâmetros</h3>
                      ${facts(
                        x.params.map((p) => [p.label, pv(p, x.values?.[p.key] ?? p.default)]),
                        'rows',
                      )}`
                  : ''
              }
            </section>
          </div>
          ${
            x.versions.length
              ? html`<section>
                  <h3>Versões</h3>
                  <ul class="hist-line gap-s">
                    ${[...x.versions].reverse().map(
                      (v) =>
                        html`<li>
                          <time>${F.date(v.date)}</time> <b>${v.version}</b> <span class="tag">${v.status}</span>
                          <p>${v.note}</p>
                        </li>`,
                    )}
                  </ul>
                </section>`
              : ''
          }
          ${
            mine.length
              ? html`<section>
                  <h3>Avaliação em histórico sintético, 4 h</h3>
                  ${table({
                    rows: mine,
                    cols: [
                      { label: 'Ativo', lead: true, get: (e) => e.asset },
                      { label: 'Retorno', num: true, get: (e) => sg(e.metrics.returnPct, F.signedPct) },
                      { label: 'Drawdown', num: true, get: (e) => F.pct(e.metrics.maxDrawdownPct) },
                      { label: 'Profit Factor', num: true, get: (e) => F.num(e.metrics.profitFactor) },
                      { label: 'Sharpe', num: true, get: (e) => F.num(e.metrics.sharpe) },
                      { label: 'Sharpe fora da amostra', num: true, get: (e) => sg(e.oosSharpe) },
                      { label: 'Operações', num: true, get: (e) => F.int(e.metrics.trades) },
                    ],
                  })}
                </section>`
              : ''
          }
        </div>`;
      },
      { signal, lines: 9 },
    );
    if (x.origin === 'local') setHTML(s('sheet').closest('.cell').querySelector('[data-prov]'), provTag('LOCAL'));
  };
  fill(
    s('list'),
    () => q('strategies.list'),
    (d) => {
      list = [...drafts.list().map(asDraft), ...d];
      return '';
    },
    {
      signal,
      lines: 7,
      after: (_, __, res) => {
        provenance = res.provenance;
        setProv(s('st'), provenance);
        sheet();
      },
    },
  ).then((r) => {
    if (r && r.status !== STATUS.READY) {
      setHTML(s('st'), '');
      setHTML(s('sheet'), '');
    }
  });
  on(
    body,
    'click',
    '[data-id]',
    (e, a) => {
      e.preventDefault();
      current = a.dataset.id;
      sheet().then(() => {
        if (window.innerWidth < 1000) s('sheet').closest('.cell').scrollIntoView({ block: 'start' });
      });
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-act="del"]',
    async () => {
      const x = list.find((y) => y.id === current);
      if (
        !(await confirmDialog({
          title: 'Excluir rascunho',
          text: `“${x.name}” será removido deste navegador.`,
          confirm: 'Excluir',
          danger: true,
        }))
      )
        return;
      drafts.remove(x.id);
      list = list.filter((y) => y.id !== x.id);
      current = list[0]?.id;
      toast('Rascunho excluído.');
      sheet();
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-act="json"]',
    () => {
      const x = list.find((y) => y.id === current);
      download(
        `estrategia_${x.id}.json`,
        JSON.stringify(
          { procedencia: x.origin === 'local' ? 'LOCAL' : isDemo() ? 'DEMO' : 'BACKEND', estrategia: x },
          null,
          2,
        ),
        'application/json',
      );
      toast('Ficha exportada.');
    },
    signal,
  );
}

function mountCompare(body, { q, signal }) {
  const pick = new Set(['mm-rsi-nucleo', 'donchian', 'momentum-ts']);
  let sets = [];
  let list = [];
  let chart = null;
  let provenance = null;
  setHTML(
    body,
    deck(
      cell({
        title: 'Curvas comparadas',
        slot: 'c',
        note: 'Versão vigente de cada estratégia, média de BTC, ETH e XRP em barras de 4 h, com taxa e slippage.',
      }),
      cell({ title: 'Métricas lado a lado', slot: 't', flush: true }),
    ),
  );
  const s = (n) => $(`[data-slot="${n}"]`, body);
  const vig = (x) => x.versions.find((v) => v.status === 'vigente') ?? x.versions.at(-1);
  const draw = () => {
    const sel = sets.filter((x) => pick.has(x.id));
    chart?.destroy();
    const host = $('[data-c]', body);
    if (!host) return;
    host.replaceChildren();
    chart = new LineChart(host, {
      signal,
      height: (w) => (w < 560 ? 250 : 320),
      label: 'Curvas de patrimônio por estratégia',
      watermark: isDemo() ? 'HISTÓRICO SINTÉTICO, DEMO' : provenance.label,
      baseline: { v: 1000 },
      series: sel.map((x, i) => ({ name: x.name, color: `s${i + 1}`, points: vig(x).equity })),
    });
    const best = (f, max = true) => Math[max ? 'max' : 'min'](...sel.map(f).filter((v) => v !== null));
    const row = (name, f, fmt, max = true) => ({
      name,
      cells: sel.map((x) => ({ v: fmt(f(vig(x))), top: sel.length > 1 && f(vig(x)) === best((y) => f(vig(y)), max) })),
    });
    setHTML(
      s('t'),
      table({
        stack: false,
        rows: [
          row('Retorno', (v) => v.ret, F.signedPct),
          row('Pior drawdown', (v) => v.dd, F.pct),
          row('Sharpe na amostra', (v) => v.sharpeIn, F.num),
          row('Sharpe fora da amostra', (v) => v.sharpeOut, F.num),
          row('Profit Factor', (v) => v.pf, F.num),
          { name: 'Operações', cells: sel.map((x) => ({ v: F.int(vig(x).trades) })) },
          {
            name: 'Etapa',
            cells: sel.map((x) => ({ v: label('estagio', list.find((y) => y.id === x.id)?.stage).label })),
          },
        ],
        cols: [
          { label: 'Métrica', lead: true, get: (r) => r.name },
          ...sel.map((x, i) => ({
            label: x.name,
            num: true,
            get: (r) => (r.cells[i].top ? html`<b class="t-accent">${r.cells[i].v}</b>` : r.cells[i].v),
          })),
        ],
      }),
    );
  };
  fill(
    s('c'),
    () => all(q('learning.versions'), q('strategies.list')),
    ([v, l]) => {
      sets = v;
      list = l;
      return html`<div class="chips">
          ${v.map((x) => html`<button type="button" class="chip" data-p="${x.id}" aria-pressed="${pick.has(x.id) ? 'true' : 'false'}">${x.name}</button>`)}
        </div>
        <div class="gap-t" data-c></div>
        <p class="cap">
          Melhor retorno passado não indica resultado futuro. Compare também o Sharpe fora da amostra e a quantidade de
          operações.
        </p>`;
    },
    {
      signal,
      lines: 9,
      after: (_, __, res) => {
        provenance = res.provenance;
        setProv(s('t'), provenance);
        draw();
      },
    },
  );
  on(
    body,
    'click',
    '[data-p]',
    (_, b) => {
      const id = b.dataset.p;
      if (pick.has(id)) {
        if (pick.size === 1) return toast('Mantenha pelo menos uma estratégia.', 'warn');
        pick.delete(id);
      } else {
        if (pick.size >= 4) return toast('O limite é de quatro estratégias.', 'warn');
        pick.add(id);
      }
      b.setAttribute('aria-pressed', String(pick.has(id)));
      draw();
    },
    signal,
  );
}

function mountRuns(body, { q, signal }) {
  let rows = [];
  let key = 'oosSharpe';
  setHTML(
    body,
    deck(
      cell({
        title: 'Histórico de avaliações',
        slot: 'r',
        flush: true,
        note: 'Cada estratégia executável avaliada em três ativos, com os mesmos custos.',
        actions: seg(
          'sort',
          [
            { id: 'oosSharpe', label: 'Fora da amostra' },
            { id: 'ret', label: 'Retorno' },
            { id: 'dd', label: 'Drawdown' },
          ],
          key,
          'Ordenar por',
        ),
      }),
    ),
  );
  const val = {
    oosSharpe: (x) => x.oosSharpe ?? -99,
    ret: (x) => x.metrics.returnPct,
    dd: (x) => x.metrics.maxDrawdownPct,
  };
  const paint = () =>
    setHTML(
      $('[data-slot="r"]', body),
      table({
        rows: [...rows].sort((a, b) => val[key](b) - val[key](a)),
        cols: [
          {
            label: 'Estratégia',
            lead: true,
            get: (x) =>
              html`<a class="link" href="#/estrategias?id=${x.strategyId}">${x.strategy}</a
                ><small>${x.version}</small>`,
          },
          { label: 'Ativo', get: (x) => `${x.asset}, ${x.interval}` },
          { label: 'Retorno', num: true, get: (x) => sg(x.metrics.returnPct, F.signedPct) },
          { label: 'Drawdown', num: true, get: (x) => F.pct(x.metrics.maxDrawdownPct) },
          { label: 'Sharpe', num: true, get: (x) => F.num(x.metrics.sharpe) },
          { label: 'Fora da amostra', num: true, get: (x) => sg(x.oosSharpe) },
          { label: 'Acerto', num: true, get: (x) => F.pct(x.metrics.winRate, 1) },
          { label: 'Profit Factor', num: true, get: (x) => F.num(x.metrics.profitFactor) },
          { label: 'Operações', num: true, get: (x) => F.int(x.metrics.trades) },
        ],
      }),
    );
  fill(
    $('[data-slot="r"]', body),
    () => q('strategies.experiments'),
    (d) => {
      rows = d;
      return '';
    },
    { signal, lines: 9, after: paint },
  );
  on(
    body,
    'click',
    '[data-seg="sort"]',
    (_, b) => {
      key = b.dataset.v;
      pressSeg(body, 'sort', key);
      if (rows.length) paint();
    },
    signal,
  );
}

async function mountNew(body, { q, signal, qs }) {
  setHTML(body, html`<div class="pad-x">${skeleton(9)}</div>`);
  const r = await q('strategies.list');
  if (!r) return;
  const lib = r.status === STATUS.READY ? r.data : [];
  const edit = drafts.get(qs.rascunho);
  const start = edit?.base ?? qs.base ?? '';
  let baseId = lib.some((x) => x.id === start) ? start : '';
  setHTML(
    body,
    deck(
      cell({
        title: edit ? 'Editar rascunho' : 'Cadastrar estratégia',
        prov: false,
        note: 'O rascunho fica só neste navegador. Ele não é enviado ao núcleo e não altera nenhuma estratégia em uso.',
        body: html`<form class="form form-w" novalidate>
          ${field({ label: 'Nome', name: 'name', input: html`<div class="inp"><input id="f-name" name="name" maxlength="80" value="${edit?.name ?? ''}" autocomplete="off" /></div>` })}
          <div class="grid2">
            ${field({ label: 'Família', name: 'family', input: select({ name: 'family', options: ['Tendência', 'Reversão', 'Volatilidade', 'Valor relativo', 'Outra'].map((x) => ({ id: x, label: x })), value: edit?.family ?? 'Tendência' }) })}
            ${field({ label: 'Regra base', name: 'base', hint: 'Com uma regra base, o rascunho pode ser testado no Backtesting.', input: select({ name: 'base', options: [{ id: '', label: 'Nenhuma, só descrição' }, ...lib.filter((x) => x.runnable).map((x) => ({ id: x.id, label: x.name }))], value: baseId }) })}
          </div>
          ${field({ label: 'Resumo', name: 'summary', input: html`<textarea id="f-summary" name="summary" class="area" rows="2" maxlength="400">${edit?.summary ?? ''}</textarea>` })}
          ${field({ label: 'Regras, uma por linha', name: 'rules', hint: 'Escreva entrada, saída e stop. Regra que não dá para testar não é regra.', input: html`<textarea id="f-rules" name="rules" class="area" rows="4" maxlength="2000">${(edit?.rules ?? []).join('\n')}</textarea>` })}
          ${field({ label: 'Indicadores, separados por vírgula', name: 'indicators', input: html`<div class="inp"><input id="f-indicators" name="indicators" maxlength="200" value="${(edit?.indicators ?? []).join(', ')}" /></div>` })}
          <fieldset class="plain" data-params></fieldset>
          <p class="form-e" role="alert" data-err></p>
          <div class="form-f">
            ${btn(edit ? 'Salvar alterações' : 'Salvar rascunho', { kind: 'primary', type: 'submit' })}<a
              class="btn ghost"
              href="#/estrategias"
              >Cancelar</a
            >
          </div>
        </form>`,
      }),
    ),
  );
  const form = $('form', body);
  const box = $('[data-params]', body);
  const paramsUI = (fillText) => {
    const b = lib.find((x) => x.id === baseId);
    setHTML(
      box,
      b?.params.length
        ? html`<legend class="lbl">Parâmetros de ${b.name}</legend>
            <div class="grid2 gap-s">${paramFields(b.params, edit?.base === baseId ? edit.values : {})}</div>`
        : '',
    );
    if (fillText && b) {
      if (!form.rules.value.trim()) form.rules.value = b.rules.join('\n');
      if (!form.indicators.value.trim()) form.indicators.value = b.indicators.join(', ');
      if (!form.summary.value.trim()) form.summary.value = `Variação de ${b.name}.`;
      if ([...form.family.options].some((o) => o.value === b.family)) form.family.value = b.family;
    }
  };
  paramsUI(!edit && !!baseId);
  form.base.addEventListener(
    'change',
    () => {
      baseId = form.base.value;
      paramsUI(true);
    },
    { signal },
  );
  on(
    body,
    'submit',
    'form',
    (e) => {
      e.preventDefault();
      const err = $('[data-err]', body);
      const name = form.name.value.trim();
      const rules = form.rules.value
        .split('\n')
        .map((x) => x.trim())
        .filter(Boolean);
      const b = lib.find((x) => x.id === baseId);
      const { values, error } = readParams(form, b?.params ?? []);
      const m =
        name.length < 3
          ? 'Dê um nome com pelo menos 3 letras.'
          : !rules.length
            ? 'Descreva pelo menos uma regra.'
            : error;
      err.textContent = m ?? '';
      if (m) return;
      const d = {
        id: edit?.id ?? `rascunho-${Date.now().toString(36)}`,
        name,
        family: form.family.value,
        base: baseId || null,
        summary: form.summary.value.trim() || 'Sem resumo.',
        rules,
        indicators: form.indicators.value
          .split(',')
          .map((x) => x.trim())
          .filter(Boolean),
        params: b?.params ?? [],
        values,
        updatedAt: Date.now(),
      };
      if (!drafts.put(d)) {
        err.textContent = 'O navegador não permitiu gravar. Verifique se o armazenamento local está ativo.';
        return;
      }
      toast('Rascunho salvo neste navegador.');
      go('estrategias', { id: d.id });
    },
    signal,
  );
}

export const paramFields = (params, values = {}) =>
  params.map((p) =>
    field({
      label: p.label,
      name: `p-${p.key}`,
      hint: `De ${F.num(p.min, p.step < 1 ? 1 : 0)} a ${F.num(p.max, p.step < 1 ? 1 : 0)}`,
      input: html`<div class="inp">
        <input
          id="f-p-${p.key}"
          name="p-${p.key}"
          type="number"
          inputmode="decimal"
          min="${p.min}"
          max="${p.max}"
          step="${p.step}"
          value="${values[p.key] ?? p.default}"
        />${p.unit ? html`<span>${p.unit}</span>` : ''}
      </div>`,
    }),
  );

export function readParams(form, params) {
  const values = {};
  let error = null;
  for (const p of params) {
    const raw = form[`p-${p.key}`]?.value;
    const v = Number(raw);
    if (raw === '' || !Number.isFinite(v) || v < p.min || v > p.max)
      error ??= `${p.label}: use um valor de ${F.num(p.min, p.step < 1 ? 1 : 0)} a ${F.num(p.max, p.step < 1 ? 1 : 0)}.`;
    values[p.key] = v;
  }
  if (!error && values.fast !== undefined && values.fast >= values.slow)
    error = 'A média curta precisa ser menor que a média longa.';
  return { values, error };
}

export default {
  async mount(root, { params, query: qs, signal }) {
    const tab = TABS.some((t) => t.id === params[0]) ? params[0] : '';
    root.innerHTML = String(
      html`${pageHead({ title: 'Strategy Lab', lead: 'Regras, parâmetros, versões e evidência de cada estratégia.', actions: tab === 'nova' ? '' : html`<a class="btn" href="#/estrategias/nova">${icon('plus')}<span>Cadastrar estratégia</span></a>` })}${tabs('estrategias', TABS, tab)}
        <div data-body></div>`,
    );
    await { '': mountLibrary, comparar: mountCompare, experimentos: mountRuns, nova: mountNew }[tab](
      $('[data-body]', root),
      { q: (id, p) => query(id, p, { signal }), signal, qs },
    );
  },
};
