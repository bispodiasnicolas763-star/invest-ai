/**
 * Servidores usados só nos testes de navegador.
 *  - staticServer: entrega a pasta frontend/, como "python -m http.server".
 *  - contractServer: responde aos contratos planejados com os dados demonstrativos, no
 *    formato bruto, para exercitar o modo API. Não é o backend do INVEST AI e não deve
 *    ser usado como se fosse: toda resposta sai com procedência DEMO.
 */
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';
import { ENDPOINTS } from '../../config/endpoints.js';
import { API_PREFIX } from '../../config/app.config.js';
import { demoRequest, selectScenario } from '../../demo/provider.js';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const TYPES = {
  '.html': 'text/html',
  '.js': 'text/javascript',
  '.css': 'text/css',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.woff2': 'font/woff2',
  '.md': 'text/markdown',
  '.webmanifest': 'application/manifest+json',
};

const listen = (server) =>
  new Promise((done) =>
    server.listen(0, '127.0.0.1', () => done({ server, url: `http://127.0.0.1:${server.address().port}` })),
  );

export const staticServer = () =>
  listen(
    createServer(async (req, res) => {
      const path = normalize(decodeURIComponent(new URL(req.url, 'http://x').pathname));
      try {
        const file = join(ROOT, path.endsWith('/') ? `${path}index.html` : path);
        const body = await readFile(file);
        res.writeHead(200, { 'Content-Type': `${TYPES[extname(file)] ?? 'application/octet-stream'}` });
        res.end(body);
      } catch {
        res.writeHead(404).end('404');
      }
    }),
  );

/** override: { [id do endpoint]: (res) => void } troca a resposta de um contrato. */
export async function contractServer(override = {}) {
  selectScenario('normal');
  const seen = [];
  const out = await listen(
    createServer(async (req, res) => {
      res.setHeader('Access-Control-Allow-Origin', req.headers.origin ?? '*');
      res.setHeader('Access-Control-Allow-Headers', 'Content-Type');
      if (req.method === 'OPTIONS') return res.writeHead(204).end();
      const url = new URL(req.url, 'http://x');
      seen.push({ method: req.method, path: url.pathname, cookie: req.headers.cookie });
      const ep = ENDPOINTS.find((e) => e.method === req.method && API_PREFIX + e.path === url.pathname);
      if (!ep) return res.writeHead(404).end();
      if (override[ep.id]) return override[ep.id](res);
      let params = Object.fromEntries([...url.searchParams].map(([k, v]) => [k, k === 'limit' ? Number(v) : v]));
      if (req.method === 'POST') {
        let text = '';
        for await (const chunk of req) text += chunk;
        params = JSON.parse(text);
      }
      try {
        const body = await demoRequest(ep.id, params);
        res.writeHead(200, { 'Content-Type': 'application/json' }).end(JSON.stringify(body));
      } catch (error) {
        res
          .writeHead(error.code === 'NOT_IMPLEMENTED' ? 501 : 422, { 'Content-Type': 'application/json' })
          .end(JSON.stringify({ error: { message: error.message } }));
      }
      return undefined;
    }),
  );
  return { ...out, seen };
}
