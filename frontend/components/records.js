/** Blocos de registro usados em mais de uma área: resposta analítica e detalhe de decisão. */
import { html, icon } from '../assets/js/lib/dom.js';
import { facts, mark, table } from './ui.js';
import { openDialog } from './overlay.js';
import { label } from '../adapters/labels.js';
import * as F from '../assets/js/lib/format.js';

export const answerBody = (a) =>
  html`<h3>${a.title}</h3>
    ${a.paragraphs.map((p) => html`<p>${p}</p>`)}${a.facts?.length ? facts(a.facts) : ''}
    ${a.refs?.length ? html`<div class="msg-m">${a.refs.map((r) => html`<a class="more" href="#/${r.to}">${r.label}${icon('chev-right')}</a>`)}</div>` : ''}`;

const riskRows = (r) => [
  ['Resultado', mark('risco', r.status)],
  r.reason ? ['Motivo', label('motivo', r.reason).label] : null,
  ['Risco permitido por operação', F.num(r.riskLimit)],
  ['Perda diária restante', F.num(r.dailyRemaining)],
  ['Exposição restante', F.num(r.exposureRemaining)],
  ['Saldo disponível', F.num(r.cash)],
  r.entry !== null ? ['Entrada estimada', F.price(r.entry)] : null,
  r.stop !== null ? ['Stop estimado', F.price(r.stop)] : null,
  r.quantity ? ['Quantidade', F.qty(r.quantity)] : null,
  r.notional ? ['Exposição da posição', F.num(r.notional)] : null,
  r.potentialLoss ? ['Perda potencial com custos', F.num(r.potentialLoss)] : null,
];

export function openDecision(d) {
  openDialog({
    title: `Decisão ${d.id}, ${d.asset}`,
    body: html`<div class="stack-v">
      ${facts([
        ['Registrada em', `${F.dateTimeFull(d.at)} ${F.tzLabel()}`],
        ['Ação', mark('acao', d.action)],
        ['Pontuação', `${d.score ?? '–'} de 90`],
        ['Situação', label('decisao', d.status).label],
      ])}
      <section>
        <h3>Justificativas registradas</h3>
        ${
          d.reasons.length
            ? html`<ul class="rules">
                ${d.reasons.map((r) => html`<li>${r}</li>`)}
              </ul>`
            : html`<p class="none">Nenhuma justificativa registrada.</p>`
        }
      </section>
      <section>
        <h3>Leitura usada</h3>
        ${facts([
          ['Preço', F.price(d.price)],
          ['Regime', d.regime ? mark('regime', d.regime) : '–'],
          ['RSI 14', F.num(d.rsi, 1)],
          ['Distância das médias', F.pct(d.spread)],
          ['Volatilidade', F.pct(d.volatility)],
          ['ATR 14', F.price(d.atr)],
          ['Stop inicial', F.price(d.stop)],
        ])}
      </section>
      <section>
        <h3>Risk Gate</h3>
        ${d.risk ? facts(riskRows(d.risk), 'rows') : html`<p class="none">${label('risco', d.riskStatus).label}.</p>`}
      </section>
      <section>
        <h3>Simulação</h3>
        <p>
          ${label('simulacao', d.simulation).label}${d.simulationError ? html`. Mensagem do simulador: “${d.simulationError}”` : ''}
        </p>
      </section>
    </div>`,
  });
}

export const riskDetail = (d) =>
  openDialog({
    title: `Auditoria da decisão ${d.id}, ${d.asset}`,
    body: html`<div class="stack-v">
      ${facts([
        ['Avaliada em', `${F.dateTimeFull(d.at)} ${F.tzLabel()}`],
        ['Lado', mark('lado', d.side)],
        ['Desfecho no simulador', label('simulacao', d.simulation).label],
      ])}${facts(riskRows(d.risk), 'rows')}${d.simulationError ? html`<p class="decl"><b>Mensagem do simulador:</b> ${d.simulationError}</p>` : ''}
    </div>`,
  });

export const decisionTable = (rows) =>
  table({
    rows,
    rowAttrs: (d) => ({ 'data-row': d.id }),
    cols: [
      {
        label: 'Ativo',
        lead: true,
        get: (d) => html`<button type="button" class="btn-t">${d.asset}</button> <small>Decisão ${d.id}</small>`,
      },
      { label: 'Data', get: (d) => F.dateTime(d.at) },
      { label: 'Ação', get: (d) => mark('acao', d.action) },
      { label: 'Pontos', num: true, get: (d) => d.score ?? '–' },
      { label: 'Regime', cls: 'hide', get: (d) => (d.regime ? label('regime', d.regime).label : '–') },
      {
        label: 'Risk Gate',
        get: (d) => (d.risk ? mark('risco', d.risk.status) : html`<span class="mute">Não consultado</span>`),
      },
      { label: 'Desfecho', get: (d) => label('simulacao', d.simulation).label },
    ],
  });
