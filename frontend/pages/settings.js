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
  field,
  numberInput,
  select,
  provTag,
} from '../components/ui.js';
import { fill } from '../components/states.js';
import { confirmDialog, toast } from '../components/overlay.js';
import { prefs, resetPrefs } from '../state/preferences.js';
import { session } from '../state/session.js';
import { clearLocalRecords, drafts, queries, runs, threads } from '../state/local-records.js';
import { APP, DATA_MODES, DEMO_SCENARIOS, API_PREFIX } from '../config/app.config.js';
import { PAGES, MODULES } from '../config/modules.registry.js';
import { checkBase } from '../services/http-client.js';
import { probe } from '../services/connection.js';
import { query } from '../services/data-service.js';
import { buildPackage, PACKAGE_COUNT, PACKAGE_NAME } from '../services/package.js';
import * as F from '../assets/js/lib/format.js';

const TABS = [
  { id: '', label: 'Aparência' },
  { id: 'dados', label: 'Fontes de dados' },
  { id: 'integracoes', label: 'Integrações e IA' },
  { id: 'modulos', label: 'Módulos' },
  { id: 'geral', label: 'Geral' },
  { id: 'sobre', label: 'Instalação' },
];

const radios = (key, options, value = prefs.get(key)) =>
  html`<div class="opts" role="radiogroup">
    ${options.map(
      (o) =>
        html`<label class="opt"
          ><input
            type="radio"
            name="${key}"
            value="${o.id}"
            data-pref="${key}"
            ${o.id === value ? html`checked` : ''}
            ${o.disabled ? html`disabled` : ''}
          />${o.sw ? html`<span class="theme" data-t="${o.id}" aria-hidden="true"><i></i><i></i><i></i></span>` : ''}<span
            ><b>${o.label}</b>${o.note ? html`<small>${o.note}</small>` : ''}</span
          ></label
        >`,
    )}
  </div>`;

function mountLook(body) {
  setHTML(
    body,
    deck(
      cell({
        title: 'Tema',
        span: 6,
        prov: false,
        body: radios('theme', [
          { id: 'abissal', label: 'Abissal', note: 'Azul profundo. Tema principal.', sw: true },
          { id: 'grafite', label: 'Grafite', note: 'Cinza quase preto, sem tom azul.', sw: true },
          { id: 'claro', label: 'Claro', note: 'Para usar sob luz forte.', sw: true },
        ]),
      }),
      cell({
        title: 'Tamanho do texto',
        span: 6,
        prov: false,
        body: radios('text', [
          { id: 'normal', label: 'Normal' },
          { id: 'grande', label: 'Grande', note: '12% maior.' },
          { id: 'maior', label: 'Maior', note: '25% maior.' },
        ]),
      }),
      cell({
        title: 'Densidade',
        span: 6,
        prov: false,
        body: radios('density', [
          { id: 'confortavel', label: 'Confortável' },
          { id: 'compacta', label: 'Compacta', note: 'Menos espaço, mais dados na tela.' },
        ]),
      }),
      cell({
        title: 'Movimento',
        span: 6,
        prov: false,
        body: radios('motion', [
          { id: 'sistema', label: 'Seguir o aparelho' },
          { id: 'reduzida', label: 'Reduzido', note: 'Desliga as animações desta interface.' },
        ]),
      }),
    ),
  );
}

function mountData(body, { signal }) {
  const api = () => prefs.get('dataMode') === DATA_MODES.API;
  setHTML(
    body,
    deck(
      cell({
        title: 'Origem dos dados',
        span: 6,
        prov: false,
        body: radios('dataMode', [
          {
            id: 'demo',
            label: 'Demonstração',
            note: 'Dados sintéticos gerados nesta interface. Tudo aparece com o selo DEMO.',
          },
          {
            id: 'api',
            label: 'Backend local',
            note: `Consulta a API Python em ${API_PREFIX}. Se ela não responder, a tela mostra a falha; nunca troca por dado demonstrativo.`,
          },
        ]),
      }),
      cell({
        title: 'Endereço do backend',
        span: 6,
        prov: false,
        body: html`<form class="form" novalidate>
          ${field({ label: 'Endereço', name: 'base', hint: 'Aceita 127.0.0.1, localhost ou vazio para usar a mesma origem desta página.', input: html`<div class="inp"><input id="f-base" name="base" type="text" inputmode="url" spellcheck="false" autocapitalize="off" value="${prefs.get('apiBase')}" /></div>` })}${field({ label: 'Tempo limite', name: 'timeout', input: numberInput({ name: 'timeout', value: prefs.get('apiTimeoutMs') / 1000, min: 1, max: 60, unit: 's' }) })}
          <p class="form-e" role="alert" data-err></p>
          <p data-probe role="status"></p>
          <div class="form-f">
            ${btn('Salvar endereço', { kind: 'primary', type: 'submit' })}${btn('Testar conexão', { act: 'probe', ic: 'plug' })}
          </div>
          <p class="cap">Não digite chaves nem senhas aqui. Credenciais ficam no backend.</p>
        </form>`,
      }),
      cell({
        title: 'Cenário da demonstração',
        span: 6,
        prov: false,
        note: 'Muda só os dados sintéticos. Nada é alterado no sistema.',
        body: radios(
          'demoScenario',
          DEMO_SCENARIOS.map((s) => ({ ...s, disabled: api() })),
        ),
      }),
      cell({
        title: 'Inspecionar estados',
        span: 6,
        prov: false,
        note: 'Força um estado em todas as telas para conferir como elas se comportam. Só no modo demonstrativo; volta ao normal ao recarregar.',
        body: html`<div class="opts" role="radiogroup">
          ${[
            ['', 'Normal', 'Dados demonstrativos'],
            ['loading', 'Carregando', ''],
            ['empty', 'Dados indisponíveis', ''],
            ['error', 'Erro', ''],
            ['disconnected', 'Backend desconectado', ''],
            ['not_implemented', 'Módulo não implementado', ''],
          ].map(
            ([id, l, n]) =>
              html`<label class="opt"
                ><input
                  type="radio"
                  name="forced"
                  value="${id}"
                  ${(session.get('forcedStatus') ?? '') === id ? html`checked` : ''}
                  ${api() ? html`disabled` : ''}
                /><span><b>${l}</b>${n ? html`<small>${n}</small>` : ''}</span></label
              >`,
          )}
        </div>`,
      }),
    ),
  );
  const form = $('form', body);
  const err = $('[data-err]', body);
  const out = $('[data-probe]', body);
  const read = () => {
    const c = checkBase(form.base.value);
    const t = Number(form.timeout.value);
    const m = !c.ok ? c.reason : !(t >= 1 && t <= 60) ? 'O tempo limite precisa ficar entre 1 e 60 segundos.' : '';
    err.textContent = m;
    return m ? null : { apiBase: form.base.value.trim() === '' ? '' : c.url, apiTimeoutMs: Math.round(t * 1000) };
  };
  on(
    body,
    'submit',
    'form',
    (e) => {
      e.preventDefault();
      const v = read();
      if (!v) return;
      prefs.set(v);
      form.base.value = v.apiBase;
      toast('Endereço salvo neste navegador.');
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-act="probe"]',
    async (_, b) => {
      const v = read();
      if (!v) return;
      b.disabled = true;
      setHTML(out, markText('Procurando o backend', 'mute'));
      const r = await probe({ base: v.apiBase, timeoutMs: v.apiTimeoutMs });
      b.disabled = false;
      if (signal.aborted) return;
      setHTML(
        out,
        html`${markText(r.message, r.state === 'connected' ? 'accent' : 'neg')}${r.detail ? html`<small class="mute wrap">${r.detail}</small>` : ''}${r.state === 'disconnected' ? html`<p class="cap">O núcleo ainda não tem API HTTP. Veja os contratos em <a href="#/sistema/contratos">System Monitor</a>.</p>` : ''}`,
      );
    },
    signal,
  );
  on(
    body,
    'change',
    '[name="forced"]',
    (_, i) => {
      session.set({ forcedStatus: i.value || null });
      toast(i.value ? 'Estado simulado ativo. A faixa no topo volta ao normal.' : 'Dados demonstrativos de volta.');
    },
    signal,
  );
}

function mountIntegrations(body, { q, signal }) {
  const off = (r) => markText(r, 'mute');
  setHTML(
    body,
    deck(
      cell({
        title: 'Integrações',
        prov: false,
        flush: true,
        note: 'Credenciais e provedores são configurados no backend. Aqui você só vê a situação.',
        body: table({
          rows: [
            ['API HTTP local', 'Ligação entre o núcleo e esta interface', off('Contrato planejado')],
            [
              'Binance, dados públicos',
              'Candles usados pelo Market Data Feed',
              markText('Existe no núcleo, fora desta interface', 'pos'),
            ],
            ['Provedor de modelo de linguagem', 'Conversa e relatórios do AI Core', off('Não configurado')],
            ['Modelo de embeddings', 'Busca semântica do acervo', off('Não configurado')],
            ['Notificações externas', 'Alertas fora do navegador', off('Não planejado nesta versão')],
            ['Corretora com execução real', 'Envio de ordens', markText('Desativado por decisão', 'neg')],
          ],
          cols: [
            { label: 'Integração', lead: true, get: (x) => x[0] },
            { label: 'Para que serve', full: true, get: (x) => x[1] },
            { label: 'Situação', full: true, get: (x) => x[2] },
          ],
        }),
      }),
      cell({
        title: 'Modelos de IA',
        slot: 'm',
        flush: true,
        note: 'A troca de modelo ativo depende de contrato futuro no backend. Por isso não há seletor aqui.',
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
          { label: 'Modelo', lead: true, get: (m) => m.name },
          { label: 'Função', get: (m) => m.role ?? '–' },
          { label: 'Em uso', get: (m) => (m.active ? 'Sim' : 'Não') },
          { label: 'Estado', get: (m) => mark('modelo', m.state) },
        ],
      }),
    { signal },
  );
}

function mountModules(body, { signal }) {
  const paint = () => {
    const h = prefs.get('hiddenModules');
    setHTML(
      body,
      deck(
        cell({
          title: 'Áreas visíveis',
          prov: false,
          note: 'Esconder uma área muda só o menu deste navegador. O módulo correspondente no núcleo não é ligado nem desligado.',
          body: html`<div class="opts two">
            ${PAGES.map(
              (p) =>
                html`<label class="opt"
                  ><input
                    type="checkbox"
                    value="${p.id}"
                    data-mod
                    ${h.includes(p.id) ? '' : html`checked`}
                    ${p.required ? html`disabled` : ''}
                  />${icon(p.icon)}<span
                    ><b>${p.label}</b><small>${p.required ? 'Sempre visível' : p.hint}</small></span
                  ></label
                >`,
            )}
          </div>`,
        }),
        cell({
          title: 'Módulos do núcleo',
          prov: false,
          flush: true,
          body: table({
            rows: MODULES.filter((m) => m.code !== 'planned'),
            cols: [
              { label: 'Módulo', lead: true, get: (m) => m.name },
              { label: 'Função', full: true, get: (m) => html`<span class="sub">${m.role}</span>` },
              {
                label: 'Controle por esta interface',
                full: true,
                get: () => markText('Indisponível, por projeto', 'mute'),
              },
            ],
          }),
        }),
      ),
    );
  };
  paint();
  on(
    body,
    'change',
    '[data-mod]',
    (_, i) => {
      const h = new Set(prefs.get('hiddenModules'));
      if (i.checked) h.delete(i.value);
      else h.add(i.value);
      const patch = { hiddenModules: [...h] };
      if (h.has(prefs.get('home'))) patch.home = 'dashboard';
      prefs.set(patch);
    },
    signal,
  );
}

function mountGeneral(body, { signal }) {
  const paint = () => {
    setHTML(
      body,
      deck(
        cell({
          title: 'Preferências',
          span: 6,
          prov: false,
          body: html`<div class="form">
            ${field({ label: 'Tela inicial', name: 'home', input: select({ name: 'home', value: prefs.get('home'), options: PAGES.filter((p) => !prefs.get('hiddenModules').includes(p.id)).map((p) => ({ id: p.id, label: p.label })) }) })}
            <div>
              <span class="lbl">Fuso horário</span>
              <div class="gap-s">
                ${radios('timezone', [
                  { id: 'UTC', label: 'UTC', note: 'Mesmo relógio do núcleo. O limite diário zera à meia-noite UTC.' },
                  { id: 'local', label: 'Horário do aparelho', note: Intl.DateTimeFormat().resolvedOptions().timeZone },
                ])}
              </div>
            </div>
          </div>`,
        }),
        cell({
          title: 'Dados neste navegador',
          span: 6,
          body: html`${facts([
              ['Rascunhos de estratégia', F.int(drafts.list().length)],
              ['Execuções de backtest', F.int(runs.list().length)],
              ['Conversas', F.int(threads.list().length)],
              ['Consultas ao acervo', F.int(queries.list().length)],
            ])}
            <p class="cap">
              Nenhum dado financeiro, chave ou senha é gravado. Limpar os dados do navegador apaga estes registros.
            </p>
            <div class="form-f gap-t">
              ${btn('Exportar', { act: 'export', ic: 'download' })}${btn('Apagar registros', { act: 'wipe', kind: 'danger', ic: 'trash' })}${btn('Restaurar preferências', { act: 'reset', kind: 'ghost', ic: 'refresh' })}
            </div>`,
        }),
      ),
    );
    setHTML(body.querySelectorAll('.cell')[1].querySelector('[data-prov]'), provTag('LOCAL'));
  };
  paint();
  on(
    body,
    'change',
    '#f-home',
    (_, s) => {
      prefs.set({ home: s.value });
      toast('Tela inicial salva.');
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-act="export"]',
    () => {
      download(
        'invest-ai_dados-locais.json',
        JSON.stringify(
          {
            exportado_em: new Date().toISOString(),
            procedencia: 'LOCAL',
            preferencias: prefs.get(),
            rascunhos: drafts.list(),
            execucoes: runs.list(),
            conversas: threads.list(),
            consultas: queries.list(),
          },
          null,
          2,
        ),
        'application/json',
      );
      toast('Dados locais exportados.');
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-act="wipe"]',
    async () => {
      if (
        await confirmDialog({
          title: 'Apagar registros locais',
          text: 'Rascunhos, execuções, conversas e consultas serão apagados deste navegador. As preferências ficam. Não há como desfazer.',
          confirm: 'Apagar',
          danger: true,
        })
      ) {
        clearLocalRecords();
        toast('Registros locais apagados.');
        paint();
      }
    },
    signal,
  );
  on(
    body,
    'click',
    '[data-act="reset"]',
    async () => {
      if (
        await confirmDialog({
          title: 'Restaurar preferências',
          text: 'Tema, tela inicial, fonte de dados e módulos visíveis voltam ao padrão. Seus registros ficam.',
          confirm: 'Restaurar',
        })
      ) {
        resetPrefs();
        toast('Preferências restauradas.');
        paint();
      }
    },
    signal,
  );
}

function mountAbout(body, { signal }) {
  setHTML(
    body,
    deck(
      cell({
        title: 'Baixar o aplicativo',
        prov: false,
        note: 'Um arquivo zip com a interface inteira, montado agora neste aparelho. Serve para instalar em outro celular ou guardar uma cópia.',
        body: html`<div class="form-f">${btn('Baixar zip', { kind: 'primary', act: 'zip', ic: 'download' })}</div>
          <p class="cap gap-t" role="status" data-zip>
            ${PACKAGE_COUNT} arquivos. Não inclui o núcleo Python nem os seus rascunhos.
          </p>`,
      }),
      cell({
        title: 'Instalação',
        span: 6,
        prov: false,
        body: facts(
          [
            ['Interface', `${APP.name} ${APP.surface} ${APP.version}`],
            ['Núcleo de referência', `${APP.coreVersion}, commit ${APP.coreCommit}`],
            ['Endereço desta página', location.origin],
            ['Origem dos dados', prefs.get('dataMode') === 'demo' ? 'Demonstração' : 'Backend local'],
            ['Execução real', html`<span class="t-neg">Desativada</span>`],
          ],
          'rows',
        ),
      }),
      cell({
        title: 'Iniciar no Termux',
        span: 6,
        prov: false,
        body: html`<pre class="formula" data-cmd>
cd ~/invest-ai/frontend
python -m http.server 8080 --bind 127.0.0.1</pre>
          <p class="cap">
            Depois abra http://127.0.0.1:8080 no navegador do celular. Para encerrar, use Ctrl + C no Termux.
          </p>
          <div class="form-f gap-t">
            ${btn('Copiar comando', { act: 'cmd', ic: 'copy' })}<a class="btn ghost" href="#/conhecimento?item=d-termux"
              >${icon('file')}<span>Instruções completas</span></a
            >
          </div>`,
      }),
      cell({
        title: 'Componentes e licenças',
        prov: false,
        flush: true,
        body: table({
          rows: [
            ['Archivo', 'Fonte, incluída na pasta assets', 'SIL Open Font License 1.1'],
            ['Tabler Icons', 'Ícones, em um único arquivo SVG', 'MIT'],
            ['Bibliotecas JavaScript', 'Nenhuma', '–'],
          ],
          cols: [
            { label: 'Componente', lead: true, get: (x) => x[0] },
            { label: 'Uso', get: (x) => x[1] },
            { label: 'Licença', get: (x) => x[2] },
          ],
        }),
      }),
    ),
  );
  on(
    body,
    'click',
    '[data-act="zip"]',
    async (_, b) => {
      const out = $('[data-zip]', body);
      const say = (text, bad = false) => {
        out.textContent = text;
        out.classList.toggle('t-neg', bad);
      };
      b.disabled = true;
      say('Preparando o pacote.');
      try {
        const zip = await buildPackage({
          signal,
          onProgress: (n, total) => say(`Lendo os arquivos: ${n} de ${total}.`),
        });
        if (signal.aborted) return;
        download(PACKAGE_NAME, zip);
        say(`${PACKAGE_NAME}, ${F.int(Math.round(zip.size / 1024))} KB. Procure na pasta de downloads do aparelho.`);
      } catch (e) {
        if (!signal.aborted) say(e.message, true);
      } finally {
        b.disabled = false;
      }
    },
    signal,
  );
  on(body, 'click', '[data-act="cmd"]', async () => {
    try {
      await navigator.clipboard.writeText($('[data-cmd]', body).textContent);
      toast('Comando copiado.');
    } catch {
      toast('O navegador bloqueou a cópia. Selecione o texto manualmente.', 'warn');
    }
  });
}

export default {
  mount(root, { params, signal }) {
    const tab = TABS.some((t) => t.id === params[0]) ? params[0] : '';
    root.innerHTML = String(
      html`${pageHead({ title: 'Configurações', lead: 'Tudo aqui vale só para este navegador. Nenhuma opção muda o núcleo, os limites de risco ou a conta simulada.' })}${tabs('configuracoes', TABS, tab)}
        <div data-body></div>`,
    );
    const body = $('[data-body]', root);
    on(
      body,
      'change',
      '[data-pref]',
      (_, i) => {
        const k = i.dataset.pref;
        prefs.set({ [k]: i.value });
        if (k === 'demoScenario') toast(`Cenário: ${DEMO_SCENARIOS.find((s) => s.id === i.value).label}.`);
      },
      signal,
    );
    ({
      '': mountLook,
      dados: mountData,
      integracoes: mountIntegrations,
      modulos: mountModules,
      geral: mountGeneral,
      sobre: mountAbout,
    })[tab](body, { q: (id, p) => query(id, p, { signal }), signal });
  },
};
