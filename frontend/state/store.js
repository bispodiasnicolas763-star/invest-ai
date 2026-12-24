/** Store observável mínimo. Um assinante recebe (estado, chavesAlteradas). */
export function createStore(initial) {
  let state = { ...initial };
  const subs = new Set();
  return {
    get: (key) => (key ? state[key] : state),
    set(patch) {
      const changed = Object.keys(patch).filter((k) => !Object.is(state[k], patch[k]));
      if (!changed.length) return;
      state = { ...state, ...patch };
      for (const fn of [...subs]) fn(state, changed);
    },
    subscribe(fn, { signal } = {}) {
      subs.add(fn);
      const off = () => subs.delete(fn);
      signal?.addEventListener('abort', off, { once: true });
      return off;
    },
  };
}
