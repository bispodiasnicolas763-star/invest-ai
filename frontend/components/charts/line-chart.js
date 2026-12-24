import { CanvasChart, ticks } from './base.js';
import { html, setHTML } from '../../assets/js/lib/dom.js';
import * as F from '../../assets/js/lib/format.js';

/**
 * Séries temporais em linha ou área, com legenda que acompanha o cursor ou o toque.
 * series: [{ name, color, points: [{t, v}], area, dash, width }]
 */
export class LineChart extends CanvasChart {
  constructor(host, opts) {
    host.classList.add('chart');
    const legend = document.createElement('div');
    legend.className = 'chart-legend';
    if (opts.legend !== false) host.append(legend);
    super(host, { ...opts, interactive: true });
    this.legend = legend;
    this.hover = null;
    this.set(opts);
    const move = (e) => {
      const r = this.canvas.getBoundingClientRect();
      this.setHover(this.timeAt(e.clientX - r.left), true);
    };
    const leave = () => this.setHover(null, true);
    const o = { signal: opts.signal };
    this.canvas.addEventListener('pointermove', move, o);
    this.canvas.addEventListener('pointerdown', move, o);
    this.canvas.addEventListener(
      'pointerleave',
      (e) => {
        if (e.pointerType === 'mouse') leave();
      },
      o,
    );
    this.canvas.addEventListener('blur', leave, o);
    this.canvas.addEventListener(
      'keydown',
      (e) => {
        if (!['ArrowLeft', 'ArrowRight', 'Escape'].includes(e.key)) return;
        e.preventDefault();
        if (e.key === 'Escape') return leave();
        const p = this.opts.series[0].points;
        let i = this.hover === null ? p.length - 1 : this.nearest(p, this.hover);
        i = Math.max(
          0,
          Math.min(p.length - 1, i + (e.key === 'ArrowLeft' ? -1 : 1) * Math.max(1, Math.round(p.length / 80))),
        );
        this.setHover(p[i].t, true);
      },
      o,
    );
  }

  set(opts) {
    this.opts = { fmt: (v) => F.num(v, 2), tfmt: F.dateTime, ...this.opts, ...opts };
    const pts = this.opts.series.flatMap((s) => s.points);
    this.t0 = Math.min(...pts.map((p) => p.t));
    this.t1 = Math.max(...pts.map((p) => p.t));
    let lo = Infinity;
    let hi = -Infinity;
    for (const p of pts) {
      if (p.v === null) continue;
      if (p.v < lo) lo = p.v;
      if (p.v > hi) hi = p.v;
    }
    if (this.opts.baseline) {
      lo = Math.min(lo, this.opts.baseline.v);
      hi = Math.max(hi, this.opts.baseline.v);
    }
    if (this.opts.max !== undefined) hi = this.opts.max;
    const pad = (hi - lo || Math.abs(hi) * 0.01 || 1) * 0.08;
    this.lo = lo - pad;
    this.hi = this.opts.max !== undefined ? hi : hi + pad;
    this.drawLegend();
    this.schedule();
  }

  nearest(p, t) {
    let a = 0;
    let b = p.length - 1;
    while (b - a > 1) {
      const m = (a + b) >> 1;
      if (p[m].t < t) a = m;
      else b = m;
    }
    return Math.abs(p[a].t - t) <= Math.abs(p[b].t - t) ? a : b;
  }

  timeAt(x) {
    return this.t0 + Math.min(1, Math.max(0, x / this.plotW)) * (this.t1 - this.t0);
  }
  setHover(t, notify) {
    this.hover = t;
    this.drawLegend();
    this.schedule();
    if (notify) this.opts.onHover?.(t);
  }

  drawLegend() {
    if (this.opts.legend === false) return;
    const { series, fmt, tfmt } = this.opts;
    const main = series[0].points;
    if (!main.length) return;
    const at = this.hover === null ? main.at(-1).t : main[this.nearest(main, this.hover)].t;
    setHTML(
      this.legend,
      html`${series.map((s) => {
          const p = this.hover === null ? s.points.at(-1) : s.points[this.nearest(s.points, this.hover)];
          return html`<span class="lg"
            ><i class="sw ${s.dash ? 'dash' : ''}" data-c="${s.color}"></i>${s.name} <b>${fmt(p?.v)}</b></span
          >`;
        })}<span class="lg-t">${tfmt(at)}</span>`,
    );
  }

  draw(ctx) {
    const { series, fmt, baseline, split, watermark } = this.opts;
    const c = this.c;
    const axisH = 20;
    const top = 8;
    const marks = ticks(this.lo, this.hi, Math.max(2, Math.round(this.h / 52)));
    const afmt = this.opts.axisFmt ?? fmt;
    this.axisW = Math.ceil(Math.max(...marks.map((m) => ctx.measureText(afmt(m)).width), this.opts.minAxis ?? 0)) + 14;
    const W = (this.plotW = this.w - this.axisW);
    const H = this.h - axisH;
    const x = (t) => ((t - this.t0) / (this.t1 - this.t0 || 1)) * W;
    const y = (v) => top + (1 - (v - this.lo) / (this.hi - this.lo || 1)) * (H - top);

    if (split) {
      const sx = x(split.t);
      ctx.fillStyle = c.accent;
      ctx.globalAlpha = 0.06;
      ctx.fillRect(sx, 0, W - sx, H);
      ctx.globalAlpha = 1;
    }

    ctx.textBaseline = 'middle';
    ctx.textAlign = 'left';
    ctx.lineWidth = 1;
    for (const m of marks) {
      const yy = Math.round(y(m)) + 0.5;
      if (yy < 4 || yy > H) continue;
      ctx.strokeStyle = c.grid;
      ctx.beginPath();
      ctx.moveTo(0, yy);
      ctx.lineTo(W, yy);
      ctx.stroke();
      ctx.fillStyle = c.tx3;
      ctx.fillText(afmt(m), W + 8, yy);
    }

    const n = Math.max(2, Math.min(6, Math.floor(W / 92)));
    ctx.textBaseline = 'alphabetic';
    ctx.fillStyle = c.tx3;
    const span = this.t1 - this.t0;
    const tf = span > 400 * 864e5 ? F.monthYear : span > 3 * 864e5 ? F.dateShort : F.time;
    for (let i = 0; i < n; i++) {
      const t = this.t0 + ((i + 0.5) / n) * span;
      ctx.textAlign = 'center';
      ctx.fillText(tf(t), x(t), this.h - 5);
    }

    this.watermark(ctx, watermark, 10, H - 10);

    if (baseline) {
      const yy = Math.round(y(baseline.v)) + 0.5;
      ctx.save();
      ctx.setLineDash([2, 4]);
      ctx.strokeStyle = c.tx3;
      ctx.beginPath();
      ctx.moveTo(0, yy);
      ctx.lineTo(W, yy);
      ctx.stroke();
      ctx.restore();
      if (baseline.label) {
        const p = series[0].points;
        const right = Math.abs(p.at(-1).v - baseline.v) > Math.abs(p[0].v - baseline.v);
        ctx.textAlign = right ? 'right' : 'left';
        ctx.fillStyle = c.tx3;
        ctx.fillText(baseline.label, right ? W - 4 : 4, yy + (right && p.at(-1).v > baseline.v ? 14 : -5));
      }
    }
    if (split) {
      const sx = Math.round(x(split.t)) + 0.5;
      ctx.strokeStyle = c.accent;
      ctx.globalAlpha = 0.6;
      ctx.beginPath();
      ctx.moveTo(sx, 0);
      ctx.lineTo(sx, H);
      ctx.stroke();
      ctx.globalAlpha = 1;
      if (split.label) {
        ctx.textAlign = W - sx > ctx.measureText(split.label).width + 10 ? 'left' : 'right';
        ctx.fillStyle = c.accent;
        ctx.fillText(split.label, sx + (ctx.textAlign === 'left' ? 6 : -6), 14);
      }
    }

    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, W, H + 1);
    ctx.clip();
    for (const s of [...series].reverse()) {
      const col = this.color(s.color);
      const p = s.points;
      const stepBy = Math.max(1, Math.floor(p.length / (W * 1.5)));
      const path = () => {
        ctx.beginPath();
        let on = false;
        for (let i = 0; i < p.length; i += stepBy) {
          const q = i + stepBy >= p.length ? p.at(-1) : p[i];
          if (q.v === null) {
            on = false;
            continue;
          }
          if (on) ctx.lineTo(x(q.t), y(q.v));
          else ctx.moveTo(x(q.t), y(q.v));
          on = true;
        }
      };
      if (s.area) {
        path();
        const base = this.opts.max === 0 ? y(0) : H;
        ctx.lineTo(x(p.at(-1).t), base);
        ctx.lineTo(x(p[0].t), base);
        ctx.closePath();
        const g = ctx.createLinearGradient(0, this.opts.max === 0 ? H : 0, 0, this.opts.max === 0 ? 0 : H);
        g.addColorStop(0, col);
        g.addColorStop(1, 'transparent');
        ctx.globalAlpha = 0.2;
        ctx.fillStyle = g;
        ctx.fill();
        ctx.globalAlpha = 1;
      }
      ctx.strokeStyle = col;
      ctx.lineWidth = s.width ?? 1.75;
      ctx.setLineDash(s.dash ? [5, 4] : []);
      path();
      ctx.stroke();
      ctx.setLineDash([]);
    }
    if (this.hover !== null && series[0].points.length) {
      const p0 = series[0].points[this.nearest(series[0].points, this.hover)];
      const hx = Math.round(x(p0.t)) + 0.5;
      ctx.strokeStyle = c.tx3;
      ctx.lineWidth = 1;
      ctx.beginPath();
      ctx.moveTo(hx, 0);
      ctx.lineTo(hx, H);
      ctx.stroke();
      for (const s of series) {
        const q = s.points[this.nearest(s.points, this.hover)];
        if (!q || q.v === null) continue;
        ctx.beginPath();
        ctx.arc(x(q.t), y(q.v), 3.2, 0, 7);
        ctx.fillStyle = c.bg;
        ctx.fill();
        ctx.strokeStyle = this.color(s.color);
        ctx.lineWidth = 1.75;
        ctx.stroke();
      }
    }
    ctx.restore();
  }
}
