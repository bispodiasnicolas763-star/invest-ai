/**
 * Cliente HTTP da API local. Regras de segurança:
 *  - só fala com a mesma origem ou com loopback (127.0.0.1 ou localhost);
 *  - só aceita endpoints do registro config/endpoints.js, com o método declarado;
 *  - recusa caminhos de execução financeira, mesmo que alguém os acrescente ao registro;
 *  - não envia cookies, credenciais nem chaves.
 */
import { API_PREFIX } from '../config/app.config.js';
import { STATUS, failure } from './resource.js';

const FORBIDDEN =
  /(^|[/._-])(orders?|ordem|ordens|execut\w*|trades?|buy|sell|override|bypass|withdraw\w*|transfer\w*)([/._-]|$)/i;
const LOOPBACK = new Set(['127.0.0.1', 'localhost']);

export function checkBase(base, origin = globalThis.location?.origin) {
  const value = String(base ?? '').trim();
  if (value === '') return { ok: true, url: origin ?? '' };
  let u;
  try {
    u = new URL(value);
  } catch {
    return { ok: false, reason: 'Endereço inválido. Exemplo: http://127.0.0.1:8000' };
  }
  if (!['http:', 'https:'].includes(u.protocol)) return { ok: false, reason: 'Use http:// ou https://.' };
  if (u.username || u.password) return { ok: false, reason: 'Não inclua usuário ou senha no endereço.' };
  if (u.origin !== origin && !LOOPBACK.has(u.hostname))
    return { ok: false, reason: 'Por segurança, só 127.0.0.1, localhost ou a própria origem são aceitos.' };
  return { ok: true, url: u.origin };
}

export function assertAllowed(ep) {
  if (!ep) throw new Error('Endpoint fora do registro.');
  if (!['GET', 'POST'].includes(ep.method)) throw new Error(`Método não permitido: ${ep.method}.`);
  if (FORBIDDEN.test(ep.path)) throw new Error(`Caminho de execução financeira recusado: ${ep.path}.`);
}

function buildURL(base, ep, params) {
  const url = new URL(API_PREFIX + ep.path, `${base}/`);
  if (ep.method === 'GET')
    for (const [k, v] of Object.entries(params ?? {})) if (v !== undefined && v !== null) url.searchParams.set(k, v);
  return url;
}

/** Devolve {body} em caso de sucesso ou {failure} já traduzida para um estado da interface. */
export async function call(ep, params, { base, timeoutMs, signal, fetchImpl = globalThis.fetch }) {
  assertAllowed(ep);
  const checked = checkBase(base);
  if (!checked.ok) return { failure: failure(STATUS.ERROR, checked.reason, null, ep.id) };

  const ctl = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    ctl.abort();
  }, timeoutMs);
  const relay = () => ctl.abort();
  if (signal?.aborted) ctl.abort();
  signal?.addEventListener('abort', relay, { once: true });

  try {
    const res = await fetchImpl(buildURL(checked.url, ep, params), {
      method: ep.method,
      signal: ctl.signal,
      credentials: 'omit',
      cache: 'no-store',
      referrerPolicy: 'no-referrer',
      redirect: 'error',
      headers: { Accept: 'application/json', ...(ep.method === 'POST' ? { 'Content-Type': 'application/json' } : {}) },
      body: ep.method === 'POST' ? JSON.stringify(params ?? {}) : undefined,
    });
    if (res.status === 404 || res.status === 501)
      return {
        failure: failure(
          STATUS.NOT_IMPLEMENTED,
          'O backend respondeu, mas ainda não oferece este recurso.',
          `${ep.method} ${API_PREFIX}${ep.path}: HTTP ${res.status}`,
          ep.id,
        ),
      };
    if (res.status === 204) return { body: { meta: {}, data: null } };
    if (!res.ok) {
      let msg = '';
      try {
        msg = (await res.json())?.error?.message ?? '';
      } catch {
        /* corpo não é JSON */
      }
      return {
        failure: failure(
          STATUS.ERROR,
          msg || 'O backend recusou ou não conseguiu atender o pedido.',
          `${ep.method} ${API_PREFIX}${ep.path}: HTTP ${res.status}`,
          ep.id,
        ),
      };
    }
    let body;
    try {
      body = await res.json();
    } catch {
      return {
        failure: failure(
          STATUS.ERROR,
          'O backend enviou uma resposta que não é JSON.',
          `${API_PREFIX}${ep.path}`,
          ep.id,
        ),
      };
    }
    if (!body || typeof body !== 'object' || !('data' in body))
      return {
        failure: failure(
          STATUS.ERROR,
          'Resposta fora do contrato: falta o campo "data".',
          `${API_PREFIX}${ep.path}`,
          ep.id,
        ),
      };
    return { body };
  } catch (error) {
    if (signal?.aborted) return { aborted: true };
    if (timedOut)
      return {
        failure: failure(
          STATUS.ERROR,
          `O backend não respondeu em ${Math.round(timeoutMs / 1000)} s.`,
          `${API_PREFIX}${ep.path}`,
          ep.id,
        ),
      };
    return {
      failure: failure(
        STATUS.DISCONNECTED,
        'Não foi possível alcançar o backend local.',
        `${checked.url}${API_PREFIX}${ep.path}: ${error.message}`,
        ep.id,
      ),
    };
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener('abort', relay);
  }
}
