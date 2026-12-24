import { log } from '../../../state/journal.js';

/** Roteador por hash: funciona em qualquer servidor de arquivos estáticos. */
export function parseHash(hash) {
  const [path, qs = ''] = hash.replace(/^#\/?/, '').split('?');
  const [page = '', ...rest] = path
    .split('/')
    .filter(Boolean)
    .map((s) => {
      try {
        return decodeURIComponent(s);
      } catch {
        return s;
      }
    });
  return { page, params: rest, query: Object.fromEntries(new URLSearchParams(qs)) };
}

export const href = (path, query) => {
  const qs = query
    ? new URLSearchParams(Object.entries(query).filter(([, v]) => v !== null && v !== undefined && v !== '')).toString()
    : '';
  return `#/${path}${qs ? `?${qs}` : ''}`;
};

export const go = (path, query) => {
  location.hash = href(path, query);
};

/** Atualiza a URL sem remontar a página, para links compartilháveis. */
export const replaceURL = (path, query) => history.replaceState(null, '', href(path, query));

export function createRouter({ outlet, resolve, fallback, onChange, renderLoading, renderFailure }) {
  let controller = null;
  let lastPage = null;
  let lastTab = '';

  async function render() {
    const route = parseHash(location.hash);
    const page = resolve(route.page);
    if (!page) {
      location.replace(href(fallback()));
      return;
    }

    controller?.abort();
    controller = new AbortController();
    const { signal } = controller;
    const samePage = lastPage === page.id;
    lastPage = page.id;
    const tab = route.params.join('/');
    const sameTab = samePage && tab === lastTab;
    lastTab = tab;
    onChange(page, route);
    if (!samePage) renderLoading(outlet, page);
    if (!sameTab) window.scrollTo(0, 0);

    try {
      const mod = await page.load();
      if (signal.aborted) return;
      const holder = document.createElement('div');
      holder.className = 'page';
      holder.dataset.page = page.id;
      outlet.replaceChildren(holder);
      await mod.default.mount(holder, { page, params: route.params, query: route.query, signal, samePage });
      if (!signal.aborted) log('info', 'navegação', `Área aberta: ${page.label}`, location.hash);
    } catch (error) {
      if (signal.aborted) return;
      log('erro', 'interface', `Falha ao abrir ${page.label}: ${error.message}`, error.stack);
      renderFailure(outlet, page, error, render);
    }
  }

  window.addEventListener('hashchange', render);
  return {
    render,
    stop: () => {
      window.removeEventListener('hashchange', render);
      controller?.abort();
    },
  };
}
