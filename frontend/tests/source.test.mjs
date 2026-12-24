/** Regras verificadas no próprio código-fonte da interface. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync, existsSync } from 'node:fs';
import { dirname, join, relative, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { ENDPOINTS } from '../config/endpoints.js';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const walk = (d) =>
  readdirSync(d, { withFileTypes: true }).flatMap((e) =>
    e.isDirectory() ? (['tests', 'node_modules'].includes(e.name) ? [] : walk(join(d, e.name))) : [join(d, e.name)],
  );
const files = walk(ROOT);
const read = (f) => readFileSync(f, 'utf8');
const js = files.filter((f) => f.endsWith('.js'));
const code = files.filter((f) => /\.(js|css|html)$/.test(f));
const rel = (f) => relative(ROOT, f);

test('todo import aponta para um arquivo que existe', () => {
  for (const f of js)
    for (const [, path] of read(f).matchAll(/(?:from|import)\s*\(?\s*'(\.[^']+)'/g))
      assert.ok(existsSync(resolve(dirname(f), path)), `${rel(f)}: ${path}`);
});

test('todo ícone usado existe no sprite', () => {
  const ids = new Set([...read(join(ROOT, 'assets/icons/sprite.svg')).matchAll(/id="([^"]+)"/g)].map((m) => m[1]));
  for (const f of js)
    for (const [, name] of read(f).matchAll(/(?:\bicon\(|\bic: |\bicon: )'([a-z-]+)'/g))
      assert.ok(ids.has(name), `${rel(f)}: ${name}`);
});

test('nenhum recurso externo obrigatório, estilo embutido ou código dinâmico', () => {
  for (const f of code) {
    const s = read(f);
    assert.doesNotMatch(s, /@import|url\(["']?https?:|src="https?:|\beval\(|new Function\(|document\.write/, rel(f));
    if (/\.(js|html)$/.test(f)) assert.doesNotMatch(s, /\sstyle="|<style/, rel(f));
  }
});

test('só o cliente HTTP e a leitura de arquivos locais usam rede', () => {
  const users = js
    .filter((f) => /\bfetch\(|XMLHttpRequest|WebSocket|EventSource|sendBeacon|fetchImpl/.test(read(f)))
    .map(rel)
    .sort();
  assert.deepEqual(users, [
    'pages/knowledge.js',
    'services/diagnostics.js',
    'services/http-client.js',
    'services/package.js',
  ]);
});

test('páginas e componentes não importam dados demonstrativos diretamente', () => {
  const direct = js.filter((f) => /^(pages|components)\//.test(rel(f)) && /demo\/(?!provider)/.test(read(f)));
  assert.deepEqual(direct.map(rel), []);
});

test('nenhuma credencial no código', () => {
  for (const f of code)
    assert.doesNotMatch(read(f), /(api[_-]?key|secret|password|token)\s*[:=]\s*['"][^'"]{6,}/i, rel(f));
});

test('a documentação cobre todos os contratos e os documentos citados existem', () => {
  const doc = read(join(ROOT, 'docs/CONTRATOS_API.md'));
  for (const e of ENDPOINTS) assert.ok(doc.includes(`${e.method} ${e.path}`), `${e.method} ${e.path}`);
  for (const f of ['README.md', 'LICENCAS.md', 'docs/ARQUITETURA.md', 'docs/ESTADO.md', 'docs/TESTES.md'])
    assert.ok(existsSync(join(ROOT, f)), f);
});
