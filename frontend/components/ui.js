import { html, setHTML, icon, attrs } from '../assets/js/lib/dom.js';
import { label } from '../adapters/labels.js';
import { provenanceOf, PROVENANCE } from '../services/resource.js';

/** Selo de procedência. Contorno tracejado = não é real; contorno contínuo = observado. */
export function provTag(p) {
  const x = typeof p === 'string' ? provenanceOf(p) : (p ?? PROVENANCE.DESCONHECIDA);
  return html`<span class="prov ${x.solid ? 'solid' : 'dashed'} t-${x.tone}" title="${x.help}">${x.label}</span>`;
}

/** Estado curto com marcador de forma, legível sem depender só da cor. */
export const mark = (kind, code) => {
  const l = label(kind, code);
  return html`<span class="mk t-${l.tone || 'plain'}" title="${l.help || ''}">${l.label}</span>`;
};
export const markText = (text, tone = 'mute') => html`<span class="mk t-${tone}">${text}</span>`;

/** Célula do painel contínuo. "slot" recebe o conteúdo carregado depois. */
export function cell({ title, span = 12, id, actions, body, slot, cls = '', flush = false, prov = true, note, order }) {
  return html`<section class="cell c${span} ${cls}" ${attrs({ id, 'data-order': order, 'aria-label': title })}>
    ${
      title || actions
        ? html`<header class="cell-h">
            <h2>${title}</h2>
            ${prov ? html`<span data-prov></span>` : ''}
            <div class="cell-a">${actions}</div>
          </header>`
        : ''
    }
    ${note ? html`<p class="cell-n">${note}</p>` : ''}
    <div class="cell-b ${flush ? 'flush' : ''}" ${attrs({ 'data-slot': slot })}>${body}</div>
  </section>`;
}

export const deck = (...cells) => html`<div class="deck">${cells}</div>`;

export const pageHead = ({ title, lead, actions }) =>
  html`<header class="ph">
    <div>
      <h1>${title}</h1>
      ${lead ? html`<p>${lead}</p>` : ''}
    </div>
    ${actions ? html`<div class="ph-a">${actions}</div>` : ''}
  </header>`;

export const tabs = (base, items, current) =>
  html`<nav class="tabs" aria-label="Seções da área">
    ${items.map(
      (t) =>
        html`<a href="#/${base}${t.id ? `/${t.id}` : ''}" ${attrs({ 'aria-current': t.id === current ? 'page' : null })}
          >${t.label}</a
        >`,
    )}
  </nav>`;

export const seg = (name, options, value, aria) =>
  html`<div class="seg" role="group" aria-label="${aria}">
    ${options.map(
      (o) =>
        html`<button
          type="button"
          data-seg="${name}"
          data-v="${o.id}"
          aria-pressed="${o.id === value ? 'true' : 'false'}"
          ${attrs({ title: o.title, disabled: o.disabled })}
        >
          ${o.label}
        </button>`,
    )}
  </div>`;

export function pressSeg(root, name, value) {
  for (const b of root.querySelectorAll(`[data-seg="${name}"]`))
    b.setAttribute('aria-pressed', String(b.dataset.v === value));
}

export const btn = (text, { kind = '', ic, act, type = 'button', ...rest } = {}) =>
  html`<button type="${type}" class="btn ${kind}" ${attrs({ 'data-act': act, ...rest })}>
    ${ic ? icon(ic) : ''}${text ? html`<span>${text}</span>` : ''}
  </button>`;

export const linkTo = (to, text, ic = 'chev-right') => html`<a class="more" href="#/${to}">${text}${icon(ic)}</a>`;

/**
 * Tabela que vira lista empilhada quando a célula é estreita.
 * cols: [{ label, get, num, lead, full, cls, hide }]
 */
export function table({ cols, rows, caption, rowAttrs, stack = true, empty = 'Nenhum registro.' }) {
  if (!rows.length) return html`<p class="none">${empty}</p>`;
  return html`<div class="tw ${stack ? '' : 'scroll'}" ${attrs({ tabindex: stack ? null : 0 })}>
    <table class="tbl ${stack ? 'stack' : ''}">
      ${
        caption
          ? html`<caption>
              ${caption}
            </caption>`
          : ''
      }
      <thead>
        <tr>
          ${cols.map((c) => html`<th scope="col" class="${c.num ? 'num' : ''}">${c.label}</th>`)}
        </tr>
      </thead>
      <tbody>
        ${rows.map(
          (r, i) =>
            html`<tr ${rowAttrs ? attrs(rowAttrs(r, i)) : ''}>
              ${cols.map(
                (c) =>
                  html`<td
                    class="${c.num ? 'num' : ''} ${c.lead ? 'lead' : ''} ${c.full ? 'full' : ''} ${c.cls ?? ''}"
                    data-l="${c.label}"
                  >
                    <span>${c.get(r, i)}</span>
                  </td>`,
              )}
            </tr>`,
        )}
      </tbody>
    </table>
  </div>`;
}

export const facts = (items, cls = '') =>
  html`<dl class="facts ${cls}">
    ${items.filter(Boolean).map(
      ([k, v, tone, help]) =>
        html`<div ${attrs({ title: help })}>
          <dt>${k}</dt>
          <dd class="${tone ? `t-${tone}` : ''}">${v}</dd>
        </div>`,
    )}
  </dl>`;

/** Consumo de um limite. Aos 80% avisa, aos 100% bloqueia. */
export function limitBar({ name, used, limit, usedText, limitText, note, calm = false }) {
  const p = limit > 0 ? Math.min(100, (used / limit) * 100) : 0;
  const level = p >= 99.99 ? 'full' : p >= 80 && !calm ? 'near' : 'ok';
  return html`<div class="lim ${level}">
    <div class="lim-h">
      <span>${name}</span><span class="lim-v"><b>${usedText}</b> de ${limitText}</span>
    </div>
    <div
      class="lim-t"
      role="meter"
      aria-valuemin="0"
      aria-valuemax="100"
      aria-valuenow="${Math.round(p)}"
      aria-label="${name}"
    >
      <i data-w="${p.toFixed(2)}"></i>
    </div>
    <div class="lim-n">
      <span
        >${level === 'full' ? 'Limite atingido' : level === 'near' ? 'Perto do limite' : `${Math.round(p)}% usado`}</span
      >${note ? html`<span>${note}</span>` : ''}
    </div>
  </div>`;
}

export const field = ({ label: l, name, input, hint, cls = '' }) =>
  html`<div class="fld ${cls}">
    <label for="f-${name}">${l}</label>${input}${hint ? html`<small id="h-${name}">${hint}</small>` : ''}
  </div>`;
export const numberInput = ({ name, value, min, max, step = 'any', unit, required = true }) =>
  html`<div class="inp">
    <input
      id="f-${name}"
      name="${name}"
      type="number"
      inputmode="decimal"
      ${attrs({ value, min, max, step, required })}
    />${unit ? html`<span>${unit}</span>` : ''}
  </div>`;
export const select = ({ name, options, value }) =>
  html`<div class="sel">
    <select id="f-${name}" name="${name}">
      ${options.map((o) =>
        o.group
          ? html`<optgroup label="${o.group}">
              ${o.options.map((x) => html`<option value="${x.id}" ${attrs({ selected: x.id === value, disabled: x.disabled })}>${x.label}</option>`)}
            </optgroup>`
          : html`<option value="${o.id}" ${attrs({ selected: o.id === value, disabled: o.disabled })}>
              ${o.label}
            </option>`,
      )}</select
    >${icon('chev-down')}
  </div>`;

/** Aplica larguras e cores definidas em atributos, sem estilo embutido no HTML. */
export function hydrate(root) {
  for (const el of root.querySelectorAll('[data-w]')) el.style.width = `${el.dataset.w}%`;
}

/** Marca a procedência de uma célula preenchida fora de fill(). */
export function setProv(el, provenance) {
  const tag = el?.closest('.cell')?.querySelector('[data-prov]');
  if (tag) setHTML(tag, provTag(provenance));
}
