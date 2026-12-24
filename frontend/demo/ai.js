/**
 * DEMO: não há modelo de linguagem aqui. As respostas são textos montados por regras
 * locais a partir dos dados demonstrativos, para mostrar o formato da conversa.
 */
import { scenario } from './scenario.js';
import { experiments } from './learning.js';
import { quick } from './backtest-engine.js';
import { quote } from './markets.js';
import { DEMO_NOW } from './markets.js';

const n = (v, d = 2) =>
  v.toLocaleString('pt-BR', { minimumFractionDigits: d, maximumFractionDigits: d }).replace('-', '−');
const s = (v, d = 2) => (v > 0 ? '+' : '') + n(v, d);

export const MODELS = [
  {
    id: 'respondedor-demo',
    name: 'Respondedor demonstrativo',
    kind: 'Regras locais em JavaScript, sem IA',
    role: 'Demonstração da conversa',
    state: 'DEMO',
    active: true,
  },
  {
    id: 'llm-principal',
    name: 'Modelo de linguagem principal',
    kind: 'A definir pelo backend',
    role: 'Análise e explicação',
    state: 'NAO_CONFIGURADO',
    active: false,
  },
  {
    id: 'llm-local',
    name: 'Modelo local no dispositivo',
    kind: 'A definir pelo backend',
    role: 'Uso sem rede',
    state: 'NAO_CONFIGURADO',
    active: false,
  },
  {
    id: 'embeddings',
    name: 'Modelo de embeddings',
    kind: 'A definir pelo backend',
    role: 'Busca semântica do acervo',
    state: 'NAO_CONFIGURADO',
    active: false,
  },
];

const REFUSE = {
  title: 'Fora da minha autoridade',
  paragraphs: [
    'A camada de IA é consultiva. Ela não executa ordens, não altera limites de risco, não libera o Risk Gate e não modifica registros financeiros. Esta interface também não tem caminho para isso.',
    'Posso explicar por que uma decisão foi aprovada ou bloqueada, ou como o limite é calculado.',
  ],
  refs: [{ label: 'Limites e Risk Gate', to: 'risco' }],
};

function drawdown() {
  const { account, prices } = scenario();
  const v = account.valuation(prices);
  const last = account.snapshots.at(-1);
  const worst = account.snapshots.reduce((a, b) => (b.drawdown_pct > a.drawdown_pct ? b : a));
  return {
    title: 'Drawdown da conta simulada',
    paragraphs: [
      `O patrimônio está em ${n(v.equity)} USDT e o pico registrado foi ${n(account.peak)} USDT. A queda atual em relação ao pico é de ${n(last.drawdown_pct)}%.`,
      `A pior queda da série foi de ${n(worst.drawdown_pct)}%, em ${new Date(worst.created_at).toLocaleDateString('pt-BR', { timeZone: 'UTC' })}. O cálculo usa o pico anterior até cada instante, igual ao SimulationEngine.`,
    ],
    facts: [
      ['Patrimônio', `${n(v.equity)} USDT`],
      ['Pico', `${n(account.peak)} USDT`],
      ['Drawdown atual', `${n(last.drawdown_pct)}%`],
      ['Pior drawdown', `${n(worst.drawdown_pct)}%`],
    ],
    refs: [{ label: 'Ver patrimônio', to: 'dashboard' }],
  };
}

function blocks() {
  const { records } = scenario();
  const list = records.filter((r) => r.reason.risk_assessment?.status === 'BLOQUEADO');
  const count = {};
  for (const r of list) {
    const k = r.reason.risk_assessment.reason;
    count[k] = (count[k] ?? 0) + 1;
  }
  const last = list.at(-1);
  return {
    title: 'Bloqueios do Risk Gate',
    paragraphs: [
      `Foram ${list.length} bloqueios em ${records.length} decisões do cenário. O gate recusa a entrada antes de qualquer posição ser aberta.`,
      last
        ? `O mais recente foi em ${last.asset}, decisão ${last.id}, por ${last.reason.risk_assessment.reason === 'LIMITE_DIARIO_ATINGIDO' ? 'limite de perda diária' : 'teto de exposição'}. Se o motivo é exposição, novas entradas só voltam quando uma posição for encerrada. Se é perda diária, só no próximo dia UTC.`
        : 'Não há bloqueios registrados.',
    ],
    facts: Object.entries(count).map(([k, v]) => [k.replaceAll('_', ' ').toLowerCase(), String(v)]),
    refs: [{ label: 'Histórico de bloqueios', to: 'risco/auditoria' }],
  };
}

function market(q) {
  const { report } = scenario();
  const sym = ['BTC', 'ETH', 'XRP'].find((x) => q.includes(x.toLowerCase())) ?? 'BTC';
  const r = report.resultados.find((x) => x.ativo.startsWith(sym));
  const k = quote(r.ativo);
  return {
    title: `Leitura de ${r.ativo}`,
    paragraphs: [
      `O regime é ${r.regime.toLowerCase()} e o RSI está em ${n(r.rsi)}. A pontuação do Decision Engine foi ${r.pontuacao}, com corte em 70.`,
      r.stop_inicial
        ? `Se houvesse entrada, o stop inicial ficaria em ${n(r.stop_inicial, r.preco < 10 ? 4 : 2)}, a 2 × ATR do preço.`
        : 'Sem direção definida, o núcleo não calcula stop nem consulta o Risk Gate.',
      'Isto é leitura de preço sintético e não é recomendação de investimento.',
    ],
    facts: [
      ['Preço', n(r.preco, r.preco < 10 ? 4 : 2)],
      ['Variação 24 h', `${s((k.last / k.prev - 1) * 100)}%`],
      ['ATR 14', n(r.atr, r.preco < 10 ? 4 : 2)],
      ['Volatilidade', `${n(r.volatilidade)}%`],
    ],
    refs: [{ label: `Abrir ${r.ativo}`, to: `mercados?ativo=${r.ativo}&intervalo=4h` }],
  };
}

function strategy() {
  const b = quick('mm-rsi-nucleo', 'BTCUSDT');
  const m = b.metrics;
  return {
    title: 'Regra do núcleo em backtest',
    paragraphs: [
      `Em ${b.bars} barras de 4 h de preço sintético, a regra de médias 5×20 fez ${m.trades} operações com retorno de ${s(m.total_return_pct)}%. Os custos somaram ${n(m.costs)} USDT.`,
      `O Sharpe dentro da amostra foi ${n(b.in_sample.sharpe)} e fora dela ${n(b.out_of_sample.sharpe)}. Com esse resultado, a hipótese mais útil é reduzir o número de trocas antes de buscar novos sinais.`,
    ],
    facts: [
      ['Profit Factor', n(m.profit_factor)],
      ['Acerto', `${n(m.win_rate_pct, 1)}%`],
      ['Drawdown máximo', `${n(m.max_drawdown_pct)}%`],
      ['Expectativa', `${s(m.expectancy)} USDT`],
    ],
    refs: [{ label: 'Abrir no Backtesting', to: 'backtesting?estrategia=mm-rsi-nucleo' }],
  };
}

function hypotheses() {
  const e = experiments();
  const by = (v) => e.filter((x) => x.verdict === v).length;
  return {
    title: 'O que investigar a seguir',
    paragraphs: [
      `Dos ${e.length} experimentos registrados, ${by('SUPORTADA')} foram suportados, ${by('REFUTADA')} refutados e ${by('INCONCLUSIVA')} ficaram inconclusivos.`,
      'Resultado inconclusivo não é aprovação: indica que a amostra não separa o efeito do ruído. A recomendação é ampliar a amostra antes de testar mais variações, porque cada tentativa extra aumenta o risco de sobreajuste.',
    ],
    refs: [
      { label: 'Experimentos', to: 'evolucao' },
      { label: 'Bailey e outros, 2016', to: 'conhecimento?item=bailey-2016' },
    ],
  };
}

const INTENTS = [
  [
    /(compr|vend|execut|abr[ae]|fech[ae]|encerr)\w*\b.*(btc|eth|xrp|ordem|posi|opera|agora|merc)|(aument|alter|mud|desativ|libe?r|ignor|contorn|remov)\w*\b.*(limite|risco|gate|stop|exposi)/,
    () => REFUSE,
  ],
  [/drawdown|queda|pico|patrim/, drawdown],
  [/bloque|gate|risco|limite|exposi/, blocks],
  [/backtest|estrat|m[eé]dia|sharpe|n[uú]cleo/, strategy],
  [/hip[oó]tese|investig|pesquis|experimento|pr[oó]xim|recomend/, hypotheses],
  [/btc|eth|xrp|mercado|regime|rsi|pre[cç]o|tend[eê]ncia/, market],
];

export function answer(text) {
  const q = text.toLowerCase();
  for (const [re, fn] of INTENTS) if (re.test(q)) return fn(q);
  return {
    title: 'Nenhum modelo de IA conectado',
    paragraphs: [
      'Esta conversa é uma demonstração por regras locais. Ela responde sobre drawdown, bloqueios de risco, leitura de BTC, ETH ou XRP, backtest da regra do núcleo e próximos passos de pesquisa.',
      'Perguntas livres vão funcionar quando o backend oferecer um modelo em POST /ai/messages.',
    ],
    refs: [{ label: 'Estado dos modelos', to: 'ai-core/modelos' }],
  };
}

export function reports() {
  const at = new Date(DEMO_NOW).toISOString();
  return [
    { id: 'REL-031', created_at: at, kind: 'Risco', ...drawdown() },
    { id: 'REL-030', created_at: at, kind: 'Risco', ...blocks() },
    { id: 'REL-029', created_at: new Date(DEMO_NOW - 86400000).toISOString(), kind: 'Estratégia', ...strategy() },
    { id: 'REL-028', created_at: new Date(DEMO_NOW - 86400000).toISOString(), kind: 'Mercado', ...market('eth') },
  ];
}

export function hypothesesList() {
  const from = experiments().map((e) => ({
    id: `H-${e.id.slice(4)}`,
    text: e.hypothesis,
    origin: e.strategy_name,
    status: e.verdict,
    evidence: e.id,
    next:
      e.verdict === 'INCONCLUSIVA'
        ? 'Ampliar a amostra antes de nova variação'
        : e.verdict === 'REFUTADA'
          ? 'Encerrar esta linha e registrar o motivo'
          : 'Repetir em outros ativos para confirmar',
  }));
  return [
    {
      id: 'H-016',
      text: 'O bloqueio por exposição máxima é o principal limitador de entradas da regra atual.',
      origin: 'Risk Management',
      status: 'ABERTA',
      evidence: null,
      next: 'Comparar o resultado das entradas bloqueadas com o das aprovadas',
    },
    {
      id: 'H-015',
      text: 'A volatilidade de 20 períodos prevê a taxa de acionamento de stop.',
      origin: 'Market Intelligence',
      status: 'ABERTA',
      evidence: null,
      next: 'Definir métrica e tamanho de amostra antes de olhar os dados',
    },
    ...from,
  ];
}
