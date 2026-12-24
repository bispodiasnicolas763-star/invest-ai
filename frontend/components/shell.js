import { html, setHTML, icon, on, $, $$, attrs } from '../assets/js/lib/dom.js';
import { PAGES, PAGE_GROUPS } from '../config/modules.registry.js';
import { APP } from '../config/app.config.js';
import { prefs } from '../state/preferences.js';
import { session } from '../state/session.js';
import * as F from '../assets/js/lib/format.js';
import { openPalette } from './palette.js';
import { query } from '../services/data-service.js';
import { STATUS } from '../services/resource.js';

export const logo = (cls = '') =>
  html`<svg class="logo ${cls}" viewBox="0 0 32 32" aria-hidden="true">
    <path d="M7 9v14M13 5v8M13 19v8M19 9v14M25 13v6" />
    <path class="lead" d="M3 16h26" />
  </svg>`;

const visible = () => PAGES.filter((p) => p.required || !prefs.get('hiddenModules').includes(p.id));
const item = (p) => html`<a href="#/${p.id}" data-nav="${p.id}">${icon(p.icon)}<span>${p.label}</span></a>`;

const CONN = {
  demo: ['DEMO', 'warn dashed', 'Dados demonstrativos. Backend não conectado.'],
  checking: ['Verificando', 'mute', 'Procurando o backend local.'],
  connected: ['Conectado', 'accent', 'Backend local respondendo.'],
  disconnected: ['Desconectado', 'neg', 'Backend local não encontrado.'],
  error: ['Erro na API', 'neg', 'O backend respondeu com erro.'],
};

export function mountShell(root) {
  setHTML(
    root,
    html`<a class="skip" href="#conteudo">Ir para o conteúdo</a>
      <aside class="side">
        <a class="brand" href="#/dashboard" aria-label="INVEST AI, Command Center"
          >${logo()}<span><b>${APP.name}</b><small>Command Center</small></span></a
        >
        <nav aria-label="Principal" data-side></nav>
        <div class="side-f">
          <span class="mk t-neg">Execução real desativada</span><small>Interface ${APP.version}</small
          ><a href="#/configuracoes/sobre">Baixar o aplicativo</a>
        </div>
      </aside>
      <header class="top">
        <a class="brand" href="#/dashboard" aria-label="INVEST AI, Command Center"
          >${logo()}<span><b>${APP.name}</b></span></a
        >
        <button type="button" class="find" data-find>
          ${icon('search')}<span>Buscar área, ativo ou artigo</span><kbd>Ctrl K</kbd>
        </button>
        <div class="top-r">
          <a class="gate-pill" href="#/risco" data-gatepill hidden></a
          ><a class="conn" href="#/configuracoes/dados" data-conn></a><time data-clock></time>
        </div>
      </header>
      <div class="strip" data-strip role="status"></div>
      <main id="conteudo" tabindex="-1"></main>
      <nav class="bar" aria-label="Áreas principais" data-bar></nav>
      <dialog class="sheet" data-sheet aria-label="Todas as áreas"></dialog>`,
  );

  const sheet = $('[data-sheet]', root);
  const paintNav = () => {
    const pages = visible();
    setHTML(
      $('[data-side]', root),
      PAGE_GROUPS.map((g) => {
        const items = pages.filter((p) => p.group === g.id);
        return items.length
          ? html`<div class="ng">
              <h2>${g.label}</h2>
              ${items.map(item)}
            </div>`
          : '';
      }),
    );
    setHTML(
      $('[data-bar]', root),
      html`${pages
          .filter((p) => p.tab)
          .slice(0, 4)
          .map((p) => html`<a href="#/${p.id}" data-nav="${p.id}">${icon(p.icon)}<span>${p.short}</span></a>`)}<button
          type="button"
          data-more
          aria-haspopup="dialog"
        >
          ${icon('menu')}<span>Mais</span>
        </button>`,
    );
    setHTML(
      sheet,
      html`<header>
          <strong>Todas as áreas</strong
          ><button type="button" class="ib" data-close aria-label="Fechar">${icon('close')}</button>
        </header>
        ${PAGE_GROUPS.map((g) => {
          const items = pages.filter((p) => p.group === g.id);
          return items.length
            ? html`<div class="ng">
                <h2>${g.label}</h2>
                ${items.map(
                  (p) =>
                    html`<a href="#/${p.id}" data-nav="${p.id}"
                      >${icon(p.icon)}<span><b>${p.label}</b><small>${p.hint}</small></span></a
                    >`,
                )}
              </div>`
            : '';
        })}
        <div class="ng">
          <h2>Aplicativo</h2>
          <a href="#/configuracoes/sobre"
            >${icon('download')}<span
              ><b>Baixar o aplicativo</b><small>Arquivo zip com a interface inteira</small></span
            ></a
          >
        </div>`,
    );
    markNav();
  };
  let current = null;
  function markNav() {
    for (const a of $$('[data-nav]', root)) {
      if (a.dataset.nav === current) a.setAttribute('aria-current', 'page');
      else a.removeAttribute('aria-current');
    }
    const tabbed = visible()
      .filter((p) => p.tab)
      .slice(0, 4)
      .some((p) => p.id === current);
    $('[data-more]', root)?.toggleAttribute('data-active', !tabbed && current !== null);
  }

  on(root, 'click', '[data-more]', () => sheet.showModal());
  on(root, 'click', '[data-find]', () => openPalette());
  sheet.addEventListener('click', (e) => {
    if (e.target === sheet || e.target.closest('a, [data-close]')) sheet.close();
  });
  on(root, 'click', '.skip', (e) => {
    e.preventDefault();
    $('#conteudo', root).focus();
  });

  const paintConn = () => {
    const s = session.get();
    const [text, cls, title] = CONN[s.connection];
    const c = $('[data-conn]', root);
    c.className = `conn ${cls}`;
    c.title = s.connectionDetail ?? title;
    c.textContent = text;
    c.dataset.connection = s.connection;
    const forced = s.forcedStatus && s.connection === 'demo';
    const msg = forced
      ? html`<b>Estado simulado ativo.</b> As telas mostram um estado forçado para inspeção.
          <button type="button" data-unforce>Voltar ao normal</button>`
      : s.connection === 'demo'
        ? html`<b>Dados demonstrativos.</b> <span class="long">Backend não conectado. Nenhum valor abaixo é real.</span>
            <a href="#/configuracoes/dados">Fontes de dados</a>`
        : s.connection === 'connected'
          ? s.health?.execution === 'DISABLED'
            ? html`<b>Backend local conectado.</b> <span class="long">Conta virtual. Execução real desativada.</span>`
            : html`<b>Atenção: o backend não confirmou que a execução real está desativada.</b>
                <span class="long">Valor informado: ${s.health?.execution ?? 'nenhum'}. Verifique o núcleo.</span>`
          : s.connection === 'checking'
            ? html`Procurando o backend local…`
            : html`<b>${text}.</b> <span class="long">${s.connectionDetail ?? title}</span>
                <a href="#/configuracoes/dados">Fontes de dados</a>`;
    const st = $('[data-strip]', root);
    const unsafe = s.connection === 'connected' && s.health?.execution !== 'DISABLED';
    st.className = `strip ${forced ? 'forced' : unsafe ? 'error' : s.connection}`;
    setHTML(st, msg);
  };
  on(root, 'click', '[data-unforce]', () => session.set({ forcedStatus: null }));

  const paintGate = async () => {
    const pill = $('[data-gatepill]', root);
    const r = session.get('forcedStatus') ? null : await query('risk.state');
    if (!r || r.status !== STATUS.READY) {
      pill.hidden = true;
      return;
    }
    pill.hidden = false;
    pill.className = `gate-pill ${r.data.blocked ? 't-neg' : 't-pos'}`;
    setHTML(
      pill,
      html`${icon(r.data.blocked ? 'stop' : 'risk')}<span
          >Risk Gate ${r.data.blocked ? 'bloqueado' : 'liberado'}</span
        >`,
    );
  };

  const clock = $('[data-clock]', root);
  const tick = () => {
    clock.textContent = `${F.timeSec(Date.now())} ${F.tzLabel()}`;
  };
  tick();
  setInterval(() => {
    if (!document.hidden) tick();
  }, 1000);

  paintNav();
  paintConn();
  paintGate();
  prefs.subscribe((_, k) => {
    if (k.includes('hiddenModules')) paintNav();
    if (k.includes('timezone')) tick();
    if (k.includes('dataMode') || k.includes('demoScenario') || k.includes('apiBase')) paintGate();
  });
  session.subscribe((_, k) => {
    paintConn();
    if (k.includes('forcedStatus') || k.includes('connection')) paintGate();
  });

  return {
    outlet: $('#conteudo', root),
    setCurrent(page) {
      current = page.id;
      markNav();
      document.title = `${page.label} · ${APP.name}`;
    },
  };
}
