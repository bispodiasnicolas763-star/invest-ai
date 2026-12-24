/** Traduz códigos do núcleo para texto e tom. Código desconhecido aparece como veio. */
const t = (label, tone = '', help = '') => ({ label, tone, help });

const MAPS = {
  regime: { ALTA: t('Alta', 'up'), BAIXA: t('Baixa', 'down'), LATERAL: t('Lateral', 'mute') },
  sinal: {
    POSSIVEL_ALTA: t('Possível alta', 'up'),
    POSSIVEL_BAIXA: t('Possível baixa', 'down'),
    NEUTRO: t('Neutro', 'mute'),
  },
  acao: { COMPRA: t('Compra', 'up'), VENDA: t('Venda', 'down'), AGUARDAR: t('Aguardar', 'mute') },
  lado: { LONG: t('Comprado', 'up'), SHORT: t('Vendido', 'down') },
  decisao: {
    OPORTUNIDADE_PARA_SIMULACAO: t('Oportunidade para simulação', 'accent'),
    REJEITADA: t('Rejeitada', 'mute'),
  },
  risco: {
    APROVADO_PARA_SIMULACAO: t('Aprovado para simulação', 'pos'),
    LIBERADO_PARA_SIMULACAO: t('Liberado para simulação', 'pos'),
    BLOQUEADO: t('Bloqueado', 'neg'),
    NAO_APLICAVEL_SEM_DIRECAO: t('Sem direção, risco não avaliado', 'mute'),
    STOP_DEFINIDO_RISCO_NAO_AVALIADO: t('Stop definido, risco não avaliado', 'warn'),
    NAO_AVALIADO_STOP_NAO_DEFINIDO: t('Não avaliado', 'mute'),
  },
  motivo: {
    LIMITE_DIARIO_ATINGIDO: t(
      'Limite de perda diária atingido',
      'neg',
      'Novas entradas voltam a ser avaliadas no próximo dia UTC, quando a perda do dia zera.',
    ),
    LIMITE_DE_EXPOSICAO_ATINGIDO: t(
      'Exposição máxima atingida',
      'neg',
      'Novas entradas só são avaliadas quando uma posição simulada for encerrada.',
    ),
    SALDO_DISPONIVEL_INSUFICIENTE: t(
      'Saldo simulado insuficiente',
      'neg',
      'Não há saldo virtual para reservar a posição.',
    ),
    QUANTIDADE_INSUFICIENTE: t('Quantidade calculada insuficiente', 'neg', 'O cálculo resultou em quantidade nula.'),
  },
  simulacao: {
    NAO_APLICAVEL: t('Não aplicável', 'mute'),
    APROVADA_AGUARDANDO_ABERTURA: t('Aprovada, aguardando abertura', 'warn'),
    POSICAO_SIMULADA_ABERTA: t('Posição simulada aberta', 'pos'),
    BLOQUEADA_POSICAO_JA_ABERTA: t('Já existe posição no ativo', 'warn'),
    BLOQUEADA_NA_ABERTURA: t('Recusada na abertura', 'neg'),
    BLOQUEADA_RISCO: t('Bloqueada pelo Risk Gate', 'neg'),
  },
  posicao: { OPEN: t('Aberta', 'accent'), CLOSED: t('Encerrada', 'mute') },
  estagio: {
    ideia: t('Ideia', 'mute', 'Descrição, sem código.'),
    pesquisa: t('Pesquisa', 'info', 'Protótipo em estudo.'),
    backtest: t('Backtest', 'info', 'Avaliada em histórico.'),
    validacao: t('Validação', 'warn', 'Testes fora da amostra e de custo.'),
    simulacao: t('Simulação', 'pos', 'Usada na conta virtual.'),
    arquivada: t('Arquivada', 'neg', 'Encerrada, com motivo registrado.'),
    rascunho: t('Rascunho local', 'warn', 'Só neste navegador.'),
  },
  veredito: {
    SUPORTADA: t('Suportada', 'pos'),
    REFUTADA: t('Refutada', 'neg'),
    INCONCLUSIVA: t('Inconclusiva', 'warn'),
    ABERTA: t('Aberta', 'info'),
  },
  modelo: {
    DEMO: t('Demonstração', 'warn'),
    ATIVO: t('Ativo', 'pos'),
    PRONTO: t('Pronto', 'accent'),
    ERRO: t('Erro', 'neg'),
    NAO_CONFIGURADO: t('Não configurado', 'mute'),
  },
  modulo: {
    OPERACIONAL: t('Operacional', 'pos'),
    DEGRADADO: t('Degradado', 'warn'),
    ERRO: t('Erro', 'neg'),
    NAO_CONECTADO: t('Não conectado', 'warn'),
    PLANEJADO: t('Planejado', 'mute'),
    DESATIVADO: t('Desativado', 'neg'),
    SEM_INFORMACAO: t('Sem informação', 'mute'),
  },
  saida: { SINAL: t('Sinal'), STOP: t('Stop', 'neg'), FIM_DO_PERIODO: t('Fim do período', 'mute') },
  tipo: {
    artigo: t('Artigo'),
    livro: t('Livro'),
    metodo: t('Método'),
    indicador: t('Indicador'),
    estrategia: t('Estratégia'),
    documentacao: t('Documentação'),
  },
  mudanca: {
    versao: t('Versão', 'accent'),
    evidencia: t('Evidência', 'info'),
    rejeicao: t('Rejeição', 'neg'),
    estrategia: t('Estratégia', 'mute'),
  },
};

export const label = (kind, code) =>
  MAPS[kind]?.[code] ?? t(code === null || code === undefined ? '–' : String(code).replaceAll('_', ' ').toLowerCase());

const MOTIVOS = {
  'Tendencia potencial de alta': 'Tendência potencial de alta',
  'Tendencia potencial de baixa': 'Tendência potencial de baixa',
  'Sem tendencia definida': 'Sem tendência definida',
  'RSI em faixa intermediaria': 'RSI em faixa intermediária',
  'Volatilidade moderada': 'Volatilidade moderada',
  'Regime direcional': 'Regime direcional',
};
export const reasonText = (m) => MOTIVOS[m] ?? m;
