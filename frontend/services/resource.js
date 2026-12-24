/** Estados e procedências que a interface sabe representar. */

export const STATUS = Object.freeze({
  LOADING: 'loading',
  READY: 'ready',
  EMPTY: 'empty',
  ERROR: 'error',
  DISCONNECTED: 'disconnected',
  NOT_IMPLEMENTED: 'not_implemented',
});

export const PROVENANCE = Object.freeze({
  DEMO: {
    id: 'DEMO',
    label: 'DEMO',
    solid: false,
    tone: 'warn',
    help: 'Dado sintético gerado nesta interface. Não veio do sistema nem de um mercado.',
  },
  SIMULACAO: {
    id: 'SIMULACAO',
    label: 'SIMULAÇÃO',
    solid: false,
    tone: 'info',
    help: 'Resultado da conta virtual do backend. Não é dinheiro real.',
  },
  HISTORICO: {
    id: 'HISTORICO',
    label: 'HISTÓRICO',
    solid: true,
    tone: 'info',
    help: 'Dado histórico fornecido pelo backend.',
  },
  OBSERVADO: {
    id: 'OBSERVADO',
    label: 'BACKEND',
    solid: true,
    tone: 'accent',
    help: 'Dado fornecido pelo backend local.',
  },
  NAVEGADOR: {
    id: 'NAVEGADOR',
    label: 'NAVEGADOR',
    solid: true,
    tone: 'accent',
    help: 'Medido agora neste navegador.',
  },
  LOCAL: {
    id: 'LOCAL',
    label: 'LOCAL',
    solid: true,
    tone: 'mute',
    help: 'Gravado só neste navegador. Não foi enviado ao núcleo.',
  },
  REFERENCIA: {
    id: 'REFERENCIA',
    label: 'REFERÊNCIA',
    solid: true,
    tone: 'mute',
    help: 'Informação bibliográfica ou de documentação.',
  },
  ESPELHO: {
    id: 'ESPELHO',
    label: 'ESPELHO DO CÓDIGO',
    solid: true,
    tone: 'mute',
    help: 'Cópia dos valores em config/settings.py no commit de referência. Somente leitura.',
  },
  DESCONHECIDA: {
    id: 'DESCONHECIDA',
    label: 'ORIGEM NÃO INFORMADA',
    solid: false,
    tone: 'neg',
    help: 'O backend não declarou a procedência. Não trate como dado real.',
  },
});

/** Procedência ausente ou estranha nunca vira "real". */
export const provenanceOf = (id) => PROVENANCE[String(id ?? '').toUpperCase()] ?? PROVENANCE.DESCONHECIDA;

export const ready = (data, provenance, meta = {}) => ({ status: STATUS.READY, data, provenance, meta });
export const failure = (status, message, detail = null, endpointId = null) => ({
  status,
  data: null,
  provenance: null,
  message,
  detail,
  endpointId,
});

export const isEmpty = (d) => d === null || d === undefined || (Array.isArray(d) && d.length === 0);
