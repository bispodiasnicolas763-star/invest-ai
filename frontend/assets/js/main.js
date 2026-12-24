import { html, setHTML, icon, $ } from './lib/dom.js';
import { createRouter } from './lib/router.js';
import { PAGES } from '../../config/modules.registry.js';
import { prefs } from '../../state/preferences.js';
import { session } from '../../state/session.js';
import { log } from '../../state/journal.js';
import { startConnection } from '../../services/connection.js';
import { mountShell } from '../../components/shell.js';
import { bindPalette } from '../../components/palette.js';
import { skeleton } from '../../components/states.js';
import { redrawAll } from '../../components/charts/base.js';

function applyAppearance() {
  const { theme, density, text, motion } = prefs.get();
  Object.assign(document.documentElement.dataset, { theme, density, text, motion });
  $('meta[name="theme-color"]').content = getComputedStyle(document.documentElement).getPropertyValue('--bg').trim();
  redrawAll();
}

window.addEventListener('error', (e) =>
  log(
    'erro',
    'interface',
    e.message || 'Falha ao carregar um arquivo',
    e.filename ? `${e.filename}:${e.lineno}` : null,
  ),
);
window.addEventListener('unhandledrejection', (e) =>
  log('erro', 'interface', e.reason?.message ?? String(e.reason), e.reason?.stack ?? null),
);

applyAppearance();
const shell = mountShell($('#app'));
bindPalette();
startConnection();

const router = createRouter({
  outlet: shell.outlet,
  resolve: (id) => PAGES.find((p) => p.id === id && (p.required || !prefs.get('hiddenModules').includes(p.id))),
  fallback: () =>
    PAGES.some((p) => p.id === prefs.get('home')) && !prefs.get('hiddenModules').includes(prefs.get('home'))
      ? prefs.get('home')
      : 'dashboard',
  onChange: (page) => shell.setCurrent(page),
  renderLoading: (el, page) =>
    setHTML(
      el,
      html`<div class="page">
        <header class="ph">
          <div><h1>${page.label}</h1></div>
        </header>
        ${skeleton(6)}
      </div>`,
    ),
  renderFailure: (el, page, error, retry) => {
    setHTML(
      el,
      html`<div class="page">
        <header class="ph">
          <div><h1>${page.label}</h1></div>
        </header>
        <div class="state t-neg" role="alert">
          ${icon('alert')}
          <div>
            <strong>Esta área não abriu</strong>
            <p>As outras áreas continuam funcionando.</p>
            <code>${error.message}</code>
            <div class="state-a"><button type="button" class="btn" data-again>Tentar de novo</button></div>
          </div>
        </div>
      </div>`,
    );
    $('[data-again]', el).addEventListener('click', retry);
  },
});

prefs.subscribe((_, keys) => {
  if (keys.some((k) => ['theme', 'density', 'text', 'motion'].includes(k))) applyAppearance();
  if (keys.some((k) => ['dataMode', 'timezone', 'demoScenario'].includes(k))) router.render();
});
session.subscribe((_, keys) => {
  if (keys.includes('forcedStatus')) router.render();
});

log('info', 'interface', 'Interface iniciada', navigator.userAgent);
router.render();
