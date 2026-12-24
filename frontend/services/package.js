/**
 * Pacote de instalação: lê os arquivos desta própria interface e monta um zip no navegador.
 * Só lê caminhos relativos listados em config/package-files.js. Não inclui dado do usuário.
 */
import { APP } from '../config/app.config.js';
import { PACKAGE_FILES } from '../config/package-files.js';
import { createZip } from '../assets/js/lib/zip.js';

export const PACKAGE_NAME = `invest-ai-command-center-${APP.version}.zip`;
export const PACKAGE_COUNT = PACKAGE_FILES.length;

export async function buildPackage({ signal, onProgress } = {}) {
  const entries = new Array(PACKAGE_FILES.length);
  const missing = [];
  let next = 0;
  let done = 0;
  let failed = false;
  const worker = async () => {
    while (!failed && next < PACKAGE_FILES.length) {
      const i = next++;
      const path = PACKAGE_FILES[i];
      let r;
      try {
        r = await fetch(path, { cache: 'no-store', credentials: 'omit', signal });
        if (r.ok) entries[i] = { name: `frontend/${path}`, bytes: new Uint8Array(await r.arrayBuffer()) };
        else missing.push(path);
      } catch (e) {
        failed = true;
        if (signal?.aborted) throw e;
        throw new Error('O servidor da interface parou de responder. Inicie-o de novo no Termux e tente outra vez.', {
          cause: e,
        });
      }
      // Depois de uma falha, as leituras em curso não podem apagar a mensagem de erro.
      if (!failed) onProgress?.(++done, PACKAGE_FILES.length);
    }
  };
  await Promise.all(Array.from({ length: 6 }, worker));
  if (missing.length)
    throw new Error(
      `Esta instalação está incompleta. ${missing.length === 1 ? 'Falta' : 'Faltam'}: ${missing.slice(0, 5).join(', ')}${missing.length > 5 ? ` e mais ${missing.length - 5}` : ''}.`,
    );
  return createZip(entries);
}
