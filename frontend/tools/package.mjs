/**
 * Uso do desenvolvedor, com Node.js 20 ou mais novo: node tools/package.mjs
 * Atualiza config/package-files.js e grava o zip em ../entrega/.
 */
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, relative, resolve, sep } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const SKIP = new Set(['node_modules', '__pycache__']);

export function listFiles(dir = ROOT) {
  return readdirSync(dir, { withFileTypes: true })
    .filter((e) => !SKIP.has(e.name))
    .flatMap((e) => (e.isDirectory() ? listFiles(join(dir, e.name)) : [relative(ROOT, join(dir, e.name))]))
    .map((p) => p.split(sep).join('/'))
    .sort();
}

if (import.meta.url === pathToFileURL(process.argv[1]).href) {
  const files = [...new Set([...listFiles(), 'config/package-files.js'])].sort();
  writeFileSync(
    join(ROOT, 'config/package-files.js'),
    `/** Gerado por tools/package.mjs. Não edite à mão. */\nexport const PACKAGE_FILES = Object.freeze([\n${files.map((f) => `  '${f}',\n`).join('')}]);\n`,
  );
  const { APP } = await import('../config/app.config.js');
  const { createZip } = await import('../assets/js/lib/zip.js');
  const zip = await createZip(
    files.map((f) => ({ name: `frontend/${f}`, bytes: new Uint8Array(readFileSync(join(ROOT, f))) })),
  );
  const out = join(ROOT, '..', 'entrega', `invest-ai-command-center-${APP.version}.zip`);
  mkdirSync(dirname(out), { recursive: true });
  writeFileSync(out, new Uint8Array(await zip.arrayBuffer()));
  console.log(`${files.length} arquivos, ${zip.size} bytes: ${relative(process.cwd(), out)}`);
}
