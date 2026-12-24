import { createStore } from './store.js';
import { DEFAULT_PREFS, PERSISTED_PREFS, DATA_MODES } from '../config/app.config.js';

const KEY = 'investai.prefs.v1';

const ALLOWED = {
  dataMode: Object.values(DATA_MODES),
  theme: ['abissal', 'grafite', 'claro'],
  density: ['confortavel', 'compacta'],
  text: ['normal', 'grande', 'maior'],
  motion: ['sistema', 'reduzida'],
  timezone: ['UTC', 'local'],
};

/** Descarta chaves desconhecidas e valores fora do domínio. */
export function sanitizePrefs(input) {
  const out = {};
  if (!input || typeof input !== 'object') return out;
  for (const key of PERSISTED_PREFS) {
    if (!(key in input)) continue;
    const value = input[key];
    if (typeof value !== typeof DEFAULT_PREFS[key]) continue;
    if (Array.isArray(DEFAULT_PREFS[key]) !== Array.isArray(value)) continue;
    if (ALLOWED[key] && !ALLOWED[key].includes(value)) continue;
    if (key === 'apiTimeoutMs' && !(value >= 1000 && value <= 60000)) continue;
    out[key] = value;
  }
  return out;
}

function load() {
  try {
    return sanitizePrefs(JSON.parse(localStorage.getItem(KEY) || '{}'));
  } catch {
    return {};
  }
}

export const prefs = createStore({ ...DEFAULT_PREFS, ...load() });

prefs.subscribe((state) => {
  try {
    localStorage.setItem(KEY, JSON.stringify(Object.fromEntries(PERSISTED_PREFS.map((k) => [k, state[k]]))));
  } catch {
    /* armazenamento indisponível: a sessão continua funcionando */
  }
});

export const resetPrefs = () => prefs.set({ ...DEFAULT_PREFS });
