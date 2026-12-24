import { html } from '../../assets/js/lib/dom.js';
import * as F from '../../assets/js/lib/format.js';

/** Minigráfico para tabelas. */
export function spark(values, { w = 84, h = 26, tone = '' } = {}) {
  if (!values?.length) return html`<span class="mute">–</span>`;
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const k = hi - lo || 1;
  const pts = values
    .map(
      (v, i) =>
        `${((i / (values.length - 1)) * (w - 2) + 1).toFixed(1)},${(h - 2 - ((v - lo) / k) * (h - 4)).toFixed(1)}`,
    )
    .join(' ');
  return html`<svg class="spark ${tone}" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" aria-hidden="true">
    <polyline points="${pts}" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round" />
  </svg>`;
}

/** Histograma de resultados por operação; perdas e ganhos separados por cor e pela linha do zero. */
export function histogramSVG(bins, { label = 'Distribuição', fmt = (v) => F.num(v, 1) } = {}) {
  if (!bins.length) return html`<p class="mute">Sem operações para distribuir.</p>`;
  const W = 560;
  const H = 170;
  const top = 16;
  const base = H - 24;
  const max = Math.max(...bins.map((b) => b.count));
  const bw = W / bins.length;
  const lo = bins[0].from;
  const hi = bins.at(-1).to;
  const zx = lo < 0 && hi > 0 ? ((0 - lo) / (hi - lo)) * W : null;
  return html`<svg class="histo" viewBox="0 0 ${W} ${H}" role="img" aria-label="${label}">
    ${bins.map((b, i) => {
      const h = (b.count / max) * (base - top);
      const mid = (b.from + b.to) / 2;
      return html`<g
        ><title>${fmt(b.from)} a ${fmt(b.to)}: ${b.count}</title
        ><rect
          class="${mid >= 0 ? 'pos' : 'neg'}"
          x="${(i * bw + 1.5).toFixed(1)}"
          y="${(base - h).toFixed(1)}"
          width="${(bw - 3).toFixed(1)}"
          height="${Math.max(b.count ? 2 : 0, h).toFixed(1)}"
        />${b.count ? html`<text x="${(i * bw + bw / 2).toFixed(1)}" y="${(base - h - 4).toFixed(1)}" text-anchor="middle">${b.count}</text>` : ''}</g
      >`;
    })}
    <line x1="0" x2="${W}" y1="${base}" y2="${base}" />
    ${zx === null ? '' : html`<line class="zero" x1="${zx.toFixed(1)}" x2="${zx.toFixed(1)}" y1="${top - 8}" y2="${base}" /><text x="${zx.toFixed(1)}" y="${H - 8}" text-anchor="middle">0</text>`}
    <text x="0" y="${H - 8}">${fmt(lo)}</text>
    <text x="${W}" y="${H - 8}" text-anchor="end">${fmt(hi)}</text>
  </svg>`;
}

/** Barras horizontais divergentes com intervalo de confiança. */
export function intervalSVG({ value, ci, extent, tone = '' }) {
  const W = 220;
  const x = (v) => ((v + extent) / (2 * extent)) * W;
  const c = (v) => Math.max(1, Math.min(W - 1, x(v))).toFixed(1);
  return html`<svg class="ci ${tone}" viewBox="0 0 ${W} 22" aria-hidden="true">
    <line class="axis" x1="${W / 2}" x2="${W / 2}" y1="1" y2="21" />
    <line class="range" x1="${c(ci[0])}" x2="${c(ci[1])}" y1="11" y2="11" />
    <circle cx="${c(value)}" cy="11" r="4" />
  </svg>`;
}
