import { html, icon } from '../assets/js/lib/dom.js';
import { moduleById } from '../config/modules.registry.js';

/**
 * Mapa da arquitetura com a contagem da última varredura em cada etapa.
 * As etapas são as de CentralOrchestrator.analyze_asset, na mesma ordem.
 */
export function pipeline(report) {
  const r = report.results;
  const dir = r.filter((x) => x.action !== 'AGUARDAR');
  const ok = r.filter((x) => x.status === 'OPORTUNIDADE_PARA_SIMULACAO');
  const pass = ok.filter((x) => x.risk?.status === 'APROVADO_PARA_SIMULACAO');
  const stop = ok.length - pass.length;
  const opened = r.filter((x) => x.simulation === 'POSICAO_SIMULADA_ABERTA').length;
  const steps = [
    ['data-feed', r.length, r.length === 1 ? 'ativo coletado' : 'ativos coletados'],
    ['market-intel', r.length, 'leituras com ATR'],
    ['strategy-lab', dir.length, dir.length === 1 ? 'sinal direcional' : 'sinais direcionais'],
    ['decision', ok.length, 'com 70 pontos ou mais'],
    [
      'risk',
      pass.length,
      stop ? `aprovadas, ${stop} ${stop === 1 ? 'bloqueada' : 'bloqueadas'}` : 'aprovadas pelo gate',
      stop && !pass.length ? 'shut' : 'gatepost',
    ],
    ['simulation', opened, opened === 1 ? 'posição aberta' : 'posições abertas'],
  ];
  return html`<div class="pipe">
    <div class="pipe-o"><span>Central Orchestrator</span></div>
    <ol class="pipe-l">
      ${steps.map(([id, n, text, cls = '']) => {
        const m = moduleById(id);
        return html`<li class="${cls} ${n === 0 ? 'zero' : ''}">
          <a href="#/${m.page}"><b>${n}</b><span class="pipe-n">${m.name}</span><small>${text}</small></a>
        </li>`;
      })}
      <li class="real">
        <a href="#/risco">${icon('ban')}<span class="pipe-n">Execução real</span><small>desativada</small></a>
      </li>
    </ol>
    <div class="pipe-c">
      <span>Camada consultiva</span>${['ai-core', 'knowledge', 'learning', 'backtest'].map((id) => {
        const m = moduleById(id);
        return html`<a href="#/${m.page}">${m.name}</a>`;
      })}<em>Sem autoridade sobre risco ou registros</em>
    </div>
  </div>`;
}
