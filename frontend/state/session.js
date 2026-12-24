import { createStore } from './store.js';

/** Estado volátil da sessão: conexão e estado forçado para inspeção visual. */
export const session = createStore({
  /** 'demo' | 'checking' | 'connected' | 'disconnected' | 'error' */
  connection: 'demo',
  connectionDetail: null,
  lastCheck: null,
  health: null,
  /** null ou um status de services/resource.js. Só tem efeito no modo demonstrativo. */
  forcedStatus: null,
});
