/** A porta em JavaScript do modo demonstrativo reproduz o núcleo Python? */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import * as core from '../demo/core-port.js';

const fx = JSON.parse(readFileSync(new URL('./fixtures/core-parity.json', import.meta.url)));
const close = (a, b, where, tol = 1e-7) =>
  assert.ok(Math.abs(a - b) <= tol * Math.max(1, Math.abs(b)), `${where}: JavaScript ${a}, Python ${b}`);

function same(actual, expected, where) {
  for (const [key, value] of Object.entries(expected)) {
    if (!(key in actual)) continue;
    if (typeof value === 'number') close(actual[key], value, `${where}.${key}`);
    else assert.deepEqual(actual[key], value, `${where}.${key}`);
  }
}

test('limites espelhados são iguais a config/settings.py', () => {
  for (const [key, value] of Object.entries(fx.settings)) assert.equal(core.CORE_SETTINGS[key], value, key);
});

test('MarketIntelligence, StrategyLab, DecisionEngine e ATR', () => {
  fx.analysis.forEach((c, i) => {
    const prices = c.bars.map((b) => b.close);
    const market = core.analyzeMarket(prices);
    const strategy = core.evaluateStrategy(prices);
    const decision = core.decide('BTCUSDT', { ...market, sinal: strategy.sinal, regime: strategy.regime });
    assert.ok(['preco', 'rsi', 'sinal', 'volatilidade_percentual'].every((k) => k in market && k in c.market));
    same(market, c.market, `caso ${i} market`);
    same(strategy, c.strategy, `caso ${i} strategy`);
    assert.equal(decision.direcao, c.decision.direcao);
    assert.equal(decision.pontuacao, c.decision.pontuacao);
    assert.equal(decision.status, c.decision.status);
    close(core.averageTrueRange(c.bars.map((b) => ({ h: b.high, l: b.low, c: b.close }))), c.atr, `caso ${i} ATR`);
  });
});

test('RiskManager e SimulationEngine, sequência de operações por conta', () => {
  const now = Date.now();
  fx.accounts.forEach((account, i) => {
    const demo = new core.DemoAccount();
    for (const step of account.steps) {
      const risk = core.evaluateRisk({ entry: step.entry, stop: step.stop, side: step.side }, demo.state(now));
      assert.deepEqual(Object.keys(risk).sort(), Object.keys(step.risk).sort(), `conta ${i}: campos do RiskManager`);
      same(risk, step.risk, `conta ${i} ${step.asset}`);
      if (risk.status !== 'APROVADO_PARA_SIMULACAO') continue;
      if (step.error) {
        assert.throws(
          () => demo.open(now, step.asset, step.side, step.risk.quantidade_calculada, step.entry, step.stop),
          { message: step.error },
        );
        continue;
      }
      const position = demo.open(now, step.asset, step.side, step.risk.quantidade_calculada, step.entry, step.stop);
      if (step.close !== null) demo.close(now, position, step.close);
    }
    same(demo.valuation(account.marks), account.valuation, `conta ${i} avaliação`);
    close(demo.dailyPnl(now), account.daily, `conta ${i} PnL do dia`);
  });
});
