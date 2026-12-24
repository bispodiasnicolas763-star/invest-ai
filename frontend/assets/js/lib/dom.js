/** Templates com escape automático. Só valores criados por html`` entram sem escape. */

class Html {
  constructor(s) {
    this.s = s;
  }
  toString() {
    return this.s;
  }
}

const MAP = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
export const esc = (v) => String(v).replace(/[&<>"']/g, (c) => MAP[c]);

function part(v) {
  if (v === null || v === undefined || v === false || v === true) return '';
  if (v instanceof Html) return v.s;
  if (Array.isArray(v)) return v.map(part).join('');
  return esc(v);
}

export function html(strings, ...values) {
  let out = strings[0];
  for (let i = 0; i < values.length; i++) out += part(values[i]) + strings[i + 1];
  return new Html(out);
}

export const setHTML = (el, content) => {
  el.innerHTML = part(content);
  return el;
};

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

/** Delegação de eventos com limpeza por AbortSignal. */
export function on(root, type, selector, handler, signal) {
  root.addEventListener(
    type,
    (ev) => {
      const target = ev.target instanceof Element ? ev.target.closest(selector) : null;
      if (target && root.contains(target)) handler(ev, target);
    },
    { signal },
  );
}

export const icon = (name, cls = '') =>
  html`<svg class="ic ${cls}" aria-hidden="true" focusable="false">
    <use href="assets/icons/sprite.svg#${name}"></use>
  </svg>`;

export const attrs = (obj) =>
  new Html(
    Object.entries(obj)
      .filter(([, v]) => v !== false && v !== null && v !== undefined)
      .map(([k, v]) => (v === true ? k : `${k}="${esc(v)}"`))
      .join(' '),
  );

/** data: texto ou Blob pronto. */
export function download(filename, data, type = 'text/plain') {
  const url = URL.createObjectURL(data instanceof Blob ? data : new Blob([data], { type: `${type};charset=utf-8` }));
  const a = Object.assign(document.createElement('a'), { href: url, download: filename });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

export function toCSV(rows) {
  if (!rows.length) return '';
  const cols = Object.keys(rows[0]);
  const cell = (v) => {
    let s = String(v ?? '');
    if (/^[=+@]|^-(?!\d)/.test(s)) s = `'${s}`; // evita fórmulas ao abrir em planilhas
    return /[",\n;]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return [cols.join(','), ...rows.map((r) => cols.map((c) => cell(r[c])).join(','))].join('\n');
}

export function debounce(fn, ms = 160) {
  let t;
  return (...a) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...a), ms);
  };
}
