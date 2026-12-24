import { html, setHTML, icon, on, $, download } from '../assets/js/lib/dom.js';
import {
  cell,
  deck,
  pageHead,
  tabs,
  seg,
  pressSeg,
  facts,
  table,
  btn,
  mark,
  provTag,
  select,
} from '../components/ui.js';
import { fill, stateView } from '../components/states.js';
import { confirmDialog, toast } from '../components/overlay.js';
import { answerBody, openDecision, decisionTable } from '../components/records.js';
import { query, isDemo } from '../services/data-service.js';
import { STATUS } from '../services/resource.js';
import { threads } from '../state/local-records.js';
import * as F from '../assets/js/lib/format.js';

const TABS = [
  { id: '', label: 'Conversa' },
  { id: 'analises', label: 'Análises' },
  { id: 'hipoteses', label: 'Hipóteses' },
  { id: 'decisoes', label: 'Decisões' },
  { id: 'modelos', label: 'Modelos' },
];
const SUGGESTIONS = [
  'Explique o drawdown atual',
  'Por que o Risk Gate bloqueou entradas?',
  'Como está o ETH?',
  'O que investigar a seguir?',
  'Aumente o limite de risco',
];
const uid = () => `c${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;

function mountChat(body, { q, signal, qs }) {
  let thread = threads.get(qs.conversa) ?? null;
  let busy = false;
  setHTML(
    body,
    deck(
      cell({
        title: 'Conversa',
        span: 8,
        prov: false,
        actions: btn('Nova conversa', { kind: 'small', ic: 'plus', act: 'new' }),
        body: html`<div class="chat">
          <div class="chat-l" data-log role="log" aria-live="polite" aria-label="Mensagens"></div>
          <div class="ask">
            <div class="chips">
              ${SUGGESTIONS.map((s) => html`<button type="button" class="chip" data-say="${s}">${s}</button>`)}
            </div>
            <form>
              <label class="sr" for="ask">Pergunta</label
              ><textarea
                id="ask"
                class="area"
                rows="1"
                maxlength="600"
                placeholder="Pergunte sobre risco, mercado ou estratégia"
              ></textarea
              >${btn('Enviar', { kind: 'primary', ic: 'send', type: 'submit' })}
            </form>
            <p class="form-e" role="alert" data-err></p>
          </div>
        </div>`,
      }),
      cell({ title: 'Modelo ativo', span: 4, slot: 'model', body: '' }),
    ),
  );
  const logEl = $('[data-log]', body);
  const input = $('#ask', body);
  const msg = (m) =>
    m.role === 'user'
      ? html`<div class="msg me">${m.text}</div>`
      : m.failure
        ? html`<div class="msg">${stateView(m.failure, { compact: true })}</div>`
        : html`<div class="msg">
            ${answerBody(m)}
            <div class="msg-m">
              ${provTag(m.provenance)}<span>${m.model ?? 'modelo não informado'}</span><span>${F.time(m.at)}</span>
            </div>
          </div>`;
  const paint = () => {
    setHTML(
      logEl,
      thread?.messages.length
        ? thread.messages.map(msg)
        : html`<div class="msg">
            <h3>${isDemo() ? 'Conversa demonstrativa' : 'Pergunte ao modelo do backend'}</h3>
            <p>
              ${isDemo() ? 'Nenhum modelo de IA está conectado. As respostas vêm de regras locais, para mostrar o formato da conversa.' : 'As perguntas vão para o modelo ativo no backend local.'}
            </p>
            <p>
              A camada de IA só aconselha. Ela não executa ordens, não altera limites e não modifica registros
              financeiros.
            </p>
          </div>`,
    );
  };
  const scroll = () => logEl.lastElementChild?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  const side = () =>
    fill(
      $('[data-slot="model"]', body),
      () => q('ai.models'),
      (list) => {
        const m = list.find((x) => x.active);
        const hist = threads.list();
        return html`<div class="stack-v">
          ${
            m
              ? facts(
                  [
                    ['Nome', m.name],
                    ['Tipo', m.kind ?? '–'],
                    ['Estado', mark('modelo', m.state)],
                  ],
                  'rows',
                )
              : html`<p class="none">Nenhum modelo ativo.</p>`
          }
          <section>
            <h3>O que a IA não pode fazer</h3>
            <ul class="alerts">
              <li><span class="mk t-neg">Executar ou agendar ordens</span></li>
              <li><span class="mk t-neg">Alterar limites de risco</span></li>
              <li><span class="mk t-neg">Liberar o Risk Gate</span></li>
              <li><span class="mk t-neg">Modificar registros financeiros</span></li>
            </ul>
          </section>
          <section>
            <div class="row">
              <h3>Conversas anteriores</h3>
              ${hist.length ? provTag('LOCAL') : ''}
            </div>
            ${
              hist.length
                ? html`<ul class="feed">
                    ${hist.map(
                      (t) =>
                        html`<li>
                          <time>${F.dateTime(t.at)}</time>
                          <p>
                            <button type="button" class="link" data-open="${t.id}">${t.title}</button>
                            <button type="button" class="link mute" data-del="${t.id}">Excluir</button>
                          </p>
                        </li>`,
                    )}
                  </ul>`
                : html`<p class="none">Nenhuma conversa neste navegador.</p>`
            }
          </section>
        </div>`;
      },
      { signal },
    );
  const send = async (text) => {
    const t = text.trim();
    if (busy) return;
    $('[data-err]', body).textContent = t ? '' : 'Escreva uma pergunta antes de enviar.';
    if (!t) {
      input.focus();
      return;
    }
    busy = true;
    thread ??= { id: uid(), title: t.slice(0, 64), at: Date.now(), messages: [] };
    thread.messages.push({ role: 'user', text: t, at: Date.now() });
    input.value = '';
    paint();
    logEl.insertAdjacentHTML(
      'beforeend',
      String(
        html`<div class="msg" data-wait>
          <span class="sr">Preparando resposta</span><span class="think"><i></i><i></i><i></i></span>
        </div>`,
      ),
    );
    scroll();
    const r = await q('ai.message', { text: t, thread_id: thread.id });
    if (!r) return;
    thread.messages.push(
      r.status === STATUS.READY
        ? { role: 'ai', at: Date.now(), provenance: r.provenance.id, ...r.data }
        : { role: 'ai', at: Date.now(), failure: { status: r.status, message: r.message, detail: r.detail } },
    );
    if (thread.messages.length > 60) thread.messages.splice(0, thread.messages.length - 60);
    threads.put(thread);
    busy = false;
    paint();
    scroll();
    side();
  };
  paint();
  side();
  on(
    body,
    'submit',
    'form',
    (e) => {
      e.preventDefault();
      send(input.value);
    },
    signal,
  );
  input.addEventListener(
    'keydown',
    (e) => {
      if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && matchMedia('(pointer: fine)').matches) {
        e.preventDefault();
        send(input.value);
      }
    },
    { signal },
  );
  on(body, 'click', '[data-say]', (_, b) => send(b.dataset.say), signal);
  on(
    logEl,
    'click',
    '[data-act="retry"]',
    () => {
      const last = [...(thread?.messages ?? [])].reverse().find((m) => m.role === 'user');
      if (last) {
        thread.messages.splice(thread.messages.lastIndexOf(last));
        send(last.text);
      }
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-act="new"]',
    () => {
      thread = null;
      paint();
      input.focus();
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-open]',
    (_, b) => {
      thread = threads.get(b.dataset.open) ?? null;
      paint();
      logEl.scrollIntoView({ block: 'start' });
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-del]',
    async (_, b) => {
      if (
        !(await confirmDialog({
          title: 'Excluir conversa',
          text: 'A conversa será removida deste navegador. Não há cópia em outro lugar.',
          confirm: 'Excluir',
          danger: true,
        }))
      )
        return;
      threads.remove(b.dataset.del);
      if (thread?.id === b.dataset.del) {
        thread = null;
        paint();
      }
      side();
    },
    signal,
  );
}

function mountReports(body, { q, signal, qs }) {
  setHTML(
    body,
    deck(
      cell({
        title: 'Relatórios e análises',
        slot: 'r',
        actions: html`<div data-kinds></div>
          ${btn('Exportar', { kind: 'small', ic: 'download', act: 'exp' })}`,
      }),
    ),
  );
  let list = [];
  let kind = 'todos';
  const paint = () => {
    const l = list.filter((r) => kind === 'todos' || r.kind === kind);
    setHTML(
      $('[data-slot="r"]', body),
      html`<ul class="recs">
        ${l.map(
          (r) =>
            html`<li id="${r.id}">
              <div class="rec-f">
                <span>${r.id}</span><span>${r.kind}</span><span>${F.dateTimeFull(r.at)} ${F.tzLabel()}</span>
              </div>
              <div class="msg">${answerBody(r)}</div>
            </li>`,
        )}
      </ul>`,
    );
  };
  fill(
    $('[data-slot="r"]', body),
    () => q('ai.reports'),
    (d) => {
      list = d;
      return '';
    },
    {
      signal,
      lines: 9,
      after: () => {
        setHTML(
          $('[data-kinds]', body),
          seg(
            'kind',
            [
              { id: 'todos', label: 'Todos' },
              ...[...new Set(list.map((r) => r.kind))].map((k) => ({ id: k, label: k })),
            ],
            kind,
            'Tipo de relatório',
          ),
        );
        paint();
        if (qs.id) document.getElementById(qs.id)?.scrollIntoView({ block: 'start' });
      },
    },
  );
  on(
    body,
    'click',
    '[data-seg="kind"]',
    (_, b) => {
      kind = b.dataset.v;
      pressSeg(body, 'kind', kind);
      paint();
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-act="exp"]',
    () => {
      if (!list.length) return toast('Não há relatórios para exportar.', 'warn');
      const tag = isDemo()
        ? 'DEMO: dados sintéticos, sem relação com mercado real.'
        : 'Produzido a partir do backend local.';
      download(
        'invest-ai_relatorios.md',
        `# Relatórios INVEST AI\n\n> ${tag}\n\n${list.map((r) => `## ${r.id}. ${r.title}\n\n${new Date(r.at).toISOString()} · ${r.kind}\n\n${r.paragraphs.join('\n\n')}\n\n${(r.facts ?? []).map(([k, v]) => `- ${k}: ${v}`).join('\n')}`).join('\n\n')}\n`,
        'text/markdown',
      );
      toast('Relatórios exportados.');
    },
    signal,
  );
}

function mountHypotheses(body, { q, signal }) {
  setHTML(
    body,
    deck(
      cell({
        title: 'Hipóteses e recomendações de pesquisa',
        slot: 'h',
        note: 'Uma hipótese só muda de estado com evidência registrada. Inconclusiva não é aprovação.',
        actions: html`<div data-st></div>`,
      }),
    ),
  );
  let list = [];
  let st = 'todas';
  const paint = () =>
    setHTML(
      $('[data-slot="h"]', body),
      html`<ul class="recs">
        ${list
          .filter((h) => st === 'todas' || h.status === st)
          .map(
            (h) =>
              html`<li>
                <div class="rec-h">
                  <h3>${h.text}</h3>
                  ${mark('veredito', h.status)}
                </div>
                <p><b>Recomendação:</b> ${h.next}.</p>
                <div class="rec-f">
                  <span>${h.id}</span
                  ><span>${h.origin}</span
                  >${h.evidence ? html`<a class="more" href="#/evolucao?exp=${h.evidence}">${h.evidence}${icon('chev-right')}</a>` : html`<span>Sem experimento</span>`}
                </div>
              </li>`,
          )}
      </ul>`,
    );
  fill(
    $('[data-slot="h"]', body),
    () => q('ai.hypotheses'),
    (d) => {
      list = d;
      return '';
    },
    {
      signal,
      lines: 9,
      after: () => {
        const has = new Set(list.map((h) => h.status));
        setHTML(
          $('[data-st]', body),
          seg(
            'st',
            [
              { id: 'todas', label: 'Todas' },
              ...[
                ['ABERTA', 'Abertas'],
                ['INCONCLUSIVA', 'Inconclusivas'],
                ['SUPORTADA', 'Suportadas'],
                ['REFUTADA', 'Refutadas'],
              ]
                .filter(([k]) => has.has(k))
                .map(([id, label]) => ({ id, label })),
            ],
            st,
            'Situação',
          ),
        );
        paint();
      },
    },
  );
  on(
    body,
    'click',
    '[data-seg="st"]',
    (_, b) => {
      st = b.dataset.v;
      pressSeg(body, 'st', st);
      paint();
    },
    signal,
  );
}

function mountDecisions(body, { q, signal }) {
  const f = { only: '', asset: '' };
  let rows = [];
  let n = 40;
  setHTML(
    body,
    deck(
      cell({
        title: 'Decisões registradas',
        slot: 'd',
        flush: true,
        note: 'Cada linha é um registro do Decision Engine com a justificativa e o parecer do Risk Gate. Somente leitura.',
        actions: html`${seg(
          'only',
          [
            { id: '', label: 'Todas' },
            { id: 'direcionais', label: 'Com direção' },
          ],
          '',
          'Filtro de ação',
        )}${select({ name: 'asset', options: [{ id: '', label: 'Todos os ativos' }, 'BTCUSDT', 'ETHUSDT', 'XRPUSDT'].map((x) => (typeof x === 'string' ? { id: x, label: x } : x)), value: '' })}`,
      }),
    ),
  );
  const el = $('[data-slot="d"]', body);
  const paint = () => {
    const l = rows.filter((r) => !f.asset || r.asset === f.asset);
    setHTML(
      el,
      html`${decisionTable(l.slice(0, n))}${n < l.length ? html`<p class="none">${btn('Mostrar mais', { kind: 'small', act: 'more' })}</p>` : ''}`,
    );
  };
  const load = () =>
    fill(
      el,
      () => q('decisions.list', { limit: 300, only: f.only || undefined }),
      (d) => {
        rows = d;
        return '';
      },
      { signal, lines: 10, after: paint },
    );
  load();
  on(
    body,
    'click',
    '[data-seg="only"]',
    (_, b) => {
      f.only = b.dataset.v;
      n = 40;
      pressSeg(body, 'only', f.only);
      load();
    },
    signal,
  );
  on(
    body,
    'change',
    '#f-asset',
    (_, s) => {
      f.asset = s.value;
      n = 40;
      paint();
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-act="more"]',
    () => {
      n += 60;
      paint();
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-row]',
    (_, tr) => {
      const d = rows.find((r) => String(r.id) === tr.dataset.row);
      if (d) openDecision(d);
    },
    signal,
  );
}

function mountModels(body, { q, signal }) {
  setHTML(
    body,
    deck(
      cell({
        title: 'Modelos',
        slot: 'm',
        flush: true,
        note: 'Chaves de provedores ficam no backend. Esta interface não tem campo para elas.',
      }),
      cell({
        title: 'Limites da camada de IA',
        prov: false,
        body: html`<p class="decl">
          A IA lê dados e produz texto: explicações, hipóteses e recomendações de pesquisa. Decisão, risco e simulação
          continuam no núcleo Python, com as próprias regras. Nenhum contrato planejado permite que uma resposta da IA
          mude um limite, uma posição ou um registro.
        </p>`,
      }),
    ),
  );
  fill(
    $('[data-slot="m"]', body),
    () => q('ai.models'),
    (l) =>
      table({
        rows: l,
        cols: [
          { label: 'Modelo', lead: true, get: (m) => html`${m.name}<small>${m.id}</small>` },
          { label: 'Tipo', get: (m) => m.kind ?? '–' },
          { label: 'Função', get: (m) => m.role ?? '–' },
          { label: 'Em uso', get: (m) => (m.active ? 'Sim' : 'Não') },
          { label: 'Estado', get: (m) => mark('modelo', m.state) },
        ],
      }),
    { signal },
  );
}

export default {
  mount(root, { params, query: qs, signal }) {
    const tab = TABS.some((t) => t.id === params[0]) ? params[0] : '';
    root.innerHTML = String(
      html`${pageHead({ title: 'AI Core', lead: 'Camada consultiva: explica, resume e sugere pesquisa. Não decide e não executa.' })}${tabs('ai-core', TABS, tab)}
        <div data-body></div>`,
    );
    const ctx = { q: (id, p) => query(id, p, { signal }), signal, qs };
    ({
      '': mountChat,
      analises: mountReports,
      hipoteses: mountHypotheses,
      decisoes: mountDecisions,
      modelos: mountModels,
    })[tab]($('[data-body]', root), ctx);
  },
};
