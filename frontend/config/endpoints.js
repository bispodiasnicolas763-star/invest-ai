/**
 * CONTRATOS PLANEJADOS. Nenhum destes endpoints existe no backend hoje.
 *
 * "origin" aponta a função do núcleo que já produz os dados, quando houver.
 * "adapter" é o nome registrado em adapters/ui-adapter.js.
 * O cliente HTTP só aceita endpoints desta lista, com o método declarado aqui.
 * Não há, por projeto, contrato de execução de ordens nem de alteração de limites.
 */
const e = (id, method, path, area, summary, origin = null) =>
  Object.freeze({ id, method, path, area, summary, origin, adapter: id, status: 'PLANEJADO' });

export const ENDPOINTS = Object.freeze([
  e('health', 'GET', '/health', 'sistema', 'Versão, modo e disponibilidade do núcleo', 'config/settings.py'),
  e('system.modules', 'GET', '/system/modules', 'sistema', 'Estado de cada módulo'),
  e('system.events', 'GET', '/system/events', 'sistema', 'Eventos e logs do backend'),
  e('system.resources', 'GET', '/system/resources', 'sistema', 'CPU, memória e disco do processo Python'),

  e(
    'account.summary',
    'GET',
    '/account',
    'conta',
    'Avaliação da conta virtual',
    'SimulationEngine.get_account_valuation',
  ),
  e(
    'account.equity',
    'GET',
    '/account/equity',
    'conta',
    'Histórico de patrimônio e drawdown',
    'SimulationEngine.get_equity_history',
  ),
  e(
    'account.positions',
    'GET',
    '/account/positions',
    'conta',
    'Posições simuladas abertas e encerradas',
    'tabela sim_positions',
  ),
  e('account.events', 'GET', '/account/events', 'conta', 'Aberturas e fechamentos simulados', 'tabela sim_events'),

  e(
    'markets.assets',
    'GET',
    '/markets/assets',
    'mercados',
    'Catálogo de ativos com última cotação',
    'markets/data_feed.py ASSETS',
  ),
  e(
    'markets.candles',
    'GET',
    '/markets/candles',
    'mercados',
    'Candles OHLCV por ativo e intervalo',
    'tabela market_candles',
  ),
  e(
    'analysis.latest',
    'GET',
    '/analysis/latest',
    'mercados',
    'Relatório da última varredura',
    'CentralOrchestrator.run_once',
  ),

  e('decisions.list', 'GET', '/decisions', 'decisoes', 'Decisões registradas e justificativas', 'tabela decisions'),

  e('risk.limits', 'GET', '/risk/limits', 'risco', 'Limites vigentes, somente leitura', 'config/settings.py'),
  e(
    'risk.state',
    'GET',
    '/risk/state',
    'risco',
    'Estado do Risk Gate e consumo dos limites',
    'RiskManager + SimulationEngine',
  ),
  e(
    'risk.decisions',
    'GET',
    '/risk/decisions',
    'risco',
    'Auditoria de aprovações e bloqueios',
    'tabela decisions, campo risk_assessment',
  ),
  e(
    'risk.evaluate',
    'POST',
    '/risk/evaluate',
    'risco',
    'Cálculo de dimensionamento sem efeito colateral',
    'RiskManager.evaluate',
  ),

  e('strategies.list', 'GET', '/strategies', 'pesquisa', 'Biblioteca de estratégias e versões'),
  e('strategies.experiments', 'GET', '/strategies/experiments', 'pesquisa', 'Histórico de avaliações por estratégia'),
  e('backtests.run', 'POST', '/backtests', 'pesquisa', 'Executa um backtest de pesquisa e devolve o resultado'),

  e('ai.models', 'GET', '/ai/models', 'ia', 'Modelos cadastrados e estado'),
  e('ai.threads', 'GET', '/ai/threads', 'ia', 'Histórico de conversas'),
  e('ai.reports', 'GET', '/ai/reports', 'ia', 'Relatórios analíticos produzidos'),
  e('ai.hypotheses', 'GET', '/ai/hypotheses', 'ia', 'Hipóteses de pesquisa e recomendações'),
  e('ai.message', 'POST', '/ai/messages', 'ia', 'Envia uma pergunta ao modelo ativo, resposta consultiva'),

  e('knowledge.items', 'GET', '/knowledge/items', 'conhecimento', 'Itens do acervo'),
  e('knowledge.search', 'GET', '/knowledge/search', 'conhecimento', 'Busca semântica por vetores'),
  e('knowledge.index', 'GET', '/knowledge/index', 'conhecimento', 'Estado da indexação'),

  e('learning.experiments', 'GET', '/learning/experiments', 'evolucao', 'Experimentos, evidências e vereditos'),
  e('learning.versions', 'GET', '/learning/versions', 'evolucao', 'Métricas por versão de estratégia'),
  e(
    'learning.criteria',
    'GET',
    '/learning/criteria',
    'evolucao',
    'Critérios de promoção e situação de cada estratégia',
  ),
  e('learning.changelog', 'GET', '/learning/changelog', 'evolucao', 'Registro de alterações'),
  e('learning.models', 'GET', '/learning/models', 'evolucao', 'Avaliações de modelos de IA'),
]);

const byId = new Map(ENDPOINTS.map((x) => [x.id, x]));
export const endpoint = (id) => byId.get(id);
