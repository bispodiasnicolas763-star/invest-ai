/** Verificação de contrato. Falha cedo, com o nome do campo, em vez de exibir valor errado. */
export class ContractError extends Error {
  constructor(message) {
    super(message);
    this.name = 'ContractError';
  }
}

const CHECK = {
  number: (v) => typeof v === 'number' && Number.isFinite(v),
  string: (v) => typeof v === 'string',
  boolean: (v) => typeof v === 'boolean',
  array: Array.isArray,
  object: (v) => v !== null && typeof v === 'object' && !Array.isArray(v),
};

/** spec: {campo: 'number' | 'string?' ...}. O sufixo ? aceita null e ausência. */
export function need(raw, spec, where) {
  if (!CHECK.object(raw)) throw new ContractError(`${where}: esperado um objeto.`);
  for (const [key, type] of Object.entries(spec)) {
    const optional = type.endsWith('?');
    const v = raw[key];
    if (v === undefined || v === null) {
      if (optional) continue;
      throw new ContractError(`${where}: campo "${key}" ausente.`);
    }
    if (!CHECK[optional ? type.slice(0, -1) : type](v))
      throw new ContractError(`${where}: campo "${key}" deveria ser ${type.replace('?', '')}.`);
  }
  return raw;
}

export function list(raw, where, fn) {
  if (!Array.isArray(raw)) throw new ContractError(`${where}: esperada uma lista.`);
  return raw.map((x, i) => fn(x, `${where}[${i}]`));
}

/** Datas do SQLite ("2026-01-02 03:04:05", UTC) e ISO 8601 viram milissegundos. */
export function toTime(v, where = 'data') {
  if (v === null || v === undefined) return null;
  if (typeof v === 'number') return v;
  const s = String(v);
  const t = Date.parse(/^\d{4}-\d\d-\d\d \d\d:\d\d(:\d\d(\.\d+)?)?$/.test(s) ? `${s.replace(' ', 'T')}Z` : s);
  if (Number.isNaN(t)) throw new ContractError(`${where}: data inválida "${s}".`);
  return t;
}
