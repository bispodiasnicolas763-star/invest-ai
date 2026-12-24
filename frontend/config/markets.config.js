/** Classes de mercado e intervalos. "core" indica o que o núcleo já coleta hoje. */

export const MARKET_CLASSES = Object.freeze([
  { id: 'cripto', label: 'Criptomoedas', short: 'Cripto', core: true },
  { id: 'forex', label: 'Forex', short: 'Forex', core: false },
  { id: 'acoes', label: 'Ações', short: 'Ações', core: false },
  { id: 'indices', label: 'Índices', short: 'Índices', core: false },
  { id: 'commodities', label: 'Commodities', short: 'Commod.', core: false },
]);

/** Mesmos intervalos aceitos por CentralOrchestrator.interval_ms. */
export const INTERVALS = Object.freeze([
  { id: '1m', ms: 60_000 },
  { id: '3m', ms: 180_000 },
  { id: '5m', ms: 300_000 },
  { id: '15m', ms: 900_000 },
  { id: '30m', ms: 1_800_000 },
  { id: '1h', ms: 3_600_000 },
  { id: '4h', ms: 14_400_000 },
  { id: '1d', ms: 86_400_000 },
]);

export const intervalMs = (id) => INTERVALS.find((i) => i.id === id)?.ms ?? 3_600_000;
export const classById = (id) => MARKET_CLASSES.find((c) => c.id === id);
