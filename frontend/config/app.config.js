/** Configuração estática da aplicação. Nenhum segredo pode entrar neste arquivo. */

export const APP = Object.freeze({
  name: 'INVEST AI',
  surface: 'COMMAND CENTER',
  version: '1.1.0',
  /** Commit do núcleo usado como referência para contratos e espelhos de configuração. */
  coreCommit: '2fe868c',
  coreVersion: '0.1.0',
});

export const DATA_MODES = Object.freeze({
  DEMO: 'demo',
  API: 'api',
});

/** Prefixo planejado para a API HTTP local (docs/CONTRATOS_API.md). */
export const API_PREFIX = '/api/v1';

export const DEFAULT_PREFS = Object.freeze({
  dataMode: DATA_MODES.DEMO,
  apiBase: 'http://127.0.0.1:8000',
  apiTimeoutMs: 8000,
  theme: 'abissal',
  density: 'confortavel',
  text: 'normal',
  motion: 'sistema',
  timezone: 'UTC',
  home: 'dashboard',
  hiddenModules: [],
  demoScenario: 'normal',
});

/**
 * Só preferências desta lista são gravadas no navegador.
 * Credenciais, chaves e dados financeiros nunca entram aqui.
 */
export const PERSISTED_PREFS = Object.freeze(Object.keys(DEFAULT_PREFS));

export const DEMO_SCENARIOS = Object.freeze([
  { id: 'normal', label: 'Operação normal', note: 'Conta dentro dos limites, com posição simulada aberta.' },
  {
    id: 'limite-diario',
    label: 'Limite diário atingido',
    note: 'Perda do dia consumiu 1% do capital. O Risk Gate bloqueia novas entradas.',
  },
  {
    id: 'exposicao-maxima',
    label: 'Exposição no teto',
    note: 'Posições abertas ocupam 20% do capital. O Risk Gate bloqueia novas entradas.',
  },
]);
