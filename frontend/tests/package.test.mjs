/** Pacote zip: lista de arquivos, formato e falhas. */
import { test, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { APP } from '../config/app.config.js';
import { PACKAGE_FILES } from '../config/package-files.js';
import { createZip } from '../assets/js/lib/zip.js';
import { buildPackage, PACKAGE_NAME } from '../services/package.js';
import { listFiles } from '../tools/package.mjs';
import { readZip } from './zip.mjs';

const real = { fetch: globalThis.fetch, stream: globalThis.CompressionStream };
afterEach(() => {
  globalThis.fetch = real.fetch;
  globalThis.CompressionStream = real.stream;
});
const disk = (f) => readFileSync(new URL(`../${f}`, import.meta.url));
const buffer = async (blob) => Buffer.from(await blob.arrayBuffer());

test('a lista do pacote é igual aos arquivos da pasta', () => {
  assert.deepEqual([...PACKAGE_FILES], listFiles(), 'rode: node tools/package.mjs');
});

test('README usa o nome do pacote desta versão', () => {
  const names = [
    ...disk('README.md')
      .toString()
      .matchAll(/invest-ai-command-center-[\d.]+\.zip/g),
  ].map((m) => m[0]);
  assert.ok(names.length);
  for (const n of names) assert.equal(n, PACKAGE_NAME);
  assert.ok(PACKAGE_NAME.includes(APP.version));
});

test('o zip preserva nomes com acento, arquivo vazio e binário, com e sem compressão', async () => {
  const entries = [
    { name: 'frontend/ação.txt', bytes: new TextEncoder().encode('olá '.repeat(500)) },
    { name: 'frontend/vazio', bytes: new Uint8Array() },
    { name: 'frontend/b.bin', bytes: Uint8Array.from({ length: 999 }, (_, i) => (i * 7919) % 256) },
  ];
  for (const native of [true, false]) {
    if (!native) globalThis.CompressionStream = undefined;
    const got = readZip(await buffer(await createZip(entries)));
    assert.deepEqual(
      [...got.keys()],
      entries.map((e) => e.name),
    );
    for (const e of entries) assert.ok(got.get(e.name).equals(Buffer.from(e.bytes)), e.name);
  }
});

test('o pacote contém cada arquivo sem alteração', async () => {
  globalThis.fetch = async (f) => new Response(disk(f));
  const got = readZip(await buffer(await buildPackage()));
  assert.equal(got.size, PACKAGE_FILES.length);
  for (const f of PACKAGE_FILES) assert.ok(got.get(`frontend/${f}`).equals(disk(f)), f);
});

test('arquivo ausente ou servidor parado gera aviso, nunca um zip incompleto', async () => {
  globalThis.fetch = async (f) => (f === 'README.md' ? new Response('', { status: 404 }) : new Response(disk(f)));
  await assert.rejects(buildPackage(), /incompleta\. Falta: README\.md\./);
  let after = 0;
  let failed = false;
  globalThis.fetch = async (f) => {
    if (f === PACKAGE_FILES[0]) throw new TypeError('Failed to fetch');
    await new Promise((r) => {
      setTimeout(r, 5);
    });
    return new Response(disk(f));
  };
  const onProgress = () => {
    if (failed) after += 1;
  };
  await assert.rejects(buildPackage({ onProgress }), /parou de responder/);
  failed = true;
  await new Promise((r) => {
    setTimeout(r, 60);
  });
  assert.equal(after, 0, 'o progresso não pode continuar depois da falha');
});
