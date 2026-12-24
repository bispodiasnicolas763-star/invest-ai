import { html, icon } from '../assets/js/lib/dom.js';
import { label } from '../adapters/labels.js';
import { limitBar } from './ui.js';
import * as F from '../assets/js/lib/format.js';

/** Risk Gate: o fluxo passa ou para no portão. A saída para execução real está sempre cortada. */
export function gateGraphic(s) {
  const b = s.blocked;
  return html`<svg
    class="gate-g ${b ? 'is-blocked' : 'is-open'}"
    viewBox="0 0 400 104"
    role="img"
    aria-label="${b ? 'Fluxo interrompido no Risk Gate' : 'Fluxo liberado até a conta simulada'}"
  >
    <line class="flow" x1="0" y1="44" x2="${b ? 146 : 288}" y2="44" />
    ${b ? '' : html`<path class="tip" d="M280 38l9 6-9 6" />`}
    <g class="post">
      <rect x="150" y="8" width="7" height="72" />
      <rect x="197" y="8" width="7" height="72" />
    </g>
    ${b ? html`<g class="bars">${[0, 1, 2, 3].map((i) => html`<rect x="157" y="${15 + i * 16}" width="40" height="8" />`)}</g>` : ''}
    <line class="cut" x1="${b ? 208 : 296}" y1="44" x2="${b ? 288 : 296}" y2="44" />
    <circle class="dest ${b ? 'off' : ''}" cx="300" cy="44" r="7" />
    <line class="cut" x1="312" y1="44" x2="346" y2="44" />
    <path class="x" d="M352 37l14 14M366 37l-14 14" />
    <text x="0" y="96">Decisão</text>
    <text x="177" y="96" text-anchor="middle">Risk Gate</text>
    <text x="286" y="96" text-anchor="middle">Simulação</text>
    <text x="400" y="96" text-anchor="end">Real</text>
  </svg>`;
}

export function gateSummary(s) {
  const r = s.reason ? label('motivo', s.reason) : null;
  return html`<div class="gate ${s.blocked ? 'blocked' : 'open'}" data-gate="${s.blocked ? 'blocked' : 'open'}">
    <div class="gate-s">
      ${icon(s.blocked ? 'stop' : 'check')}
      <div>
        <strong>${s.blocked ? 'Bloqueado' : 'Liberado para simulação'}</strong>
        <p>${r ? r.label : 'Limites com folga. Cada entrada ainda é avaliada uma a uma.'}</p>
      </div>
    </div>
    ${gateGraphic(s)}${r?.help ? html`<p class="gate-h">${r.help}</p>` : ''}
  </div>`;
}

export const gateLimits = (s) =>
  html`<div class="lims">
    ${limitBar({ name: 'Perda diária', used: s.dailyLoss, limit: s.dailyLimit, usedText: F.num(s.dailyLoss), limitText: `${F.num(s.dailyLimit)} USDT`, note: 'Zera às 00:00 UTC' })}
    ${limitBar({ name: 'Exposição', used: s.exposure, limit: s.exposureLimit, usedText: F.num(s.exposure), limitText: `${F.num(s.exposureLimit)} USDT` })}
  </div>`;
