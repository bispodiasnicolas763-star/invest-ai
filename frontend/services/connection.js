import { prefs } from '../state/preferences.js';
import { session } from '../state/session.js';
import { log } from '../state/journal.js';
import { endpoint } from '../config/endpoints.js';
import { DATA_MODES } from '../config/app.config.js';
import { call } from './http-client.js';
import { STATUS } from './resource.js';

const POLL_MS = 20_000;
let timer = null;
let running = 0;

/** Consulta GET /health. "override" permite testar um endereço antes de salvar. */
export async function probe(override = {}) {
  const started = performance.now();
  const out = await call(
    endpoint('health'),
    {},
    {
      base: override.base ?? prefs.get('apiBase'),
      timeoutMs: Math.min(override.timeoutMs ?? prefs.get('apiTimeoutMs'), 5000),
    },
  );
  const ms = Math.round(performance.now() - started);
  if (out.failure)
    return {
      state: out.failure.status === STATUS.DISCONNECTED ? 'disconnected' : 'error',
      message: out.failure.message,
      detail: out.failure.detail,
      ms,
    };
  return { state: 'connected', message: `Backend respondeu em ${ms} ms`, detail: null, health: out.body.data, ms };
}

export async function refreshConnection() {
  clearTimeout(timer);
  if (prefs.get('dataMode') !== DATA_MODES.API) {
    session.set({ connection: 'demo', connectionDetail: null, health: null });
    return;
  }
  const token = ++running;
  if (session.get('connection') === 'demo') session.set({ connection: 'checking', connectionDetail: null });
  const before = session.get('connection');
  const r = await probe();
  if (token !== running || prefs.get('dataMode') !== DATA_MODES.API) return;
  session.set({ connection: r.state, connectionDetail: r.message, lastCheck: Date.now(), health: r.health ?? null });
  if (before !== r.state) log(r.state === 'connected' ? 'info' : 'aviso', 'conexão', r.message, r.detail);
  timer = setTimeout(() => {
    if (!document.hidden) refreshConnection();
  }, POLL_MS);
}

export function startConnection() {
  prefs.subscribe((_, keys) => {
    if (keys.includes('dataMode') || keys.includes('apiBase')) refreshConnection();
  });
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) refreshConnection();
  });
  refreshConnection();
}
