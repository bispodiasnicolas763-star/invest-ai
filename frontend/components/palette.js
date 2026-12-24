import { html, setHTML, icon, on, $, $$ } from '../assets/js/lib/dom.js';
import { PAGES } from '../config/modules.registry.js';
import { prefs } from '../state/preferences.js';
import { query } from '../services/data-service.js';
import { STATUS } from '../services/resource.js';

const norm = (s) =>
  s
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '');
let open = null;

async function entries() {
  const hidden = prefs.get('hiddenModules');
  const list = PAGES.filter((p) => !hidden.includes(p.id)).map((p) => ({
    kind: 'Área',
    ic: p.icon,
    text: p.label,
    sub: p.hint,
    to: p.id,
  }));
  const quick = [
    ['Limites e Risk Gate', 'risco'],
    ['Auditoria de risco', 'risco/auditoria'],
    ['Decisões registradas', 'ai-core/decisoes'],
    ['Contratos da API', 'sistema/contratos'],
    ['Diagnóstico da interface', 'sistema/diagnostico'],
    ['Fontes de dados', 'configuracoes/dados'],
    ['Aparência', 'configuracoes'],
    ['Baixar o aplicativo em zip', 'configuracoes/sobre'],
  ].map(([text, to]) => ({ kind: 'Atalho', ic: 'chev-right', text, sub: '', to }));
  const [a, s, k] = await Promise.all(
    [query('markets.assets'), query('strategies.list'), query('knowledge.items')].map((p) =>
      Promise.race([
        p,
        new Promise((r) => {
          setTimeout(() => r(null), 1500);
        }),
      ]),
    ),
  );
  if (a?.status === STATUS.READY)
    list.push(
      ...a.data.map((x) => ({
        kind: 'Ativo',
        ic: 'market',
        text: x.symbol,
        sub: x.name,
        to: `mercados?ativo=${x.symbol}`,
      })),
    );
  if (s?.status === STATUS.READY)
    list.push(
      ...s.data.map((x) => ({
        kind: 'Estratégia',
        ic: 'strategy',
        text: x.name,
        sub: x.family,
        to: `estrategias?id=${x.id}`,
      })),
    );
  if (k?.status === STATUS.READY)
    list.push(
      ...k.data.map((x) => ({
        kind: 'Acervo',
        ic: 'book',
        text: x.title,
        sub: x.authors ?? '',
        to: `conhecimento?item=${x.id}`,
      })),
    );
  return [...list.slice(0, PAGES.length), ...quick, ...list.slice(PAGES.length)];
}

/** Paleta de comandos: Ctrl+K ou o campo de busca do topo. */
export function openPalette() {
  if (open) return;
  const d = document.createElement('dialog');
  d.className = 'pal';
  d.setAttribute('aria-label', 'Busca rápida');
  setHTML(
    d,
    html`<div class="pal-i">
        ${icon('search')}<input
          type="text"
          placeholder="Área, ativo, estratégia ou artigo"
          aria-label="Buscar"
          autocomplete="off"
          spellcheck="false"
          role="combobox"
          aria-expanded="true"
          aria-controls="pal-l"
        /><button type="button" class="ib" data-x aria-label="Fechar">${icon('close')}</button>
      </div>
      <ul id="pal-l" role="listbox" aria-label="Resultados"></ul>`,
  );
  document.body.append(d);
  open = d;
  const ctl = new AbortController();
  const input = $('input', d);
  const ul = $('ul', d);
  let data = [];
  let shown = [];
  let at = 0;

  const paint = () => {
    const q = norm(input.value.trim());
    shown = (
      q
        ? data
            .map((x) => {
              const t = norm(x.text);
              const s = norm(`${x.sub} ${x.kind}`);
              return [t.startsWith(q) ? 0 : t.includes(q) ? 1 : s.includes(q) ? 2 : 9, x];
            })
            .filter(([r]) => r < 9)
            .sort((a, b) => a[0] - b[0])
            .map(([, x]) => x)
        : data
    ).slice(0, 40);
    at = Math.min(at, Math.max(0, shown.length - 1));
    setHTML(
      ul,
      shown.length
        ? shown.map(
            (x, i) =>
              html`<li role="option" id="pal-${i}" data-i="${i}" aria-selected="${i === at ? 'true' : 'false'}">
                ${icon(x.ic)}<span><b>${x.text}</b>${x.sub ? html`<small>${x.sub}</small>` : ''}</span
                ><em>${x.kind}</em>
              </li>`,
          )
        : html`<li class="none">Nada encontrado para “${input.value}”.</li>`,
    );
    input.setAttribute('aria-activedescendant', shown.length ? `pal-${at}` : '');
  };
  const move = (n) => {
    if (!shown.length) return;
    at = (at + n + shown.length) % shown.length;
    $$('li', ul).forEach((li, i) => li.setAttribute('aria-selected', String(i === at)));
    $(`#pal-${at}`, ul)?.scrollIntoView({ block: 'nearest' });
    input.setAttribute('aria-activedescendant', `pal-${at}`);
  };
  const choose = () => {
    const x = shown[at];
    if (!x) return;
    d.close();
    location.hash = `#/${x.to}`;
  };

  input.addEventListener(
    'input',
    () => {
      at = 0;
      paint();
    },
    { signal: ctl.signal },
  );
  input.addEventListener(
    'keydown',
    (e) => {
      if (e.key === 'ArrowDown') {
        e.preventDefault();
        move(1);
      } else if (e.key === 'ArrowUp') {
        e.preventDefault();
        move(-1);
      } else if (e.key === 'Enter') {
        e.preventDefault();
        choose();
      }
    },
    { signal: ctl.signal },
  );
  on(
    ul,
    'click',
    '[data-i]',
    (_, li) => {
      at = Number(li.dataset.i);
      choose();
    },
    ctl.signal,
  );
  on(d, 'click', '[data-x]', () => d.close(), ctl.signal);
  d.addEventListener(
    'click',
    (e) => {
      if (e.target === d) d.close();
    },
    { signal: ctl.signal },
  );
  d.addEventListener(
    'close',
    () => {
      ctl.abort();
      d.remove();
      open = null;
    },
    { once: true },
  );
  d.showModal();
  input.focus();
  entries().then((x) => {
    data = x;
    if (!ctl.signal.aborted) paint();
  });
}

export function bindPalette() {
  window.addEventListener('keydown', (e) => {
    const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement?.tagName ?? '');
    if ((e.key.toLowerCase() === 'k' && (e.ctrlKey || e.metaKey)) || (e.key === '/' && !typing)) {
      e.preventDefault();
      openPalette();
    }
  });
}
