import { html, setHTML, icon, on, $, debounce, download } from '../assets/js/lib/dom.js';
import { cell, deck, pageHead, tabs, facts, btn, provTag, table, seg, pressSeg } from '../components/ui.js';
import { fill, stateView } from '../components/states.js';
import { openDialog, confirmDialog, toast } from '../components/overlay.js';
import { query } from '../services/data-service.js';
import { STATUS } from '../services/resource.js';
import { queries } from '../state/local-records.js';
import { label } from '../adapters/labels.js';
import { replaceURL } from '../assets/js/lib/router.js';
import * as F from '../assets/js/lib/format.js';

const TABS = [
  { id: '', label: 'Acervo' },
  { id: 'consultas', label: 'Consultas' },
  { id: 'indexacao', label: 'Indexação e fontes' },
];
const TYPES = ['artigo', 'livro', 'metodo', 'indicador', 'estrategia', 'documentacao'];
const PLURAL = {
  artigo: 'Artigos',
  livro: 'Livros',
  metodo: 'Métodos',
  indicador: 'Indicadores',
  estrategia: 'Estratégias',
  documentacao: 'Documentação',
};
const ICON = {
  artigo: 'article',
  livro: 'book',
  metodo: 'formula',
  indicador: 'indicator',
  estrategia: 'strategy',
  documentacao: 'file',
};
const norm = (s) =>
  String(s ?? '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '');
const STOP = new Set([
  'de',
  'da',
  'do',
  'das',
  'dos',
  'e',
  'o',
  'a',
  'os',
  'as',
  'em',
  'no',
  'na',
  'um',
  'uma',
  'para',
  'por',
  'com',
  'que',
  'the',
  'of',
  'and',
  'on',
  'in',
]);

/** Busca por palavras com peso por campo. Não é busca semântica e a tela diz isso. */
export function rank(items, text) {
  const words = norm(text)
    .split(/[^a-z0-9]+/)
    .filter((w) => w.length > 1 && !STOP.has(w));
  if (!words.length) return items.map((item) => ({ item, score: 0 }));
  return items
    .map((item) => {
      const f = [
        [norm(item.title), 5],
        [norm(item.topics.join(' ')), 4],
        [norm(item.authors), 3],
        [norm(item.note), 2],
        [norm(`${item.source ?? ''} ${item.year ?? ''}`), 1],
      ];
      let score = 0;
      let hit = 0;
      for (const w of words) {
        let best = 0;
        for (const [t, k] of f)
          if (t.includes(w)) best = Math.max(best, new RegExp(`(^|[^a-z0-9])${w}`).test(t) ? k : k * 0.5);
        if (best) hit++;
        score += best;
      }
      return { item, score: hit === words.length ? score + 2 : score * 0.4 };
    })
    .filter((x) => x.score > 1)
    .sort((a, b) => b.score - a.score);
}

const doi = (d) => `https://doi.org/${encodeURI(d)}`;

/** Markdown mínimo para os documentos locais. Todo texto passa pelo escape do html``. */
export function markdown(src) {
  const inline = (s) =>
    s
      .split(/(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\))/g)
      .map((p) =>
        p.startsWith('`') && p.length > 1
          ? html`<code>${p.slice(1, -1)}</code>`
          : p.startsWith('**')
            ? html`<b>${p.slice(2, -2)}</b>`
            : /^\[[^\]]+\]\(/.test(p)
              ? html`<b>${p.slice(1, p.indexOf(']'))}</b>`
              : p,
      );
  const out = [];
  const lines = src.split('\n');
  let i = 0;
  while (i < lines.length) {
    const l = lines[i];
    if (l.startsWith('```')) {
      const b = [];
      i++;
      while (i < lines.length && !lines[i].startsWith('```')) b.push(lines[i++]);
      i++;
      out.push(html`<pre>${b.join('\n')}</pre>`);
      continue;
    }
    const h = /^(#{1,3}) (.*)/.exec(l);
    if (h) {
      out.push(
        h[1].length === 1
          ? html`<h1>${inline(h[2])}</h1>`
          : h[1].length === 2
            ? html`<h2>${inline(h[2])}</h2>`
            : html`<h3>${inline(h[2])}</h3>`,
      );
      i++;
      continue;
    }
    if (l.startsWith('|')) {
      const rows = [];
      while (i < lines.length && lines[i].startsWith('|'))
        rows.push(
          lines[i++]
            .replace(/^\||\|$/g, '')
            .split('|')
            .map((c) => c.trim()),
        );
      const [head, , ...rest] = rows;
      out.push(
        html`<div class="tw">
          <table class="tbl">
            <thead>
              <tr>
                ${head.map((c) => html`<th>${inline(c)}</th>`)}
              </tr>
            </thead>
            <tbody>
              ${rest.map(
                (r) =>
                  html`<tr>
                    ${r.map((c) => html`<td>${inline(c)}</td>`)}
                  </tr>`,
              )}
            </tbody>
          </table>
        </div>`,
      );
      continue;
    }
    if (/^(- |\d+\. )/.test(l)) {
      const ord = /^\d/.test(l);
      const it = [];
      while (i < lines.length && /^(- |\d+\. |  +\S)/.test(lines[i])) {
        if (/^ /.test(lines[i])) it[it.length - 1] += ` ${lines[i].trim()}`;
        else it.push(lines[i].replace(/^(- |\d+\. )/, ''));
        i++;
      }
      out.push(
        ord
          ? html`<ol start="${parseInt(l, 10)}">
              ${it.map((x) => html`<li>${inline(x)}</li>`)}
            </ol>`
          : html`<ul>
              ${it.map((x) => html`<li>${inline(x)}</li>`)}
            </ul>`,
      );
      continue;
    }
    if (!l.trim()) {
      i++;
      continue;
    }
    const p = [];
    while (i < lines.length && lines[i].trim() && !/^(#{1,3} |```|\||- |\d+\. )/.test(lines[i]))
      p.push(lines[i++].replace(/^> ?/, ''));
    out.push(html`<p>${inline(p.join(' '))}</p>`);
  }
  return out;
}

async function openDoc(item) {
  let body;
  try {
    const r = await fetch(item.local, { cache: 'no-store' });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    body = html`<div class="doc">${markdown(await r.text())}</div>`;
  } catch (e) {
    body = stateView({
      status: STATUS.ERROR,
      message: 'O documento não abriu. Ele deveria estar junto desta interface.',
      detail: `${item.local}: ${e.message}`,
    });
  }
  openDialog({ title: item.title, wide: true, body });
}

function openItem(x, all) {
  if (x.local) return openDoc(x);
  const near = all
    .filter((y) => y.id !== x.id)
    .map((y) => [y, y.topics.filter((t) => x.topics.includes(t)).length])
    .filter(([, n]) => n)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 4);
  const cite = `${x.authors}${x.year ? ` (${x.year})` : ''}. ${x.title}. ${x.source}.${x.doi ? ` ${doi(x.doi)}` : ''}`;
  return openDialog({
    title: label('tipo', x.type).label,
    body: html`<div class="stack-v">
      <div>
        <h3 class="sheet-t">${x.title}</h3>
        <p class="sub">${x.authors}${x.year ? `, ${x.year}` : ''}. ${x.source}</p>
      </div>
      <p>${x.note}</p>
      ${x.formula ? html`<pre class="formula">${x.formula}</pre>` : ''}
      <div class="chips">${x.topics.map((t) => html`<span class="tag">${t}</span>`)}</div>
      ${x.doi ? html`<p class="cap">O texto da obra não está incluído aqui. O link abre o registro oficial e precisa de internet.</p>` : ['artigo', 'livro'].includes(x.type) ? html`<p class="cap">Referência sem DOI, não conferida em base externa. O texto da obra não está incluído aqui.</p>` : ''}
      <div class="form-f">
        ${x.doi ? html`<a class="btn" href="${doi(x.doi)}" target="_blank" rel="noopener noreferrer">${icon('link')}<span>Abrir DOI</span></a>` : ''}${btn('Copiar referência', { act: 'cite', ic: 'copy' })}
      </div>
      ${
        near.length
          ? html`<section>
              <h3>Relacionados por tema</h3>
              <ul class="feed">
                ${near.map(
                  ([y]) =>
                    html`<li>
                      <time>${label('tipo', y.type).label}</time>
                      <p><button type="button" class="link" data-near="${y.id}">${y.title}</button></p>
                    </li>`,
                )}
              </ul>
            </section>`
          : ''
      }
    </div>`,
    onMount: (d, { close, signal }) => {
      on(
        d,
        'click',
        '[data-act="cite"]',
        async () => {
          try {
            await navigator.clipboard.writeText(cite);
            toast('Referência copiada.');
          } catch {
            toast('O navegador bloqueou a cópia. Selecione o texto manualmente.', 'warn');
          }
        },
        signal,
      );
      on(
        d,
        'click',
        '[data-near]',
        (_, b) => {
          close();
          openItem(
            all.find((y) => y.id === b.dataset.near),
            all,
          );
        },
        signal,
      );
    },
  });
}

function mountLibrary(body, { q, signal, qs }) {
  let items = [];
  let text = qs.q ?? '';
  let type = TYPES.includes(qs.tipo) ? qs.tipo : 'todos';
  let topic = qs.tema ?? '';
  let mode = 'palavras';
  setHTML(
    body,
    deck(
      cell({
        title: 'Buscar no acervo',
        prov: false,
        actions: seg(
          'mode',
          [
            { id: 'palavras', label: 'Por palavras' },
            { id: 'semantica', label: 'Semântica' },
          ],
          mode,
          'Tipo de busca',
        ),
        body: html`<form role="search">
            <div class="inp big">
              ${icon('search')}<label class="sr" for="kq">Buscar</label
              ><input
                id="kq"
                type="search"
                value="${text}"
                placeholder="volatilidade, sobreajuste, Lo 2002"
                autocomplete="off"
              />
            </div>
          </form>
          <div data-sem></div>`,
      }),
      cell({ title: 'Temas', span: 3, slot: 'topics', prov: false }),
      cell({ title: 'Itens', span: 9, slot: 'items', actions: html`<div data-types></div>` }),
    ),
  );
  const s = (n) => $(`[data-slot="${n}"]`, body);
  const input = $('#kq', body);
  const paint = () => {
    const byTopic = topic ? items.filter((x) => x.topics.includes(topic)) : items;
    const found = rank(byTopic, text).map((x) => x.item);
    const l = found.filter((x) => type === 'todos' || x.type === type);
    setHTML(
      $('[data-types]', body),
      seg(
        'type',
        [
          { id: 'todos', label: `Todos ${found.length}` },
          ...TYPES.map((t) => ({ id: t, label: `${PLURAL[t]} ${found.filter((x) => x.type === t).length}` })),
        ],
        type,
        'Tipo',
      ),
    );
    const count = new Map();
    for (const x of items) for (const t of x.topics) count.set(t, (count.get(t) ?? 0) + 1);
    setHTML(
      s('topics'),
      html`<div class="chips">
        ${[...count].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([t, n]) => html`<button type="button" class="chip" data-topic="${t}" aria-pressed="${t === topic ? 'true' : 'false'}">${t} <span class="mute">${n}</span></button>`)}
      </div>`,
    );
    setHTML(
      s('items'),
      l.length
        ? html`<ul class="recs tight">
            ${l.map(
              (x) =>
                html`<li>
                  <button type="button" class="kitem" data-item="${x.id}">
                    ${icon(ICON[x.type] ?? 'file')}<span
                      ><b>${x.title}</b><small>${x.authors}${x.year ? `, ${x.year}` : ''}. ${x.source}</small
                      ><span>${x.note}</span></span
                    >
                  </button>
                </li>`,
            )}
          </ul>`
        : html`<div class="state">
            <div>
              <strong>Nada encontrado</strong>
              <p>Tente uma palavra mais curta ou remova o filtro de tema e tipo.</p>
              <div class="state-a">${btn('Limpar filtros', { act: 'reset' })}</div>
            </div>
          </div>`,
    );
    replaceURL('conhecimento', { q: text, tipo: type === 'todos' ? '' : type, tema: topic });
  };
  const record = debounce(() => {
    const t = text.trim();
    if (t.length < 3 || signal.aborted) return;
    const n = rank(items, t).length;
    queries.put({ id: norm(t), text: t, at: Date.now(), results: n, mode: 'palavras' });
  }, 1200);
  fill(
    s('items'),
    () => q('knowledge.items'),
    (d) => {
      items = d;
      return '';
    },
    {
      signal,
      lines: 9,
      after: () => {
        paint();
        const x = items.find((y) => y.id === qs.item);
        if (x) openItem(x, items);
      },
    },
  );
  const semantic = async () => {
    const el = $('[data-sem]', body);
    if (mode !== 'semantica') {
      setHTML(el, '');
      return;
    }
    const r = await q('knowledge.search', { q: text || 'risco' });
    if (!r || mode !== 'semantica') return;
    setHTML(
      el,
      r.status === STATUS.READY
        ? html`<ul class="feed">
            ${r.data.map(
              (x) =>
                html`<li>
                  <time>${F.num(x.score, 3)}</time>
                  <p>
                    <button type="button" class="link" data-item="${x.id}">
                      ${items.find((y) => y.id === x.id)?.title ?? x.id}</button
                    ><small>${x.excerpt}</small>
                  </p>
                </li>`,
            )}
          </ul>`
        : html`${stateView(r)}
            <p class="cap">Enquanto isso, os itens abaixo usam a busca por palavras.</p>`,
    );
  };
  const semLater = debounce(semantic, 500);
  input.addEventListener(
    'input',
    () => {
      text = input.value;
      paint();
      record();
      semLater();
    },
    { signal },
  );
  on(
    body,
    'submit',
    'form',
    (e) => {
      e.preventDefault();
      input.blur();
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-seg="mode"]',
    (_, b) => {
      mode = b.dataset.v;
      pressSeg(body, 'mode', mode);
      semantic();
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-seg="type"]',
    (_, b) => {
      type = b.dataset.v;
      paint();
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-topic]',
    (_, b) => {
      topic = topic === b.dataset.topic ? '' : b.dataset.topic;
      paint();
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-item]',
    (_, b) => {
      const x = items.find((y) => y.id === b.dataset.item);
      if (x) openItem(x, items);
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-act="reset"]',
    () => {
      text = '';
      input.value = '';
      type = 'todos';
      topic = '';
      paint();
    },
    signal,
  );
  on(body, 'click', '[data-sem] [data-act="retry"]', semantic, signal);
}

function mountQueries(body, { signal }) {
  setHTML(
    body,
    deck(
      cell({
        title: 'Consultas feitas neste navegador',
        slot: 'q',
        flush: true,
        actions: btn('Limpar', { kind: 'small', ic: 'trash', act: 'clear' }),
      }),
    ),
  );
  const paint = () => {
    setHTML($('[data-prov]', body), provTag('LOCAL'));
    setHTML(
      $('[data-slot="q"]', body),
      table({
        rows: queries.list(),
        empty: 'Nenhuma consulta ainda. Busque algo no acervo e ela aparece aqui.',
        cols: [
          {
            label: 'Consulta',
            lead: true,
            get: (x) => html`<a class="link" href="#/conhecimento?q=${encodeURIComponent(x.text)}">${x.text}</a>`,
          },
          { label: 'Data', get: (x) => F.dateTimeFull(x.at) },
          { label: 'Tipo', get: () => 'Por palavras' },
          { label: 'Itens encontrados', num: true, get: (x) => F.int(x.results) },
        ],
      }),
    );
  };
  paint();
  on(
    body,
    'click',
    '[data-act="clear"]',
    async () => {
      if (!queries.list().length) return toast('A lista já está vazia.', 'warn');
      if (
        await confirmDialog({
          title: 'Limpar consultas',
          text: 'O histórico de consultas será apagado deste navegador.',
          confirm: 'Limpar',
          danger: true,
        })
      ) {
        queries.clear();
        paint();
      }
    },
    signal,
  );
}

function mountIndex(body, { q, signal }) {
  let items = [];
  setHTML(
    body,
    deck(
      cell({
        title: 'Indexação',
        span: 6,
        slot: 'i',
        note: 'Indexar é dividir documentos em trechos e gerar vetores para a busca semântica. Isso depende do backend.',
      }),
      cell({ title: 'Composição do acervo', span: 6, slot: 'c' }),
      cell({
        title: 'Fontes',
        slot: 'f',
        flush: true,
        actions: btn('Exportar referências', { kind: 'small', ic: 'download', act: 'bib' }),
      }),
    ),
  );
  const s = (n) => $(`[data-slot="${n}"]`, body);
  fill(
    s('i'),
    () => q('knowledge.index'),
    (x) =>
      facts([
        ['Itens catalogados', F.int(x.items)],
        ['Documentos indexados', F.int(x.indexed)],
        ['Trechos', F.int(x.chunks)],
        ['Modelo de embeddings', x.model ?? 'Não configurado'],
        ['Última indexação', x.lastRun ? F.dateTimeFull(x.lastRun) : 'Nunca'],
      ]),
    { signal },
  );
  fill(
    s('c'),
    () => q('knowledge.items'),
    (l) => {
      items = l;
      const m = Math.max(...TYPES.map((t) => l.filter((x) => x.type === t).length));
      return html`<div class="bars">
        ${TYPES.map((t) => {
          const n = l.filter((x) => x.type === t).length;
          return html`<div>
            <span>${PLURAL[t]}</span><span class="bar-t"><i data-w="${((n / m) * 100).toFixed(1)}"></i></span
            ><b>${n}</b>
          </div>`;
        })}
      </div>`;
    },
    {
      signal,
      after: () => {
        const by = new Map();
        for (const x of items) {
          if (!['artigo', 'livro'].includes(x.type)) continue;
          by.set(x.source, [...(by.get(x.source) ?? []), x]);
        }
        setHTML(s('f').closest('.cell').querySelector('[data-prov]'), provTag('REFERENCIA'));
        setHTML(
          s('f'),
          table({
            rows: [...by].sort((a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0])),
            cols: [
              { label: 'Publicação', lead: true, get: (x) => x[0] },
              { label: 'Itens', num: true, get: (x) => x[1].length },
              { label: 'Anos', get: (x) => x[1].map((y) => y.year).join(', ') },
              { label: 'Com DOI', num: true, get: (x) => x[1].filter((y) => y.doi).length },
            ],
          }),
        );
      },
    },
  );
  on(
    body,
    'click',
    '[data-act="bib"]',
    () => {
      const l = items.filter((x) => ['artigo', 'livro'].includes(x.type));
      if (!l.length) return toast('Não há referências para exportar.', 'warn');
      download(
        'invest-ai_referencias.bib',
        l
          .map(
            (x) =>
              `@${x.type === 'livro' ? 'book' : 'article'}{${x.id},\n  title = {${x.title}},\n  author = {${x.authors.split(', ').join(' and ')}},\n  year = {${x.year}},\n  ${x.type === 'livro' ? 'publisher' : 'journal'} = {${x.source}}${x.doi ? `,\n  doi = {${x.doi}}` : ''}\n}`,
          )
          .join('\n\n'),
        'application/x-bibtex',
      );
      toast('Referências exportadas em BibTeX.');
    },
    signal,
  );
}

export default {
  mount(root, { params, query: qs, signal }) {
    const tab = TABS.some((t) => t.id === params[0]) ? params[0] : '';
    root.innerHTML = String(
      html`${pageHead({ title: 'Knowledge Center', lead: 'Artigos, livros, métodos e documentação que sustentam as decisões de pesquisa.' })}${tabs('conhecimento', TABS, tab)}
        <div data-body></div>`,
    );
    ({ '': mountLibrary, consultas: mountQueries, indexacao: mountIndex })[tab]($('[data-body]', root), {
      q: (id, p) => query(id, p, { signal }),
      signal,
      qs,
    });
  },
};
