import { html, setHTML, icon, on, $, download, toCSV } from '../assets/js/lib/dom.js';
import {
  cell,
  deck,
  pageHead,
  tabs,
  seg,
  pressSeg,
  facts,
  table,
  btn,
  mark,
  markText,
  field,
  numberInput,
  select,
  linkTo,
  limitBar,
} from '../components/ui.js';
import { fill, all } from '../components/states.js';
import { toast } from '../components/overlay.js';
import { gateSummary, gateLimits } from '../components/gate.js';
import { riskDetail } from '../components/records.js';
import { LineChart } from '../components/charts/line-chart.js';
import { query, isDemo } from '../services/data-service.js';
import { STATUS } from '../services/resource.js';
import { label } from '../adapters/labels.js';
import { alertsOf } from './dashboard.js';
import * as F from '../assets/js/lib/format.js';

const TABS = [
  { id: '', label: 'Limites e gate' },
  { id: 'posicoes', label: 'Posições e stops' },
  { id: 'auditoria', label: 'Auditoria' },
  { id: 'calculadora', label: 'Calculadora' },
];
const orEmpty = (p) => p.then((r) => (r?.status === STATUS.EMPTY ? { ...r, status: STATUS.READY, data: [] } : r));

function mountGate(body, { q, signal }) {
  setHTML(
    body,
    deck(
      cell({ title: 'Risk Gate', span: 7, slot: 'gate' }),
      cell({ title: 'Consumo dos limites', span: 5, slot: 'use' }),
      cell({
        title: 'Limites vigentes',
        span: 7,
        slot: 'lim',
        flush: true,
        note: 'Somente leitura. Mudar um limite exige alterar config/settings.py no núcleo, com revisão. Esta interface não tem contrato nem botão para isso.',
      }),
      cell({ title: 'Alertas de risco', span: 5, slot: 'al' }),
      cell({ title: 'Perdas e ganhos', span: 5, slot: 'pl' }),
      cell({ title: 'Exposição ao longo do tempo', span: 7, slot: 'ex' }),
      cell({
        title: 'Últimos bloqueios',
        slot: 'bl',
        flush: true,
        actions: linkTo('risco/auditoria', 'Auditoria completa'),
      }),
    ),
  );
  const s = (n) => $(`[data-slot="${n}"]`, body);
  const o = { signal };
  fill(
    s('gate'),
    () => q('risk.state'),
    (r) =>
      html`${gateSummary(r)}
        <p class="decl">
          <b>Execução real desativada.</b> Não existe caminho desta interface para liberar o gate ou ignorar um
          bloqueio.
        </p>`,
    o,
  );
  fill(
    s('use'),
    () => all(q('risk.state'), orEmpty(q('account.positions', { status: 'OPEN' }))),
    ([r, pos]) =>
      html`${gateLimits(r)}${pos.length ? html`<div class="lims gap-t">${pos.map((p) => limitBar({ name: `Risco até o stop, ${p.asset}`, used: p.riskToStop ?? 0, limit: r.tradeRisk, usedText: p.riskToStop === null ? 'sem stop' : F.num(p.riskToStop), limitText: `${F.num(r.tradeRisk)} USDT`, note: 'Sem custos', calm: true }))}</div>` : ''}`,
    o,
  );
  fill(
    s('lim'),
    () => all(q('risk.limits'), q('risk.state')),
    ([l, r]) =>
      table({
        rows: [
          [
            'Perda diária máxima',
            F.pct(l.dailyLossPct, 1),
            `${F.num(r.dailyLimit)} USDT`,
            'Bloqueia novas entradas até o próximo dia UTC',
          ],
          [
            'Risco por operação',
            F.pct(l.tradeRiskPct, 1),
            `${F.num(r.tradeRisk)} USDT`,
            'Reduz a quantidade para caber no limite',
          ],
          [
            'Exposição total máxima',
            F.pct(l.exposurePct, 0),
            `${F.num(r.exposureLimit)} USDT`,
            'Bloqueia novas entradas até liberar exposição',
          ],
          [
            'Stop inicial',
            `${F.num(l.atrMultiplier, 1)} × ATR(${l.atrPeriod})`,
            '–',
            'Sem stop válido, o risco não é avaliado e nada abre',
          ],
        ],
        cols: [
          { label: 'Limite', lead: true, get: (x) => x[0] },
          { label: 'Regra', num: true, get: (x) => x[1] },
          { label: 'Nesta conta', num: true, get: (x) => x[2] },
          { label: 'O que acontece', full: true, get: (x) => x[3] },
        ],
      }),
    o,
  );
  fill(
    s('al'),
    () =>
      all(
        q('risk.state'),
        orEmpty(q('account.positions', { status: 'OPEN' })),
        orEmpty(q('decisions.list', { limit: 60 })),
      ),
    ([r, p, d]) => {
      const l = alertsOf(r, p, d);
      return l.length
        ? html`<ul class="alerts">
            ${l.map(
              (a) =>
                html`<li>
                  ${markText(a.title, a.tone)}
                  <p>${a.text}</p>
                </li>`,
            )}
          </ul>`
        : html`<p class="mk t-pos">Nenhum alerta ativo.</p>`;
    },
    o,
  );
  fill(
    s('pl'),
    () => all(q('account.summary'), q('risk.state')),
    ([a, r]) =>
      facts([
        ['Realizado hoje', F.signed(r.dailyPnl), F.tone(r.dailyPnl)],
        ['Perda do dia', F.num(r.dailyLoss), r.dailyLoss > 0 ? 'neg' : ''],
        ['Realizado total', F.signed(a.realized), F.tone(a.realized)],
        ['Não realizado', F.signed(a.unrealized), F.tone(a.unrealized)],
        ['Drawdown atual', F.pct(-a.drawdownPct)],
        ['Pior drawdown', F.pct(-a.maxDrawdownPct)],
      ]),
    o,
  );
  let chart = null;
  fill(
    s('ex'),
    () => all(q('account.equity'), q('risk.state')),
    () => html`<div data-c></div>`,
    {
      signal,
      after: (el, [e, r]) => {
        chart?.destroy();
        chart = new LineChart($('[data-c]', el), {
          signal,
          height: 200,
          label: 'Exposição da conta simulada',
          watermark: isDemo() ? 'SIMULAÇÃO, DEMO' : 'SIMULAÇÃO',
          baseline: { v: r.exposureLimit },
          series: [
            { name: 'Exposição', color: 's1', area: true, points: e.map((p) => ({ t: p.t, v: p.exposure })) },
            {
              name: 'Teto',
              color: 'neg',
              dash: true,
              points: [e[0], e.at(-1)].map((p) => ({ t: p.t, v: r.exposureLimit })),
            },
          ],
        });
      },
    },
  );
  let blocks = [];
  fill(
    s('bl'),
    () => q('risk.decisions', { limit: 400 }),
    (l) => {
      blocks = l.filter((d) => d.risk.status === 'BLOQUEADO').slice(0, 6);
      return auditTable(blocks);
    },
    o,
  );
  on(
    s('bl'),
    'click',
    '[data-row]',
    (_, tr) => {
      const d = blocks.find((x) => String(x.id) === tr.dataset.row);
      if (d) riskDetail(d);
    },
    signal,
  );
}

const auditTable = (rows) =>
  table({
    rows,
    empty: 'Nenhum registro neste filtro.',
    rowAttrs: (d) => ({ 'data-row': d.id }),
    cols: [
      {
        label: 'Ativo',
        lead: true,
        get: (d) => html`<button type="button" class="btn-t">${d.asset}</button> <small>Decisão ${d.id}</small>`,
      },
      { label: 'Data', get: (d) => F.dateTime(d.at) },
      { label: 'Lado', get: (d) => mark('lado', d.side) },
      { label: 'Parecer', get: (d) => mark('risco', d.risk.status) },
      { label: 'Motivo', get: (d) => (d.risk.reason ? label('motivo', d.risk.reason).label : '–') },
      { label: 'Exposição no momento', num: true, get: (d) => F.num(d.risk.exposure) },
      { label: 'Desfecho', get: (d) => label('simulacao', d.simulation).label },
    ],
  });

function mountPositions(body, { q, signal }) {
  let closed = [];
  let n = 15;
  setHTML(
    body,
    deck(
      cell({ title: 'Posições simuladas abertas', slot: 'open', flush: true }),
      cell({
        title: 'Posições encerradas',
        slot: 'closed',
        flush: true,
        actions: btn('CSV', { kind: 'small', ic: 'download', act: 'csv' }),
      }),
    ),
  );
  const pnl = (v) => html`<span class="t-${F.tone(v) || 'mute'}">${F.signed(v)}</span>`;
  fill(
    $('[data-slot="open"]', body),
    () => orEmpty(q('account.positions', { status: 'OPEN' })),
    (l) =>
      table({
        rows: l,
        empty: 'Nenhuma posição simulada aberta.',
        cols: [
          {
            label: 'Ativo',
            lead: true,
            get: (p) =>
              html`${p.asset}
                <small>Posição ${p.id}${p.notional < 0.01 ? ', residual: menos de 0,01 de exposição' : ''}</small>`,
          },
          { label: 'Lado', get: (p) => mark('lado', p.side) },
          { label: 'Aberta em', get: (p) => F.dateTime(p.openedAt) },
          { label: 'Entrada', num: true, get: (p) => F.price(p.entry) },
          { label: 'Preço atual', num: true, get: (p) => F.price(p.mark) },
          {
            label: 'Stop',
            num: true,
            get: (p) =>
              html`${F.price(p.stop)}<small
                  >${p.stopDistancePct === null ? '' : `a ${F.pct(p.stopDistancePct)}`}</small
                >`,
          },
          { label: 'Exposição', num: true, get: (p) => F.num(p.notional) },
          { label: 'Risco até o stop', num: true, get: (p) => F.num(p.riskToStop) },
          { label: 'Resultado aberto', num: true, get: (p) => pnl(p.unrealized) },
        ],
      }),
    { signal },
  );
  const paint = () =>
    html`${table({
      rows: closed.slice(0, n),
      empty: 'Nenhuma posição encerrada.',
      cols: [
        {
          label: 'Ativo',
          lead: true,
          get: (p) =>
            html`${p.asset}
              <small>Posição ${p.id}${p.notional < 0.01 ? ', residual: menos de 0,01 de exposição' : ''}</small>`,
        },
        { label: 'Lado', get: (p) => mark('lado', p.side) },
        { label: 'Abertura', get: (p) => F.dateTime(p.openedAt) },
        { label: 'Encerramento', get: (p) => F.dateTime(p.closedAt) },
        { label: 'Entrada', num: true, get: (p) => F.price(p.entry) },
        { label: 'Saída', num: true, get: (p) => F.price(p.exit) },
        {
          label: 'Motivo',
          get: (p) => ({ STOP: 'Stop', REGIME: 'Mudança de regime' })[p.closeReason] ?? 'Não informado',
        },
        { label: 'Resultado', num: true, get: (p) => pnl(p.netPnl) },
      ],
    })}${n < closed.length ? html`<p class="none">Mostrando ${n} de ${closed.length}. ${btn('Mostrar mais', { kind: 'small', act: 'more' })}</p>` : ''}`;
  const el = $('[data-slot="closed"]', body);
  fill(
    el,
    () => orEmpty(q('account.positions', { status: 'CLOSED' })),
    (l) => {
      closed = l;
      return paint();
    },
    { signal, lines: 8 },
  );
  on(
    body,
    'click',
    '[data-act="more"]',
    () => {
      n += 50;
      setHTML(el, paint());
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-act="csv"]',
    () => {
      if (!closed.length) return toast('Não há posições para exportar.', 'warn');
      const p = isDemo() ? 'SIMULACAO_DEMO' : 'SIMULACAO';
      download(
        'invest-ai_posicoes_simuladas.csv',
        toCSV(
          closed.map((x) => ({
            procedencia: p,
            id: x.id,
            ativo: x.asset,
            lado: x.side,
            abertura_utc: new Date(x.openedAt).toISOString(),
            encerramento_utc: new Date(x.closedAt).toISOString(),
            quantidade: x.quantity,
            entrada: x.entry,
            saida: x.exit,
            resultado_liquido: x.netPnl,
          })),
        ),
        'text/csv',
      );
      toast('Posições exportadas.');
    },
    signal,
  );
}

function mountAudit(body, { q, signal }) {
  let list = [];
  let f = 'todos';
  let n = 40;
  setHTML(
    body,
    deck(
      cell({ title: 'Resumo da auditoria', slot: 'sum' }),
      cell({
        title: 'Autorizações e bloqueios',
        slot: 'aud',
        flush: true,
        note: 'Toda entrada com direção passa por aqui antes de existir. Abra uma linha para ver a conta feita.',
        actions: html`${seg(
          'f',
          [
            { id: 'todos', label: 'Todos' },
            { id: 'ok', label: 'Aprovados' },
            { id: 'bl', label: 'Bloqueados' },
            { id: 'rec', label: 'Recusados na abertura' },
          ],
          f,
          'Parecer',
        )}${btn('CSV', { kind: 'small', ic: 'download', act: 'csv' })}`,
      }),
    ),
  );
  const el = $('[data-slot="aud"]', body);
  const test = {
    todos: () => true,
    ok: (d) => d.risk.status !== 'BLOQUEADO',
    bl: (d) => d.risk.status === 'BLOQUEADO',
    rec: (d) => d.simulation === 'BLOQUEADA_NA_ABERTURA',
  };
  const rows = () => list.filter(test[f]);
  const paint = () => {
    const l = rows();
    setHTML(
      el,
      html`${auditTable(l.slice(0, n))}${n < l.length ? html`<p class="none">Mostrando ${n} de ${l.length}. ${btn('Mostrar mais', { kind: 'small', act: 'more' })}</p>` : ''}`,
    );
  };
  fill(
    el,
    () => q('risk.decisions', { limit: 2000 }),
    (d) => {
      list = d;
      return '';
    },
    { signal, lines: 10, after: paint },
  ).then((r) => {
    fill(
      $('[data-slot="sum"]', body),
      async () => r,
      () => {
        const c = (k) => list.filter(test[k]).length;
        const why = {};
        for (const d of list.filter(test.bl)) why[d.risk.reason] = (why[d.risk.reason] ?? 0) + 1;
        return html`${facts([['Avaliações', F.int(list.length)], ['Aprovadas', F.int(c('ok')), 'pos'], ['Bloqueadas pelo gate', F.int(c('bl')), 'neg'], ['Recusadas na abertura', F.int(c('rec')), c('rec') ? 'warn' : ''], ...Object.entries(why).map(([k, v]) => [label('motivo', k).label, F.int(v)])])}${c('rec') ? html`<p class="cap">Recusada na abertura: o Risk Manager aprovou, mas o Simulation Engine conferiu de novo o teto de exposição e recusou. É uma segunda trava, e falha para o lado seguro.</p>` : ''}`;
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
      n = 40;
      pressSeg(body, 'f', f);
      if (list.length) paint();
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-act="more"]',
    () => {
      n += 80;
      paint();
    },
    signal,
  );
  on(
    el,
    'click',
    '[data-row]',
    (_, tr) => {
      const d = list.find((x) => String(x.id) === tr.dataset.row);
      if (d) riskDetail(d);
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-act="csv"]',
    () => {
      if (!list.length) return toast('Não há registros para exportar.', 'warn');
      download(
        'invest-ai_auditoria_risco.csv',
        toCSV(
          rows().map((d) => ({
            procedencia: isDemo() ? 'DEMO' : 'BACKEND',
            decisao: d.id,
            data_utc: new Date(d.at).toISOString(),
            ativo: d.asset,
            lado: d.side,
            parecer: d.risk.status,
            motivo: d.risk.reason ?? '',
            exposicao: d.risk.exposure,
            limite_exposicao: d.risk.exposureLimit,
            perda_do_dia: d.risk.dailyLoss,
            desfecho: d.simulation ?? '',
          })),
        ),
        'text/csv',
      );
      toast('Auditoria exportada.');
    },
    signal,
  );
}

function mountCalc(body, { q, signal }) {
  setHTML(
    body,
    deck(
      cell({
        title: 'Dimensionamento de posição',
        span: 5,
        prov: false,
        note: 'Consulta sem efeito: calcula o parecer do Risk Manager, não abre posição e não grava nada.',
        body: html`<form class="form" novalidate>
          <div class="grid2">
            ${field({ label: 'Ativo de referência', name: 'asset', input: select({ name: 'asset', options: ['BTCUSDT', 'ETHUSDT', 'XRPUSDT'].map((x) => ({ id: x, label: x })), value: 'BTCUSDT' }) })}${field(
              {
                label: 'Lado',
                name: 'side',
                input: select({
                  name: 'side',
                  options: [
                    { id: 'LONG', label: 'Comprado' },
                    { id: 'SHORT', label: 'Vendido' },
                  ],
                  value: 'LONG',
                }),
              },
            )}
          </div>
          <div class="grid2">
            ${field({ label: 'Preço de entrada', name: 'entry', input: numberInput({ name: 'entry', min: 0, value: '' }) })}${field({ label: 'Preço do stop', name: 'stop', input: numberInput({ name: 'stop', min: 0, value: '' }) })}
          </div>
          <p class="form-e" role="alert" data-err></p>
          <div class="form-f">${btn('Calcular', { kind: 'primary', type: 'submit' })}</div>
        </form>`,
      }),
      cell({
        title: 'Parecer',
        span: 7,
        slot: 'res',
        body: html`<p class="none">Informe entrada e stop para ver o cálculo.</p>`,
      }),
    ),
  );
  const form = $('form', body);
  const err = $('[data-err]', body);
  const seed = async () => {
    const r = await q('analysis.latest');
    if (r?.status !== STATUS.READY) return;
    const x = r.data.results.find((y) => y.asset === form.asset.value);
    if (!x) return;
    const d = F.priceDigits(x.price);
    form.entry.value = x.price.toFixed(d);
    form.stop.value = (x.price + (form.side.value === 'LONG' ? -2 : 2) * x.atr).toFixed(d);
  };
  seed();
  form.asset.addEventListener('change', seed, { signal });
  form.side.addEventListener('change', seed, { signal });
  on(
    body,
    'submit',
    'form',
    (e) => {
      e.preventDefault();
      const entry = Number(form.entry.value);
      const stop = Number(form.stop.value);
      const side = form.side.value;
      const m = !(entry > 0)
        ? 'Informe um preço de entrada maior que zero.'
        : !(stop > 0)
          ? 'Informe um preço de stop maior que zero.'
          : side === 'LONG' && stop >= entry
            ? 'Em uma posição comprada, o stop precisa ficar abaixo da entrada.'
            : side === 'SHORT' && stop <= entry
              ? 'Em uma posição vendida, o stop precisa ficar acima da entrada.'
              : '';
      err.textContent = m;
      if (m) return;
      fill(
        $('[data-slot="res"]', body),
        () => q('risk.evaluate', { asset: form.asset.value, side, entry, stop }),
        (r) =>
          html`<div class="stack-v">
            <div class="gate ${r.status === 'BLOQUEADO' ? 'blocked' : ''}">
              <div class="gate-s">
                ${icon(r.status === 'BLOQUEADO' ? 'stop' : 'check')}
                <div>
                  <strong>${label('risco', r.status).label}</strong
                  >${r.reason ? html`<p>${label('motivo', r.reason).label}. ${label('motivo', r.reason).help}</p>` : html`<p>Quantidade que respeita os três limites ao mesmo tempo.</p>`}
                </div>
              </div>
            </div>
            ${facts([r.quantity ? ['Quantidade', F.qty(r.quantity)] : null, r.notional ? ['Exposição', `${F.num(r.notional)} USDT`] : null, r.potentialLoss ? ['Perda potencial', `${F.num(r.potentialLoss)} USDT`, '', 'Inclui taxa e slippage estimados'] : null, r.lossPerUnit ? ['Perda por unidade', F.price(r.lossPerUnit)] : null, ['Risco permitido', `${F.num(r.riskLimit)} USDT`], ['Exposição restante', `${F.num(r.exposureRemaining)} USDT`], ['Perda diária restante', `${F.num(r.dailyRemaining)} USDT`], ['Saldo disponível', `${F.num(r.cash)} USDT`]])}
          </div>`,
        { signal },
      );
    },
    signal,
  );
}

export default {
  mount(root, { params, signal }) {
    const tab = TABS.some((t) => t.id === params[0]) ? params[0] : '';
    root.innerHTML = String(
      html`${pageHead({ title: 'Risk Management', lead: 'Limites, bloqueios e a conta por trás de cada parecer. Tudo aqui é somente leitura.' })}${tabs('risco', TABS, tab)}
        <div data-body></div>`,
    );
    ({ '': mountGate, posicoes: mountPositions, auditoria: mountAudit, calculadora: mountCalc })[tab](
      $('[data-body]', root),
      { q: (id, p) => query(id, p, { signal }), signal },
    );
  },
};
