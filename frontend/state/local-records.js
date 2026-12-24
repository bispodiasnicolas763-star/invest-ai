/**
 * Registros locais que não são financeiros: rascunhos de estratégia, consultas ao
 * acervo e conversas demonstrativas. Ficam só neste navegador.
 */
const PREFIX = 'investai.local.';

function read(name) {
  try {
    const v = JSON.parse(localStorage.getItem(PREFIX + name));
    return Array.isArray(v) ? v : [];
  } catch {
    return [];
  }
}
function write(name, list) {
  try {
    localStorage.setItem(PREFIX + name, JSON.stringify(list));
    return true;
  } catch {
    return false;
  }
}

export function collection(name, max = 50) {
  return {
    list: () => read(name),
    get: (id) => read(name).find((x) => x.id === id),
    put(item) {
      const list = read(name).filter((x) => x.id !== item.id);
      list.unshift(item);
      return write(name, list.slice(0, max));
    },
    remove: (id) =>
      write(
        name,
        read(name).filter((x) => x.id !== id),
      ),
    clear: () => write(name, []),
  };
}

export const drafts = collection('rascunhos', 40);
export const queries = collection('consultas', 60);
export const threads = collection('conversas', 20);
export const runs = collection('execucoes', 30);

export function clearLocalRecords() {
  for (const c of [drafts, queries, threads, runs]) c.clear();
}
