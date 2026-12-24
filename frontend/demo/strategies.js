/**
 * DEMO: catálogo de estratégias. "origin: core" descreve regras que existem de fato em
 * core/intelligence/strategy.py; as demais são exemplos para demonstrar a interface.
 * signals(bars, params) devolve a posição desejada em cada barra: 1, 0 ou -1.
 */
import { sma, rsi, bollinger, rollingStd, macd } from '../assets/js/lib/indicators.js';

const closes = (b) => b.map((x) => x.c);
const p = (key, label, def, min, max, step = 1, unit = '') => ({ key, label, default: def, min, max, step, unit });

/** Mantém a posição até o gatilho de saída. */
function stateful(n, enter, exit) {
  const out = new Array(n).fill(0);
  let pos = 0;
  for (let i = 0; i < n; i++) {
    if (pos !== 0 && exit(i, pos)) pos = 0;
    if (pos === 0) pos = enter(i);
    out[i] = pos;
  }
  return out;
}

export const STRATEGIES = [
  {
    id: 'mm-rsi-nucleo',
    name: 'Médias 5×20 com filtro de RSI',
    family: 'Tendência',
    origin: 'core',
    stage: 'simulacao',
    version: '0.1.0',
    path: 'core/intelligence/strategy.py',
    summary:
      'Regra atual do núcleo: compara médias de 5 e 20 períodos e só aceita regime direcional quando a distância entre elas passa de 0,5% do preço.',
    rules: [
      'Regime ALTA quando a média de 5 supera a de 20 em mais de 0,5% do preço; BAIXA no caso inverso; LATERAL até 0,5%.',
      'Sinal de alta exige RSI abaixo de 70. Sinal de baixa exige RSI acima de 30.',
      'Stop inicial a 2 × ATR(14) da entrada.',
      'Saída por stop. Na demonstração também sai quando o regime deixa de confirmar o lado.',
    ],
    indicators: ['SMA 5', 'SMA 20', 'RSI 14', 'ATR 14'],
    params: [
      p('fast', 'Média curta', 5, 2, 50),
      p('slow', 'Média longa', 20, 5, 200),
      p('spread', 'Distância mínima', 0.5, 0, 3, 0.1, '%'),
      p('upper', 'RSI máximo para compra', 70, 50, 95),
      p('lower', 'RSI mínimo para venda', 30, 5, 50),
    ],
    signals(bars, q) {
      const c = closes(bars);
      const f = sma(c, q.fast);
      const s = sma(c, q.slow);
      const r = rsi(c, 14);
      const reg = c.map((x, i) =>
        s[i] === null || r[i] === null ? 0 : (Math.abs(f[i] - s[i]) / x) * 100 <= q.spread ? 0 : f[i] > s[i] ? 1 : -1,
      );
      return stateful(
        c.length,
        (i) => (reg[i] === 1 && r[i] < q.upper ? 1 : reg[i] === -1 && r[i] > q.lower ? -1 : 0),
        (i, pos) => reg[i] !== pos,
      );
    },
    versions: [
      {
        version: '0.1.0',
        date: '2026-01-12',
        status: 'vigente',
        params: { fast: 5, slow: 20, spread: 0.5, upper: 70, lower: 30 },
        note: 'Primeira versão, igual ao código do núcleo.',
      },
      {
        version: '0.2.0-rc1',
        date: '2026-04-20',
        status: 'candidata',
        params: { fast: 5, slow: 20, spread: 1, upper: 70, lower: 30 },
        note: 'Distância mínima de 1% para reduzir trocas em mercado lateral.',
      },
      {
        version: '0.2.0-rc2',
        date: '2026-05-18',
        status: 'candidata',
        params: { fast: 10, slow: 40, spread: 0.8, upper: 75, lower: 25 },
        note: 'Médias mais lentas e faixa de RSI mais larga.',
      },
    ],
  },
  {
    id: 'donchian',
    name: 'Rompimento de canal Donchian',
    family: 'Tendência',
    origin: 'demo',
    stage: 'validacao',
    version: '0.3.0',
    summary: 'Compra a máxima e vende a mínima de N períodos; sai pelo canal curto oposto.',
    rules: [
      'Entra comprado quando o fechamento supera a máxima dos N períodos anteriores; vendido abaixo da mínima.',
      'Sai quando o fechamento cruza o canal de saída no sentido contrário.',
      'Stop inicial a 2 × ATR(14).',
    ],
    indicators: ['Donchian 40', 'Donchian 15', 'ATR 14'],
    params: [p('entry', 'Canal de entrada', 40, 10, 120), p('exit', 'Canal de saída', 15, 5, 60)],
    signals(bars, q) {
      const hi = (i, n) => {
        let m = -Infinity;
        for (let j = Math.max(0, i - n); j < i; j++) m = Math.max(m, bars[j].h);
        return m;
      };
      const lo = (i, n) => {
        let m = Infinity;
        for (let j = Math.max(0, i - n); j < i; j++) m = Math.min(m, bars[j].l);
        return m;
      };
      return stateful(
        bars.length,
        (i) => (i < q.entry ? 0 : bars[i].c > hi(i, q.entry) ? 1 : bars[i].c < lo(i, q.entry) ? -1 : 0),
        (i, pos) => (pos === 1 ? bars[i].c < lo(i, q.exit) : bars[i].c > hi(i, q.exit)),
      );
    },
    versions: [
      {
        version: '0.1.0',
        date: '2026-02-03',
        status: 'arquivada',
        params: { entry: 20, exit: 10 },
        note: 'Parâmetros clássicos. Excesso de operações com custo cheio.',
      },
      {
        version: '0.3.0',
        date: '2026-04-28',
        status: 'vigente',
        params: { entry: 40, exit: 15 },
        note: 'Canal mais longo, menos operações. Ganho de retorno ainda não comprovado (EXP-011).',
      },
    ],
  },
  {
    id: 'momentum-ts',
    name: 'Momentum de série temporal',
    family: 'Tendência',
    origin: 'demo',
    stage: 'validacao',
    version: '0.2.1',
    summary: 'Segue o sinal do retorno acumulado em uma janela longa, com zona neutra proporcional à volatilidade.',
    rules: [
      'Comprado se o retorno da janela supera k desvios-padrão; vendido se fica abaixo de −k.',
      'Sai quando o retorno da janela troca de sinal.',
      'Stop inicial a 2 × ATR(14).',
    ],
    indicators: ['Retorno acumulado', 'Desvio-padrão', 'ATR 14'],
    params: [p('look', 'Janela', 60, 20, 200), p('k', 'Zona neutra', 0.8, 0, 3, 0.1, 'σ')],
    signals(bars, q) {
      const c = closes(bars);
      const r = c.map((x, i) => (i ? Math.log(x / c[i - 1]) : 0));
      const sd = rollingStd(r, q.look);
      const z = c.map((x, i) => (i < q.look || !sd[i] ? 0 : Math.log(x / c[i - q.look]) / (sd[i] * Math.sqrt(q.look))));
      return stateful(
        c.length,
        (i) => (z[i] > q.k ? 1 : z[i] < -q.k ? -1 : 0),
        (i, pos) => z[i] * pos < 0,
      );
    },
    versions: [
      {
        version: '0.1.0',
        date: '2026-02-17',
        status: 'arquivada',
        params: { look: 30, k: 0 },
        note: 'Sem zona neutra.',
      },
      {
        version: '0.2.1',
        date: '2026-05-06',
        status: 'vigente',
        params: { look: 60, k: 0.8 },
        note: 'Zona neutra por volatilidade.',
      },
    ],
  },
  {
    id: 'macd-vol',
    name: 'MACD com filtro de volatilidade',
    family: 'Tendência',
    origin: 'demo',
    stage: 'backtest',
    version: '0.1.0',
    summary: 'Cruzamento do MACD com a linha de sinal, aceito só quando a volatilidade recente está abaixo do teto.',
    rules: [
      'Comprado com histograma positivo e linha MACD acima de zero; vendido no caso inverso.',
      'Não entra se a volatilidade de 20 períodos passa do teto.',
      'Sai quando o histograma inverte. Stop a 2 × ATR(14).',
    ],
    indicators: ['MACD 12/26/9', 'Volatilidade 20', 'ATR 14'],
    params: [p('maxVol', 'Volatilidade máxima', 2.5, 0.2, 8, 0.1, '%')],
    signals(bars, q) {
      const c = closes(bars);
      const m = macd(c);
      const sd = rollingStd(
        c.map((x, i) => (i ? x / c[i - 1] - 1 : 0)),
        20,
      );
      return stateful(
        c.length,
        (i) =>
          m.hist[i] === null || sd[i] * 100 > q.maxVol
            ? 0
            : m.hist[i] > 0 && m.line[i] > 0
              ? 1
              : m.hist[i] < 0 && m.line[i] < 0
                ? -1
                : 0,
        (i, pos) => m.hist[i] * pos < 0,
      );
    },
    versions: [
      { version: '0.1.0', date: '2026-05-11', status: 'vigente', params: { maxVol: 2.5 }, note: 'Versão inicial.' },
    ],
  },
  {
    id: 'reversao-rsi',
    name: 'Reversão por RSI extremo',
    family: 'Reversão',
    origin: 'demo',
    stage: 'arquivada',
    version: '0.2.0',
    summary:
      'Compra sobrevenda e vende sobrecompra, com saída no RSI neutro. Arquivada após perder para o custo de transação.',
    rules: [
      'Comprado com RSI abaixo do piso; vendido com RSI acima do teto.',
      'Sai quando o RSI volta a 50.',
      'Stop inicial a 2 × ATR(14).',
    ],
    indicators: ['RSI 14', 'ATR 14'],
    params: [p('low', 'Piso de sobrevenda', 25, 5, 45), p('high', 'Teto de sobrecompra', 75, 55, 95)],
    signals(bars, q) {
      const r = rsi(closes(bars), 14);
      return stateful(
        bars.length,
        (i) => (r[i] === null ? 0 : r[i] < q.low ? 1 : r[i] > q.high ? -1 : 0),
        (i, pos) => (pos === 1 ? r[i] >= 50 : r[i] <= 50),
      );
    },
    versions: [
      {
        version: '0.1.0',
        date: '2026-02-09',
        status: 'arquivada',
        params: { low: 30, high: 70 },
        note: 'Limiares clássicos.',
      },
      {
        version: '0.2.0',
        date: '2026-03-23',
        status: 'arquivada',
        params: { low: 25, high: 75 },
        note: 'Limiares extremos. Não melhorou fora da amostra.',
      },
    ],
  },
  {
    id: 'bollinger-compressao',
    name: 'Compressão de Bollinger',
    family: 'Volatilidade',
    origin: 'demo',
    stage: 'pesquisa',
    version: '0.1.0',
    summary: 'Procura expansão de preço depois de um período em que as bandas ficaram estreitas.',
    rules: [
      'Banda estreita: largura no quantil inferior dos últimos 100 períodos.',
      'Entra no rompimento da banda após a compressão.',
      'Sai no retorno à média central. Stop a 2 × ATR(14).',
    ],
    indicators: ['Bollinger 20, 2σ', 'Largura de banda', 'ATR 14'],
    params: [p('q', 'Quantil de compressão', 25, 5, 60, 5, '%'), p('n', 'Janela da banda', 20, 10, 60)],
    signals(bars, q) {
      const c = closes(bars);
      const b = bollinger(c, q.n, 2);
      const w = c.map((_, i) => (b.mid[i] === null ? null : (b.upper[i] - b.lower[i]) / b.mid[i]));
      const tight = w.map((x, i) => {
        if (i < 110 || x === null) return false;
        const s = w
          .slice(i - 100, i)
          .filter((y) => y !== null)
          .sort((a, z) => a - z);
        return x <= s[Math.floor((s.length * q.q) / 100)];
      });
      const recent = (i) => {
        for (let j = Math.max(0, i - 6); j <= i; j++) if (tight[j]) return true;
        return false;
      };
      return stateful(
        c.length,
        (i) => (b.mid[i] === null || !recent(i) ? 0 : c[i] > b.upper[i] ? 1 : c[i] < b.lower[i] ? -1 : 0),
        (i, pos) => (c[i] - b.mid[i]) * pos < 0,
      );
    },
    versions: [
      {
        version: '0.1.0',
        date: '2026-06-02',
        status: 'vigente',
        params: { q: 25, n: 20 },
        note: 'Protótipo de pesquisa.',
      },
    ],
  },
  {
    id: 'pares',
    name: 'Pares cointegrados',
    family: 'Valor relativo',
    origin: 'demo',
    stage: 'ideia',
    version: '0.0.1',
    summary: 'Opera o desvio do spread entre dois ativos cointegrados. Exige motor de dois ativos, ainda inexistente.',
    rules: [
      'Testar cointegração em janela móvel.',
      'Entrar quando o z-score do spread passa de 2; sair em 0.',
      'Encerrar se a cointegração deixar de ser significativa.',
    ],
    indicators: ['Spread', 'z-score'],
    params: [],
    signals: null,
    versions: [
      { version: '0.0.1', date: '2026-06-15', status: 'rascunho', params: {}, note: 'Descrição da ideia, sem código.' },
    ],
  },
];

export const strategyById = (id) => STRATEGIES.find((s) => s.id === id);
export const defaultParams = (s) => Object.fromEntries(s.params.map((x) => [x.key, x.default]));
