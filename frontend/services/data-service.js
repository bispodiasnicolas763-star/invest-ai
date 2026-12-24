/**
 * Ponto único de acesso a dados. As páginas chamam query(id, params) e recebem um
 * Resource; não sabem se a origem é demonstrativa ou a API.
 * No modo API uma falha nunca é substituída por dado demonstrativo.
 */
import { endpoint } from '../config/endpoints.js';
import { DATA_MODES } from '../config/app.config.js';
import { prefs } from '../state/preferences.js';
import { session } from '../state/session.js';
import { log } from '../state/journal.js';
import { adapt, ContractError } from '../adapters/ui-adapter.js';
import { STATUS, ready, failure, isEmpty, provenanceOf } from './resource.js';
import { call } from './http-client.js';

export const isDemo = () => prefs.get('dataMode') === DATA_MODES.DEMO;

const FORCED = {
  [STATUS.EMPTY]: 'Estado simulado: o backend respondeu sem registros.',
  [STATUS.ERROR]: 'Estado simulado: o backend respondeu com erro.',
  [STATUS.DISCONNECTED]: 'Estado simulado: backend fora do ar.',
  [STATUS.NOT_IMPLEMENTED]: 'Estado simulado: recurso ainda não oferecido pelo backend.',
};

function finish(id, body, params) {
  try {
    const { data = null, meta = {} } = body;
    if (isEmpty(data)) return failure(STATUS.EMPTY, 'Nenhum registro para mostrar.', null, id);
    return ready(adapt(id, data, params), provenanceOf(meta?.provenance), { generatedAt: meta?.generated_at ?? null });
  } catch (error) {
    if (!(error instanceof ContractError)) throw error;
    log('erro', 'adaptador', error.message, id);
    return failure(STATUS.ERROR, 'Os dados recebidos não seguem o contrato esperado.', error.message, id);
  }
}

async function fromDemo(id, params, signal) {
  const forced = session.get('forcedStatus');
  if (forced === STATUS.LOADING)
    return new Promise((resolve) => signal?.addEventListener('abort', () => resolve(null), { once: true }));
  if (forced) return failure(forced, FORCED[forced], `${endpoint(id).method} /api/v1${endpoint(id).path}`, id);
  const { demoRequest, selectScenario } = await import('../demo/provider.js');
  try {
    selectScenario(prefs.get('demoScenario'));
    return finish(id, await demoRequest(id, params), params);
  } catch (error) {
    if (error.code === 'NOT_IMPLEMENTED') return failure(STATUS.NOT_IMPLEMENTED, error.message, null, id);
    log('erro', 'demonstração', `${id}: ${error.message}`);
    return failure(STATUS.ERROR, error.message, null, id);
  }
}

/** Resolve com um Resource, ou null se a página foi abandonada. */
export async function query(id, params = {}, { signal } = {}) {
  const ep = endpoint(id);
  if (!ep) throw new Error(`Endpoint fora do registro: ${id}`);
  if (isDemo()) {
    const r = await fromDemo(id, params, signal);
    return signal?.aborted ? null : r;
  }
  const started = performance.now();
  const out = await call(ep, params, { base: prefs.get('apiBase'), timeoutMs: prefs.get('apiTimeoutMs'), signal });
  if (out.aborted || signal?.aborted) return null;
  const ms = Math.round(performance.now() - started);
  if (out.failure) {
    log(
      out.failure.status === STATUS.NOT_IMPLEMENTED ? 'aviso' : 'erro',
      'api',
      `${ep.method} ${ep.path}: ${out.failure.message}`,
      out.failure.detail,
    );
    return out.failure;
  }
  log('info', 'api', `${ep.method} ${ep.path} em ${ms} ms`);
  return finish(id, out.body, params);
}
