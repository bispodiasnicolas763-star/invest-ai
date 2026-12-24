import { html, setHTML, icon, on } from '../assets/js/lib/dom.js';
import { STATUS } from '../services/resource.js';
import { provTag, hydrate, btn } from './ui.js';

const VIEW = {
  [STATUS.EMPTY]: { ic: 'empty', title: 'Dados indisponíveis', tone: 'mute' },
  [STATUS.ERROR]: { ic: 'alert', title: 'Não foi possível carregar', tone: 'neg' },
  [STATUS.DISCONNECTED]: { ic: 'plug-off', title: 'Backend desconectado', tone: 'warn' },
  [STATUS.NOT_IMPLEMENTED]: { ic: 'construct', title: 'Módulo ainda não implementado', tone: 'mute' },
};

export const skeleton = (lines = 4) =>
  html`<div class="skel" role="status">
    <span class="sr">Carregando</span>${Array.from({ length: lines }, (_, i) => html`<i class="w${i % 4}"></i>`)}
  </div>`;

export function stateView(res, { compact = false } = {}) {
  const v = VIEW[res.status] ?? VIEW[STATUS.ERROR];
  const retry = res.status !== STATUS.NOT_IMPLEMENTED;
  return html`<div
    class="state t-${v.tone} ${compact ? 'compact' : ''}"
    data-state="${res.status}"
    role="${res.status === STATUS.ERROR ? 'alert' : 'status'}"
  >
    ${icon(v.ic)}
    <div>
      <strong>${v.title}</strong>
      <p>${res.message}</p>
      ${res.detail ? html`<code>${res.detail}</code>` : ''}
      ${retry || res.status === STATUS.DISCONNECTED ? html`<div class="state-a">${btn('Tentar de novo', { act: 'retry', ic: 'refresh' })}${res.status === STATUS.DISCONNECTED ? html`<a class="btn ghost" href="#/configuracoes/dados">Fontes de dados</a>` : ''}</div>` : ''}
    </div>
  </div>`;
}

/**
 * Carrega um Resource em um elemento e cuida de todos os estados.
 * loader: () => Promise<Resource | null>; view: (data, resource) => html;
 * after: (el, data, resource) => void, para gráficos e eventos.
 */
export async function fill(el, loader, view, { signal, after, lines = 4, compact, quiet = false } = {}) {
  if (!el) return null;
  const tag = el.closest('.cell')?.querySelector('[data-prov]');
  const run = async () => {
    if (!quiet || !el.childElementCount) setHTML(el, skeleton(lines));
    el.setAttribute('aria-busy', 'true');
    const res = await loader();
    if (!res || signal?.aborted) return null;
    el.removeAttribute('aria-busy');
    if (res.status === STATUS.READY) {
      if (tag) setHTML(tag, provTag(res.provenance));
      setHTML(el, view(res.data, res));
      hydrate(el);
      after?.(el, res.data, res);
    } else {
      if (tag) setHTML(tag, '');
      setHTML(el, stateView(res, { compact }));
    }
    return res;
  };
  on(
    el,
    'click',
    '[data-act="retry"]',
    (e) => {
      e.stopPropagation();
      run();
    },
    signal,
  );
  return run();
}

/**
 * Junta vários Resources. O primeiro que não estiver pronto define o estado do conjunto.
 * A procedência do conjunto é a menos confiável entre eles.
 */
export async function all(...promises) {
  const rs = await Promise.all(promises);
  if (rs.some((r) => r === null)) return null;
  return (
    rs.find((r) => r.status !== STATUS.READY) ?? {
      ...rs[0],
      provenance: (rs.find((r) => r.provenance && !r.provenance.solid) ?? rs[0]).provenance,
      data: rs.map((r) => r.data),
    }
  );
}
