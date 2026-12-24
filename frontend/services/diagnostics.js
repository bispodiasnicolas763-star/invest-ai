/** Autodiagnóstico da interface. Cada item executa uma verificação de verdade neste navegador. */
import { ENDPOINTS } from '../config/endpoints.js';
import { hasAdapter } from '../adapters/ui-adapter.js';
import { checkBase, assertAllowed } from './http-client.js';
import { prefs } from '../state/preferences.js';
import { session } from '../state/session.js';
import { query, isDemo } from './data-service.js';
import { STATUS } from './resource.js';
import { probe } from './connection.js';

const SAMPLE = {
  'markets.candles': { asset: 'BTCUSDT', interval: '4h' },
  'risk.evaluate': { asset: 'BTCUSDT', entry: 60000, stop: 58800, side: 'LONG' },
  'backtests.run': {
    strategy_id: 'mm-rsi-nucleo',
    asset: 'BTCUSDT',
    interval: '4h',
    params: {},
    initial_capital: 1000,
    fee_rate: 0.001,
    slippage_rate: 0.0005,
  },
  'ai.message': { text: 'Explique o drawdown atual' },
  'knowledge.search': { q: 'risco' },
};
const ok = (detail) => ({ level: 'pos', detail });
const warn = (detail) => ({ level: 'warn', detail });
const bad = (detail) => ({ level: 'neg', detail });

export const CHECKS = [
  {
    group: 'Navegador',
    name: 'Canvas 2D',
    run: () =>
      document.createElement('canvas').getContext('2d') ? ok('Disponível') : bad('Os gráficos não vão aparecer'),
  },
  {
    group: 'Navegador',
    name: 'Consultas de contêiner',
    run: () =>
      CSS.supports('container-type: inline-size')
        ? ok('Disponível')
        : warn('Tabelas podem não empilhar. Atualize o navegador.'),
  },
  {
    group: 'Navegador',
    name: 'Armazenamento local',
    run: () => {
      try {
        localStorage.setItem('investai.t', '1');
        localStorage.removeItem('investai.t');
        return ok('Gravação permitida');
      } catch {
        return warn('Bloqueado. Preferências e rascunhos não serão mantidos.');
      }
    },
  },
  {
    group: 'Navegador',
    name: 'Fonte e ícones locais',
    run: async () => {
      const r = await Promise.all(
        ['assets/fonts/archivo-latin.woff2', 'assets/icons/sprite.svg'].map((u) => fetch(u).then((x) => x.ok)),
      );
      return r.every(Boolean) ? ok('Arquivos locais carregados') : bad('Arquivo ausente na pasta assets');
    },
  },
  {
    group: 'Navegador',
    name: 'Recursos externos',
    run: () => {
      const ext = performance
        .getEntriesByType('resource')
        .filter((e) => !e.name.startsWith(location.origin) && !e.name.includes('/api/v1/'));
      return ext.length ? warn(`${ext.length} recurso de outra origem`) : ok('Nenhum recurso externo carregado');
    },
  },
  {
    group: 'Segurança',
    name: 'Endereço externo recusado',
    run: () =>
      checkBase('https://exemplo.com').ok ? bad('Um endereço externo foi aceito') : ok('Só origem local é aceita'),
  },
  {
    group: 'Segurança',
    name: 'Rota de ordem recusada',
    run: () => {
      for (const path of ['/orders', '/trade', '/execute', '/risk/override']) {
        try {
          assertAllowed({ method: 'POST', path });
          return bad(`${path} foi aceita`);
        } catch {
          /* recusa esperada */
        }
      }
      return ok('Quatro rotas de execução testadas e recusadas');
    },
  },
  {
    group: 'Segurança',
    name: 'Contratos sem execução financeira',
    run: () => {
      ENDPOINTS.forEach(assertAllowed);
      const post = ENDPOINTS.filter((e) => e.method === 'POST').map((e) => e.id);
      return ok(`${ENDPOINTS.length} contratos; POST só em ${post.join(', ')}`);
    },
  },
  {
    group: 'Segurança',
    name: 'Execução informada pelo backend',
    run: async () => {
      const r = await query('health');
      if (r.status !== STATUS.READY) return warn('Backend sem resposta');
      return r.data.execution === 'DISABLED'
        ? ok(isDemo() ? 'DISABLED no dado demonstrativo' : 'DISABLED')
        : bad(`O backend informou execução ${r.data.execution}. Verifique o núcleo.`);
    },
  },
  {
    group: 'Dados',
    name: 'Adaptadores registrados',
    run: () => {
      const miss = ENDPOINTS.filter((e) => !hasAdapter(e.adapter));
      return miss.length
        ? bad(`Faltam: ${miss.map((e) => e.id).join(', ')}`)
        : ok(`${ENDPOINTS.length} de ${ENDPOINTS.length}`);
    },
  },
  {
    group: 'Dados',
    name: 'Respostas dentro do contrato',
    run: async () => {
      const c = {};
      const errs = [];
      for (const e of ENDPOINTS) {
        if (!isDemo() && e.method === 'POST') continue;
        const r = await query(e.id, SAMPLE[e.id] ?? {});
        c[r.status] = (c[r.status] ?? 0) + 1;
        if (r.status === STATUS.ERROR) errs.push(e.id);
        if (r.status === STATUS.DISCONNECTED) return warn('Backend desconectado');
      }
      const text = `${c.ready ?? 0} prontas, ${c.empty ?? 0} vazias, ${c.not_implemented ?? 0} não implementadas`;
      return errs.length ? bad(`Erro em ${errs.join(', ')}. ${text}`) : ok(text);
    },
  },
  {
    group: 'Dados',
    name: 'Conexão com o backend',
    run: async () => {
      if (isDemo()) return warn('Modo demonstrativo. Nenhuma conexão foi tentada.');
      const r = await probe();
      return r.state === 'connected' ? ok(r.message) : bad(`${r.message} (${prefs.get('apiBase') || location.origin})`);
    },
  },
  {
    group: 'Dados',
    name: 'Estado forçado',
    run: () => (session.get('forcedStatus') ? warn('Um estado simulado está ativo') : ok('Nenhum')),
  },
];

export async function runCheck(c) {
  try {
    return await c.run();
  } catch (e) {
    return bad(e.message);
  }
}
