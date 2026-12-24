/**
 * Diário local da interface. Registra o que realmente acontece neste navegador:
 * navegação, requisições, erros. Mantido em memória; some ao fechar a aba.
 */
const MAX = 300;
const entries = [];
const subs = new Set();
let seq = 0;

export function log(level, source, message, detail = null) {
  entries.unshift({ id: ++seq, at: Date.now(), level, source, message, detail });
  if (entries.length > MAX) entries.length = MAX;
  for (const fn of [...subs]) fn(entries[0]);
}

export const journal = {
  all: () => entries.slice(),
  clear() {
    entries.length = 0;
    for (const fn of [...subs]) fn(null);
  },
  subscribe(fn, { signal } = {}) {
    subs.add(fn);
    signal?.addEventListener('abort', () => subs.delete(fn), { once: true });
  },
};
