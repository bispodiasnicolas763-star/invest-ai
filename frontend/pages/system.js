import { html, setHTML, icon, on, $, download } from '../assets/js/lib/dom.js';
import {
  cell,
  deck,
  pageHead,
  tabs,
  facts,
  table,
  btn,
  mark,
  markText,
  seg,
  pressSeg,
  provTag,
} from '../components/ui.js';
import { fill } from '../components/states.js';
import { openDialog, toast } from '../components/overlay.js';
import { query, isDemo } from '../services/data-service.js';
import { refreshConnection } from '../services/connection.js';
import { CHECKS, runCheck } from '../services/diagnostics.js';
import { MODULES } from '../config/modules.registry.js';
import { ENDPOINTS } from '../config/endpoints.js';
import { API_PREFIX, APP } from '../config/app.config.js';
import { journal } from '../state/journal.js';
import { session } from '../state/session.js';
import { prefs } from '../state/preferences.js';
import * as F from '../assets/js/lib/format.js';

const TABS = [
  { id: '', label: 'Módulos' },
  { id: 'eventos', label: 'Eventos e logs' },
  { id: 'recursos', label: 'Recursos' },
  { id: 'contratos', label: 'Contratos da API' },
  { id: 'diagnostico', label: 'Diagnóstico' },
];
const CODE = {
  core: ['No repositório', 'pos'],
  planned: ['Não existe ainda', 'mute'],
  disabled: ['Desativado por decisão', 'neg'],
};
const LV = { info: ['Informação', 'mute'], aviso: ['Aviso', 'warn'], erro: ['Erro', 'neg'] };
const CONN = {
  demo: ['Não conectado, modo demonstrativo', 'warn'],
  checking: ['Verificando', 'mute'],
  connected: ['Conectado', 'accent'],
  disconnected: ['Desconectado', 'neg'],
  error: ['Erro na API', 'neg'],
};

function mountModules(body, { q, signal }) {
  setHTML(
    body,
    deck(
      cell({ title: 'Conexão', span: 5, prov: false, slot: 'conn' }),
      cell({
        title: 'Fontes de mercado',
        span: 7,
        prov: false,
        flush: true,
        body: table({
          rows: [
            ['Binance, dados públicos', 'Criptomoedas', 'Coletor no código do núcleo', 'pos'],
            ['Forex, ações, índices e commodities', 'Outras classes', 'Sem coletor', 'mute'],
          ],
          cols: [
            { label: 'Fonte', lead: true, get: (x) => x[0] },
            { label: 'Cobertura', get: (x) => x[1] },
            { label: 'Situação no código', get: (x) => markText(x[2], x[3]) },
            {
              label: 'Estado agora',
              get: (x) => (x[3] === 'pos' ? markText(isDemo() ? 'Não conectada' : 'Não informado', 'warn') : '–'),
            },
          ],
        }),
      }),
      cell({
        title: 'Módulos da plataforma',
        slot: 'm',
        flush: true,
        note: 'A coluna Código diz o que existe no repositório. A coluna Estado só mostra operação quando o backend confirma.',
      }),
    ),
  );
  const conn = () => {
    const s = session.get();
    const el = $('[data-slot="conn"]', body);
    setHTML(
      el,
      html`${facts(
          [
            ['Estado', markText(...CONN[s.connection])],
            ['Endereço', isDemo() ? 'Nenhum' : prefs.get('apiBase') || location.origin],
            ['Última verificação', s.lastCheck ? F.timeSec(s.lastCheck) : 'Nunca'],
            ['Modo do núcleo', s.health?.mode ?? 'Não informado'],
          ],
          'rows',
        )}${s.connectionDetail ? html`<p class="cap">${s.connectionDetail}</p>` : ''}
        <div class="form-f gap-t">
          ${isDemo() ? html`<a class="btn" href="#/configuracoes/dados">${icon('plug')}<span>Fontes de dados</span></a>` : btn('Verificar agora', { ic: 'refresh', act: 'ping' })}
        </div>`,
    );
  };
  conn();
  session.subscribe(conn, { signal });
  on(body, 'click', '[data-act="ping"]', () => refreshConnection(), signal);
  fill(
    $('[data-slot="m"]', body),
    () => q('system.modules'),
    (m) =>
      table({
        rows: MODULES,
        cols: [
          { label: 'Módulo', lead: true, get: (x) => html`<a class="link" href="#/${x.page}">${x.name}</a>` },
          { label: 'Função', full: true, get: (x) => html`<span class="sub">${x.role}</span>` },
          { label: 'Código', get: (x) => markText(...CODE[x.code]) },
          { label: 'Arquivo', cls: 'wrap', get: (x) => (x.path ? html`<code>${x.path}</code>` : '–') },
          { label: 'Estado', cls: 'nw', get: (x) => mark('modulo', m.get(x.id)?.state ?? 'SEM_INFORMACAO') },
        ],
      }),
    { signal, lines: 9 },
  );
}

function mountEvents(body, { q, signal }) {
  let src = 'sistema';
  let lv = 'todos';
  let sys = [];
  setHTML(
    body,
    deck(
      cell({
        title: 'Eventos',
        slot: 'e',
        actions: html`${seg(
          'src',
          [
            { id: 'sistema', label: 'Sistema' },
            { id: 'interface', label: 'Esta interface' },
          ],
          src,
          'Origem dos eventos',
        )}${seg(
          'lv',
          [
            { id: 'todos', label: 'Todos' },
            { id: 'aviso', label: 'Avisos' },
            { id: 'erro', label: 'Erros' },
          ],
          lv,
          'Nível',
        )}${btn('Exportar', { kind: 'small', ic: 'download', act: 'exp' })}`,
        note: 'Os eventos desta interface são reais: navegação, chamadas e falhas ocorridas neste navegador. Somem ao fechar a aba.',
      }),
    ),
  );
  const el = $('[data-slot="e"]', body);
  const tag = el.closest('.cell').querySelector('[data-prov]');
  const rows = () => (src === 'sistema' ? sys : journal.all()).filter((e) => lv === 'todos' || e.level === lv);
  const paint = () => {
    const l = rows();
    setHTML(
      el,
      l.length
        ? html`<ul class="feed log">
            ${l.slice(0, 120).map(
              (e) =>
                html`<li>
                  <time>${src === 'sistema' ? F.dateTime(e.at) : F.timeSec(e.at)}</time
                  >${markText(...(LV[e.level] ?? [e.level, 'mute']))}
                  <p>
                    ${e.message}<small
                      >${e.source}${e.detail && e.level !== 'info' ? `. ${String(e.detail).split('\n')[0]}` : ''}</small
                    >
                  </p>
                </li>`,
            )}
          </ul>`
        : html`<p class="none">Nenhum evento neste filtro.</p>`,
    );
  };
  const load = () => {
    if (src === 'interface') {
      setHTML(tag, provTag('NAVEGADOR'));
      paint();
      return;
    }
    fill(
      el,
      () => q('system.events'),
      (d) => {
        sys = d;
        return '';
      },
      { signal, lines: 9, after: paint },
    );
  };
  load();
  journal.subscribe(
    () => {
      if (src === 'interface') paint();
    },
    { signal },
  );
  on(
    body,
    'click',
    '[data-seg="src"]',
    (_, b) => {
      src = b.dataset.v;
      pressSeg(body, 'src', src);
      load();
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-seg="lv"]',
    (_, b) => {
      lv = b.dataset.v;
      pressSeg(body, 'lv', lv);
      if (src === 'interface' || sys.length) paint();
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-act="exp"]',
    () => {
      const l = rows();
      if (!l.length) return toast('Não há eventos para exportar.', 'warn');
      const p = src === 'interface' ? 'NAVEGADOR' : isDemo() ? 'DEMO' : 'BACKEND';
      download(
        `invest-ai_eventos_${src}.log`,
        l
          .map((e) => `${new Date(e.at).toISOString()} [${p}] ${e.level.toUpperCase()} ${e.source}: ${e.message}`)
          .join('\n'),
      );
      toast('Eventos exportados.');
    },
    signal,
  );
}

function mountResources(body, { q, signal }) {
  setHTML(
    body,
    deck(
      cell({ title: 'Processo do backend', span: 5, slot: 'b' }),
      cell({ title: 'Este navegador', span: 7, slot: 'n' }),
      cell({ title: 'Processos', flush: true, prov: false, slot: 'p' }),
    ),
  );
  fill(
    $('[data-slot="b"]', body),
    async () => {
      const r = await q('system.resources');
      return r?.status === 'empty'
        ? {
            ...r,
            message:
              'CPU, memória e disco do processo Python aparecem aqui quando o backend oferecer GET /system/resources.',
          }
        : r;
    },
    (r) =>
      facts([
        ['CPU', F.pct(r.cpu, 0)],
        ['Memória', r.memory === null ? F.DASH : `${F.num(r.memory, 0)} MB`],
        ['Uso de memória', F.pct(r.memoryPct, 0)],
        ['Disco livre', r.disk === null ? F.DASH : `${F.num(r.disk, 0)} MB`],
        ['Banco de dados', r.database === null ? F.DASH : `${F.num(r.database, 1)} MB`],
        ['Ativo há', r.uptime === null ? F.DASH : `${F.num(r.uptime / 3600, 1)} h`],
      ]),
    { signal },
  );
  const el = $('[data-slot="n"]', body);
  setHTML(el.closest('.cell').querySelector('[data-prov]'), provTag('NAVEGADOR'));
  const measure = async () => {
    const st = await navigator.storage?.estimate?.().catch(() => null);
    if (signal.aborted) return;
    const mem = performance.memory;
    const res = performance.getEntriesByType('resource');
    const local = Object.keys(localStorage)
      .filter((k) => k.startsWith('investai.'))
      .reduce((n, k) => n + (localStorage[k].length + k.length) * 2, 0);
    const nav = performance.getEntriesByType('navigation')[0];
    setHTML(
      el,
      facts([
        ['Memória do JavaScript', mem ? F.bytes(mem.usedJSHeapSize) : 'Não informada'],
        ['Núcleos de CPU', F.int(navigator.hardwareConcurrency)],
        ['Memória do aparelho', navigator.deviceMemory ? `${navigator.deviceMemory} GB ou mais` : 'Não informada'],
        ['Arquivos carregados', F.int(res.length)],
        ['Carga inicial', nav ? `${F.num(nav.domContentLoadedEventEnd / 1000, 2)} s` : F.DASH],
        ['Dados gravados por esta interface', F.bytes(local)],
        ['Cota de armazenamento', st?.quota ? F.bytes(st.quota) : F.DASH],
        ['Tela', `${innerWidth} × ${innerHeight}, ${F.num(devicePixelRatio, 1)}x`],
        ['Rede', navigator.onLine ? 'Com conexão' : 'Sem conexão'],
      ]),
    );
  };
  measure();
  const t = setInterval(() => {
    if (!document.hidden) measure();
  }, 5000);
  signal.addEventListener('abort', () => clearInterval(t), { once: true });
  setHTML(
    $('[data-slot="p"]', body),
    table({
      rows: [
        [
          'Verificação de conexão',
          'Interface',
          isDemo() ? 'Parada no modo demonstrativo' : 'A cada 20 s, com a aba visível',
          isDemo() ? 'mute' : 'accent',
        ],
        ['Medição do navegador', 'Interface', 'A cada 5 s, só nesta tela', 'accent'],
        [
          'Varredura do Central Orchestrator',
          'Backend',
          isDemo() ? 'Sem informação: backend não conectado' : 'Não informado pela API',
          'warn',
        ],
        [
          'Gravação no SQLite',
          'Backend',
          isDemo() ? 'Sem informação: backend não conectado' : 'Não informado pela API',
          'warn',
        ],
      ],
      cols: [
        { label: 'Processo', lead: true, get: (x) => x[0] },
        { label: 'Onde roda', get: (x) => x[1] },
        { label: 'Situação', full: true, get: (x) => markText(x[2], x[3]) },
      ],
    }),
  );
}

function mountContracts(body, { signal }) {
  setHTML(
    body,
    deck(
      cell({
        title: 'Contratos planejados',
        slot: 'c',
        flush: true,
        prov: false,
        note: `Nenhum destes endpoints existe no núcleo hoje. O prefixo proposto é ${API_PREFIX}. Não há contrato para executar ordens nem para mudar limites.`,
      }),
    ),
  );
  setHTML(
    $('[data-slot="c"]', body),
    html`${table({
      rows: ENDPOINTS,
      rowAttrs: (e) => ({ 'data-row': e.id }),
      cols: [
        {
          label: 'Endpoint',
          lead: true,
          get: (e) => html`<button type="button" class="btn-t"><code>${e.method} ${e.path}</code></button>`,
        },
        { label: 'Finalidade', full: true, get: (e) => e.summary },
        {
          label: 'Já existe no núcleo',
          full: true,
          get: (e) => (e.origin ? html`<code>${e.origin}</code>` : html`<span class="mute">Nada ainda</span>`),
        },
        { label: 'Situação', get: () => markText('Planejado', 'mute') },
      ],
    })}`,
  );
  on(
    body,
    'click',
    '[data-row]',
    async (_, tr) => {
      const e = ENDPOINTS.find((x) => x.id === tr.dataset.row);
      const { demoRequest, selectScenario } = await import('../demo/provider.js');
      selectScenario(prefs.get('demoScenario'));
      let sample;
      const P = {
        'markets.candles': { asset: 'BTCUSDT', interval: '4h', limit: 2 },
        'risk.evaluate': { asset: 'BTCUSDT', side: 'LONG', entry: 60000, stop: 58800 },
        'ai.message': { text: 'Explique o drawdown atual' },
        'backtests.run': {
          strategy_id: 'mm-rsi-nucleo',
          asset: 'BTCUSDT',
          interval: '4h',
          params: {},
          initial_capital: 1000,
          fee_rate: 0.001,
          slippage_rate: 0.0005,
        },
      }[e.id];
      try {
        sample = await demoRequest(e.id, P);
      } catch (x) {
        sample = { observacao: x.message };
      }
      const trim = (v, d = 0) =>
        Array.isArray(v)
          ? [
              ...v.slice(0, d > 2 ? 2 : 1).map((x) => trim(x, d + 1)),
              ...(v.length > 1 ? [`… mais ${v.length - 1}`] : []),
            ]
          : v && typeof v === 'object'
            ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, trim(x, d + 1)]))
            : typeof v === 'number'
              ? Number(v.toPrecision(8))
              : typeof v === 'string' && v.length > 220
                ? `${v.slice(0, 220)}…`
                : v;
      openDialog({
        title: `${e.method} ${API_PREFIX}${e.path}`,
        wide: true,
        body: html`<div class="stack-v">
          ${facts(
            [
              ['Situação', markText('Planejado', 'mute')],
              ['Adaptador', html`<code>${e.adapter}</code>`],
              ['Origem no núcleo', e.origin ?? 'Nada ainda'],
            ],
            'rows',
          )}${
            P
              ? html`<section>
                  <h3>${e.method === 'GET' ? 'Parâmetros' : 'Corpo'} de exemplo</h3>
                  <pre class="formula">${JSON.stringify(P, null, 2)}</pre>
                </section>`
              : ''
          }
          <section>
            <div class="row">
              <h3>Formato da resposta</h3>
              ${provTag('DEMO')}
            </div>
            <p class="cap">Exemplo gerado por esta interface, com listas cortadas. Não é resposta de um servidor.</p>
            <pre class="formula">${JSON.stringify(trim(sample), null, 2)}</pre>
          </section>
        </div>`,
      });
    },
    signal,
  );
}

function mountDiagnostics(body, { signal }) {
  let results = [];
  let running = false;
  setHTML(
    body,
    deck(
      cell({
        title: 'Diagnóstico da interface',
        slot: 'd',
        actions: html`${btn('Executar de novo', { kind: 'small', act: 'run', ic: 'refresh' })}${btn('Copiar', { kind: 'small', act: 'copy', ic: 'copy' })}`,
        note: 'As verificações rodam agora, neste navegador.',
      }),
    ),
  );
  setHTML($('[data-prov]', body), provTag('NAVEGADOR'));
  const el = $('[data-slot="d"]', body);
  const paint = () => {
    const g = [...new Set(CHECKS.map((c) => c.group))];
    const n = (l) => results.filter((r) => r?.level === l).length;
    setHTML(
      el,
      html`${facts([
          ['Aprovadas', F.int(n('pos')), 'pos'],
          ['Avisos', F.int(n('warn')), n('warn') ? 'warn' : ''],
          ['Falhas', F.int(n('neg')), n('neg') ? 'neg' : ''],
        ])}
        <div class="promo gap-t">
          ${g.map(
            (name) =>
              html`<section>
                <h3>${name}</h3>
                <ul class="checks">
                  ${CHECKS.map((c, i) => (c.group !== name ? '' : html`<li data-level="${results[i]?.level ?? 'wait'}">${icon({ pos: 'check', warn: 'alert', neg: 'close' }[results[i]?.level] ?? 'clock', `t-${results[i]?.level ?? 'mute'}`)}<b>${c.name}</b><span></span><small>${results[i]?.detail ?? 'Verificando'}</small></li>`))}
                </ul>
              </section>`,
          )}
        </div>`,
    );
  };
  const run = async () => {
    if (running) return;
    running = true;
    results = [];
    paint();
    for (let i = 0; i < CHECKS.length; i++) {
      results[i] = await runCheck(CHECKS[i]);
      if (signal.aborted) return;
      paint();
    }
    running = false;
    el.dataset.done = '1';
  };
  run();
  on(body, 'click', '[data-act="run"]', run, signal);
  on(
    body,
    'click',
    '[data-act="copy"]',
    async () => {
      const t = `INVEST AI Command Center ${APP.version}, ${new Date().toISOString()}\n${navigator.userAgent}\n${CHECKS.map((c, i) => `[${{ pos: 'OK', warn: 'AVISO', neg: 'FALHA' }[results[i]?.level] ?? '...'}] ${c.group} / ${c.name}: ${results[i]?.detail ?? ''}`).join('\n')}`;
      try {
        await navigator.clipboard.writeText(t);
        toast('Diagnóstico copiado.');
      } catch {
        download('invest-ai_diagnostico.txt', t);
        toast('Cópia bloqueada pelo navegador. O diagnóstico foi baixado.', 'warn');
      }
    },
    signal,
  );
}

export default {
  mount(root, { params, signal }) {
    const tab = TABS.some((t) => t.id === params[0]) ? params[0] : '';
    root.innerHTML = String(
      html`${pageHead({ title: 'System Monitor', lead: 'O que existe no código, o que está conectado e o que esta interface registrou.' })}${tabs('sistema', TABS, tab)}
        <div data-body></div>`,
    );
    ({
      '': mountModules,
      eventos: mountEvents,
      recursos: mountResources,
      contratos: mountContracts,
      diagnostico: mountDiagnostics,
    })[tab]($('[data-body]', root), { q: (id, p) => query(id, p, { signal }), signal });
  },
};
