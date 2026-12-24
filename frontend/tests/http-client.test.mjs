/** Regras de segurança e tradução de falhas do cliente HTTP. Nenhuma rede é usada. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { checkBase, assertAllowed, call } from '../services/http-client.js';
import { ENDPOINTS, endpoint } from '../config/endpoints.js';
import { STATUS } from '../services/resource.js';

const ORIGIN = 'http://127.0.0.1:8080';
const reply = (status, body) => async () => ({
  status,
  ok: status >= 200 && status < 300,
  json: async () => {
    if (body === undefined) throw new Error('sem corpo');
    return body;
  },
});
const ask = (fetchImpl, extra = {}) =>
  call(endpoint('health'), {}, { base: 'http://127.0.0.1:8000', timeoutMs: 1000, fetchImpl, ...extra });

test('só aceita loopback ou a mesma origem', () => {
  for (const ok of ['', 'http://127.0.0.1:8000', 'http://localhost:9000', 'https://localhost', ORIGIN])
    assert.equal(checkBase(ok, ORIGIN).ok, true, ok);
  for (const bad of [
    'https://api.binance.com',
    'http://192.168.0.10:8000',
    'http://127.0.0.1.exemplo.com',
    'http://localhost.exemplo.com',
    'http://127.0.0.1@exemplo.com',
    'http://user:senha@127.0.0.1:8000',
    'file:///data',
    'javascript:alert(1)',
    'nada',
  ])
    assert.equal(checkBase(bad, ORIGIN).ok, false, bad);
});

test('recusa rotas de execução financeira e métodos de escrita', () => {
  for (const path of [
    '/orders',
    '/order/1',
    '/trade',
    '/trades/open',
    '/execute',
    '/execution',
    '/risk/override',
    '/bypass',
    '/withdraw',
    '/buy',
    '/sell',
  ])
    assert.throws(() => assertAllowed({ method: 'POST', path }), path);
  for (const method of ['PUT', 'PATCH', 'DELETE'])
    assert.throws(() => assertAllowed({ method, path: '/risk/limits' }), method);
  assert.throws(() => assertAllowed(undefined));
});

test('o registro não tem contrato de execução nem de mudança de limite', () => {
  ENDPOINTS.forEach(assertAllowed);
  assert.deepEqual(
    ENDPOINTS.filter((e) => e.method !== 'GET').map((e) => e.id),
    ['risk.evaluate', 'backtests.run', 'ai.message'],
  );
  assert.ok(ENDPOINTS.every((e) => e.status === 'PLANEJADO'));
  assert.equal(new Set(ENDPOINTS.map((e) => e.id)).size, ENDPOINTS.length);
});

test('não envia cookies e recusa redirecionamento', async () => {
  let seen;
  await ask(async (url, options) => {
    seen = { url: String(url), ...options };
    return { status: 200, ok: true, json: async () => ({ data: {} }) };
  });
  assert.equal(seen.url, 'http://127.0.0.1:8000/api/v1/health');
  assert.equal(seen.credentials, 'omit');
  assert.equal(seen.redirect, 'error');
  assert.ok(!Object.keys(seen.headers).some((h) => /auth|key|token|cookie/i.test(h)));
});

test('cada falha vira o estado certo', async () => {
  const status = async (f, extra) => (await ask(f, extra)).failure?.status;
  assert.equal(await status(reply(404)), STATUS.NOT_IMPLEMENTED);
  assert.equal(await status(reply(501)), STATUS.NOT_IMPLEMENTED);
  assert.equal(await status(reply(500)), STATUS.ERROR);
  assert.equal(await status(reply(200, { sem: 'data' })), STATUS.ERROR);
  assert.equal(await status(reply(200)), STATUS.ERROR);
  assert.equal(
    await status(async () => {
      throw new TypeError('Failed to fetch');
    }),
    STATUS.DISCONNECTED,
  );
  assert.equal(await status(() => new Promise(() => {}).then(() => {}), { base: 'https://exemplo.com' }), STATUS.ERROR);
  const slow = (_, { signal }) =>
    new Promise((_ok, no) => signal.addEventListener('abort', () => no(new Error('abort'))));
  assert.equal(await status(slow, { timeoutMs: 20 }), STATUS.ERROR);
  assert.equal((await ask(reply(422, { error: { message: 'Stop inválido.' } }))).failure.message, 'Stop inválido.');
});

test('sair da página cancela o pedido sem gerar erro', async () => {
  const ctl = new AbortController();
  const slow = (_, { signal }) =>
    new Promise((_ok, no) => signal.addEventListener('abort', () => no(new Error('abort'))));
  const p = ask(slow, { signal: ctl.signal });
  ctl.abort();
  assert.deepEqual(await p, { aborted: true });
});
