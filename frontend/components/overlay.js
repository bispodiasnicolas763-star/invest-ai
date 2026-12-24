import { html, setHTML, icon, on, $ } from '../assets/js/lib/dom.js';
import { hydrate } from './ui.js';

/** Diálogo modal sobre <dialog>: foco, Esc e fundo inerte são nativos. */
export function openDialog({ title, body, footer, wide = false, onMount }) {
  const d = document.createElement('dialog');
  d.className = `dlg ${wide ? 'wide' : ''}`;
  d.setAttribute('aria-label', title);
  setHTML(
    d,
    html`<header>
        <h2>${title}</h2>
        <button type="button" class="ib" data-close aria-label="Fechar">${icon('close')}</button>
      </header>
      <div class="dlg-b">${body}</div>
      ${footer ? html`<footer>${footer}</footer>` : ''}`,
  );
  document.body.append(d);
  hydrate(d);
  const ctl = new AbortController();
  const close = () => d.close();
  on(d, 'click', '[data-close]', close, ctl.signal);
  on(d, 'click', 'a[href^="#/"]', close, ctl.signal);
  d.addEventListener(
    'click',
    (e) => {
      if (e.target === d) close();
    },
    { signal: ctl.signal },
  );
  d.addEventListener(
    'close',
    () => {
      ctl.abort();
      d.remove();
    },
    { once: true },
  );
  window.addEventListener('hashchange', close, { signal: ctl.signal });
  d.showModal();
  onMount?.(d, { close, signal: ctl.signal });
  return { el: d, close };
}

export function confirmDialog({ title, text, confirm = 'Confirmar', danger = false }) {
  return new Promise((resolve) => {
    let ok = false;
    const { el, close } = openDialog({
      title,
      body: html`<p>${text}</p>`,
      footer: html`<button type="button" class="btn" data-close>Cancelar</button
        ><button type="button" class="btn ${danger ? 'danger' : 'primary'}" data-yes>${confirm}</button>`,
      onMount: (d) =>
        $('[data-yes]', d).addEventListener('click', () => {
          ok = true;
          close();
        }),
    });
    el.addEventListener('close', () => resolve(ok), { once: true });
  });
}

let region = null;
export function toast(message, tone = 'accent') {
  region ??= document.body.appendChild(
    Object.assign(document.createElement('div'), { className: 'toasts', role: 'status' }),
  );
  const t = document.createElement('div');
  t.className = `toast t-${tone}`;
  t.textContent = message;
  region.append(t);
  setTimeout(() => t.classList.add('out'), 3400);
  setTimeout(() => t.remove(), 3800);
}
