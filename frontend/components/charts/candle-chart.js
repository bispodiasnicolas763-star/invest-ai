import { CanvasChart, ticks } from './base.js';
import * as F from '../../assets/js/lib/format.js';

/**
 * Candles com volume, sobreposições e painel inferior.
 * Toque: arrastar na horizontal move, pinça aproxima, tocar mostra a barra.
 * Mouse: passar mostra a barra, arrastar move, roda aproxima quando o gráfico tem foco.
 * Teclado: setas, + e −, Home e End.
 */
export class CandleChart extends CanvasChart {
  constructor(host, opts) {
    super(host, { ...opts, interactive: true });
    this.canvas.classList.add('pan');
    this.count = 0;
    this.end = 0;
    this.cross = null;
    this.pointers = new Map();
    this.set(opts, true);
    this.bind(opts.signal);
  }

  set(opts, reset = false) {
    this.opts = { type: 'velas', overlays: [], band: null, lower: null, volume: true, ...this.opts, ...opts };
    if (reset || !this.count) {
      this.count = Math.min(this.opts.bars.length, this.w < 520 ? 60 : this.w < 900 ? 100 : 140);
      this.end = this.opts.bars.length;
      this.cross = null;
    }
    this.clamp();
    this.schedule();
  }

  clamp() {
    const n = this.opts.bars.length;
    this.count = Math.max(Math.min(20, n), Math.min(n, this.count));
    this.end = Math.max(Math.min(this.count, n), Math.min(n + this.count * 0.08, this.end));
  }

  zoom(f, anchor = 1) {
    const before = this.count;
    this.count *= f;
    this.clamp();
    this.end -= (before - this.count) * (1 - anchor);
    this.clamp();
    this.schedule();
  }

  setCross(i) {
    const v = i === null ? null : Math.max(0, Math.min(this.opts.bars.length - 1, i));
    if (v === this.cross) return;
    this.cross = v;
    this.schedule();
    this.opts.onHover?.(v);
  }

  indexAt(px) {
    return Math.floor(this.end - this.count + (px / this.plotW) * this.count);
  }

  bind(signal) {
    const el = this.canvas;
    const o = { signal };
    let last = null;
    let moved = 0;
    let pinch = 0;
    const px = (e) => e.clientX - el.getBoundingClientRect().left;
    el.addEventListener(
      'pointerdown',
      (e) => {
        this.pointers.set(e.pointerId, px(e));
        last = px(e);
        moved = 0;
        if (this.pointers.size === 2) pinch = this.dist();
        try {
          el.setPointerCapture(e.pointerId);
        } catch {
          /* ponteiro sintético */
        }
      },
      o,
    );
    el.addEventListener(
      'pointermove',
      (e) => {
        const x = px(e);
        if (!this.pointers.has(e.pointerId)) {
          this.crossY = e.clientY - el.getBoundingClientRect().top;
          this.setCross(x <= this.plotW ? this.indexAt(x) : null);
          this.schedule();
          return;
        }
        this.pointers.set(e.pointerId, x);
        if (this.pointers.size === 2) {
          const d = this.dist();
          if (pinch > 0 && d > 10) {
            const mid = [...this.pointers.values()].reduce((a, b) => a + b, 0) / 2;
            this.zoom(pinch / d, mid / this.plotW);
          }
          pinch = d;
          return;
        }
        const dx = x - last;
        moved += Math.abs(dx);
        last = x;
        if (moved > 4) {
          this.end -= (dx / this.plotW) * this.count;
          this.clamp();
          this.schedule();
        }
      },
      o,
    );
    const up = (e) => {
      const had = this.pointers.delete(e.pointerId);
      if (had && e.type === 'pointerup' && moved <= 4 && this.pointers.size === 0) {
        this.crossY = null;
        const i = this.indexAt(px(e));
        this.setCross(e.pointerType !== 'mouse' && this.cross === i ? null : i);
      }
      if (this.pointers.size === 1) last = [...this.pointers.values()][0];
    };
    el.addEventListener('pointerup', up, o);
    el.addEventListener('pointercancel', up, o);
    el.addEventListener(
      'pointerleave',
      (e) => {
        if (e.pointerType === 'mouse' && !this.pointers.size) this.setCross(null);
      },
      o,
    );
    el.addEventListener(
      'wheel',
      (e) => {
        if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
          e.preventDefault();
          this.end += (e.deltaX / this.plotW) * this.count;
          this.clamp();
          this.schedule();
          return;
        }
        if (document.activeElement !== el && !e.ctrlKey) return;
        e.preventDefault();
        this.zoom(e.deltaY > 0 ? 1.12 : 0.89, px(e) / this.plotW);
      },
      { signal, passive: false },
    );
    el.addEventListener(
      'keydown',
      (e) => {
        const k = e.key;
        const cur = this.cross ?? this.opts.bars.length - 1;
        const act = {
          ArrowLeft: () => this.setCross(cur - 1),
          ArrowRight: () => this.setCross(cur + 1),
          '+': () => this.zoom(0.8),
          '=': () => this.zoom(0.8),
          '-': () => this.zoom(1.25),
          Home: () => {
            this.end = this.count;
            this.setCross(0);
          },
          End: () => {
            this.end = this.opts.bars.length;
            this.setCross(null);
          },
          Escape: () => this.setCross(null),
        }[k];
        if (!act) return;
        e.preventDefault();
        act();
        if (this.cross !== null) {
          if (this.cross < this.end - this.count) this.end = this.cross + this.count;
          if (this.cross >= this.end) this.end = this.cross + 1;
          this.clamp();
          this.schedule();
        }
      },
      o,
    );
  }

  dist() {
    const [a, b] = [...this.pointers.values()];
    return Math.abs(a - b);
  }

  draw(ctx) {
    const { bars, overlays, band, lower, type, volume, watermark, fmt = F.price } = this.opts;
    if (!bars.length) return;
    const c = this.c;
    const from = Math.max(0, Math.floor(this.end - this.count));
    const to = Math.min(bars.length, Math.ceil(this.end));
    const axisH = 22;
    const lowH = lower ? Math.max(76, Math.round(this.h * 0.23)) : 0;
    const H = this.h - axisH - lowH;
    const top = 10;

    let lo = Infinity;
    let hi = -Infinity;
    let vm = 0;
    for (let i = from; i < to; i++) {
      const b = bars[i];
      lo = Math.min(lo, type === 'velas' ? b.l : b.c);
      hi = Math.max(hi, type === 'velas' ? b.h : b.c);
      vm = Math.max(vm, b.v);
      for (const s of overlays) {
        const v = s.values[i];
        if (v !== null) {
          lo = Math.min(lo, v);
          hi = Math.max(hi, v);
        }
      }
      if (band && band.upper[i] !== null) {
        lo = Math.min(lo, band.lower[i]);
        hi = Math.max(hi, band.upper[i]);
      }
    }
    const pad = (hi - lo || hi * 0.01) * 0.06;
    hi += pad;
    lo -= volume ? (hi - lo) * 0.2 : pad;

    const marks = ticks(lo, hi, Math.max(3, Math.round(H / 56)));
    this.axisW =
      Math.ceil(Math.max(ctx.measureText(fmt(hi)).width, ...marks.map((m) => ctx.measureText(fmt(m)).width))) + 14;
    const W = (this.plotW = this.w - this.axisW);
    const step = W / this.count;
    const x = (i) => (i + 0.5 - (this.end - this.count)) * step;
    const y = (v) => top + (1 - (v - lo) / (hi - lo)) * (H - top);

    ctx.lineWidth = 1;
    ctx.textBaseline = 'middle';
    ctx.textAlign = 'left';
    for (const m of marks) {
      const yy = Math.round(y(m)) + 0.5;
      if (yy < 6 || yy > H - 4) continue;
      ctx.strokeStyle = c.grid;
      ctx.beginPath();
      ctx.moveTo(0, yy);
      ctx.lineTo(W, yy);
      ctx.stroke();
      ctx.fillStyle = c.tx3;
      ctx.fillText(fmt(m), W + 8, yy);
    }

    // Eixo de tempo: marca viradas de dia, mês ou hora conforme a amplitude visível.
    const span = bars[to - 1].t - bars[from].t;
    const every = Math.max(1, Math.ceil(84 / step));
    const tf = span > 300 * 864e5 ? F.monthYear : span > 4 * 864e5 ? F.dateShort : F.time;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'alphabetic';
    for (let i = Math.ceil(from / every) * every; i < to; i += every) {
      const xx = x(i);
      if (xx < 24 || xx > W - 18) continue;
      ctx.strokeStyle = c.grid;
      ctx.beginPath();
      ctx.moveTo(Math.round(xx) + 0.5, 0);
      ctx.lineTo(Math.round(xx) + 0.5, H + lowH);
      ctx.stroke();
      ctx.fillStyle = c.tx3;
      ctx.fillText(tf(bars[i].t), xx, this.h - 6);
    }

    this.watermark(ctx, watermark, 10, 28);
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, W, H);
    ctx.clip();
    const bw = Math.max(1, Math.min(18, step * 0.66));

    if (volume && vm > 0) {
      const vh = H * 0.16;
      ctx.globalAlpha = 0.32;
      for (let i = from; i < to; i++) {
        const b = bars[i];
        ctx.fillStyle = b.c >= b.o ? c.pos : c.neg;
        const hh = (b.v / vm) * vh;
        ctx.fillRect(x(i) - bw / 2, H - hh, bw, hh);
      }
      ctx.globalAlpha = 1;
    }
    if (band) {
      ctx.beginPath();
      let on = false;
      for (let i = from; i < to; i++)
        if (band.upper[i] !== null) {
          on ? ctx.lineTo(x(i), y(band.upper[i])) : ctx.moveTo(x(i), y(band.upper[i]));
          on = true;
        }
      for (let i = to - 1; i >= from; i--) if (band.lower[i] !== null) ctx.lineTo(x(i), y(band.lower[i]));
      ctx.closePath();
      ctx.globalAlpha = 0.08;
      ctx.fillStyle = c.info;
      ctx.fill();
      ctx.globalAlpha = 1;
      for (const k of ['upper', 'lower']) this.series(ctx, band[k], x, y, from, to, c.info, 1, 0.55);
    }

    if (type === 'velas') {
      for (let i = from; i < to; i++) {
        const b = bars[i];
        const up = b.c >= b.o;
        const col = up ? c.pos : c.neg;
        const xx = Math.round(x(i));
        ctx.strokeStyle = col;
        ctx.fillStyle = col;
        ctx.beginPath();
        ctx.moveTo(xx + 0.5, y(b.h));
        ctx.lineTo(xx + 0.5, y(b.l));
        ctx.stroke();
        const yo = y(Math.max(b.o, b.c));
        const hh = Math.max(1, Math.abs(y(b.o) - y(b.c)));
        ctx.fillRect(Math.round(xx - bw / 2) + 0.5, yo, Math.max(1, Math.round(bw)), hh);
      }
    } else
      this.series(
        ctx,
        bars.map((b) => b.c),
        x,
        y,
        from,
        to,
        c.s1,
        1.9,
      );
    for (const s of overlays) this.series(ctx, s.values, x, y, from, to, this.color(s.color), 1.5);
    ctx.restore();

    if (lower) this.drawLower(ctx, lower, { W, y0: H, h: lowH, x, from, to, bw });

    // Último preço
    const last = bars.at(-1);
    const ly = Math.max(8, Math.min(H - 8, y(last.c)));
    const lc = last.c >= last.o ? c.pos : c.neg;
    ctx.save();
    ctx.setLineDash([2, 3]);
    ctx.strokeStyle = lc;
    ctx.globalAlpha = 0.7;
    ctx.beginPath();
    ctx.moveTo(0, ly);
    ctx.lineTo(W, ly);
    ctx.stroke();
    ctx.restore();
    this.label(ctx, fmt(last.c), W, ly, lc, c.bg);

    if (this.cross !== null) {
      const i = this.cross;
      const b = bars[i];
      const xx = Math.round(x(i)) + 0.5;
      if (xx >= 0 && xx <= W) {
        ctx.strokeStyle = c.tx3;
        ctx.setLineDash([3, 3]);
        ctx.beginPath();
        ctx.moveTo(xx, 0);
        ctx.lineTo(xx, H + lowH);
        ctx.stroke();
        const cy = this.crossY != null && this.crossY < H ? this.crossY : y(b.c);
        ctx.beginPath();
        ctx.moveTo(0, cy);
        ctx.lineTo(W, cy);
        ctx.stroke();
        ctx.setLineDash([]);
        this.label(ctx, fmt(lo + (1 - (cy - top) / (H - top)) * (hi - lo)), W, cy, c.line, c.tx);
        const text = F.dateTime(b.t);
        const tw = ctx.measureText(text).width + 12;
        const tx = Math.max(0, Math.min(W - tw, xx - tw / 2));
        ctx.fillStyle = c.line;
        ctx.fillRect(tx, this.h - axisH + 2, tw, axisH - 4);
        ctx.fillStyle = c.tx;
        ctx.textAlign = 'left';
        ctx.textBaseline = 'middle';
        ctx.fillText(text, tx + 6, this.h - axisH / 2);
      }
    }
  }

  label(ctx, text, x, y, bg, fg) {
    const h = this.fontPx + 7;
    ctx.fillStyle = bg;
    ctx.fillRect(x + 1, y - h / 2, this.axisW - 1, h);
    ctx.fillStyle = fg;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(text, x + 8, y + 0.5);
  }

  series(ctx, values, x, y, from, to, color, width = 1.5, alpha = 1) {
    ctx.beginPath();
    let on = false;
    for (let i = from; i < to; i++) {
      const v = values[i];
      if (v === null || v === undefined) {
        on = false;
        continue;
      }
      on ? ctx.lineTo(x(i), y(v)) : ctx.moveTo(x(i), y(v));
      on = true;
    }
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.globalAlpha = alpha;
    ctx.stroke();
    ctx.globalAlpha = 1;
    ctx.lineWidth = 1;
  }

  drawLower(ctx, L, { W, y0, h, x, from, to, bw }) {
    const c = this.c;
    const all = [];
    for (const s of L.series) for (let i = from; i < to; i++) if (s.values[i] !== null) all.push(s.values[i]);
    if (L.hist) for (let i = from; i < to; i++) if (L.hist[i] !== null) all.push(L.hist[i]);
    if (!all.length) return;
    let lo = L.min ?? Math.min(...all);
    let hi = L.max ?? Math.max(...all);
    if (L.hist) {
      const m = Math.max(Math.abs(lo), Math.abs(hi));
      lo = -m;
      hi = m;
    }
    if (hi === lo) hi += 1;
    const y = (v) => y0 + 18 + (1 - (v - lo) / (hi - lo)) * (h - 26);
    ctx.strokeStyle = c.line;
    ctx.beginPath();
    ctx.moveTo(0, y0 + 0.5);
    ctx.lineTo(this.w, y0 + 0.5);
    ctx.stroke();
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, y0, W, h);
    ctx.clip();
    for (const g of L.guides ?? []) {
      ctx.setLineDash([2, 4]);
      ctx.strokeStyle = c.tx3;
      ctx.globalAlpha = 0.6;
      ctx.beginPath();
      ctx.moveTo(0, y(g));
      ctx.lineTo(W, y(g));
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.globalAlpha = 1;
    }
    if (L.hist)
      for (let i = from; i < to; i++) {
        const v = L.hist[i];
        if (v === null) continue;
        ctx.fillStyle = v >= 0 ? c.pos : c.neg;
        ctx.globalAlpha = 0.55;
        ctx.fillRect(x(i) - bw / 2, Math.min(y(0), y(v)), bw, Math.max(1, Math.abs(y(v) - y(0))));
        ctx.globalAlpha = 1;
      }
    for (const s of L.series) this.series(ctx, s.values, x, y, from, to, this.color(s.color), 1.5);
    ctx.restore();
    ctx.textAlign = 'left';
    ctx.textBaseline = 'alphabetic';
    ctx.fillStyle = c.tx2;
    ctx.fillText(L.label, 4, y0 + 14);
    ctx.textBaseline = 'middle';
    ctx.fillStyle = c.tx3;
    for (const g of L.guides ?? [lo, hi])
      ctx.fillText(L.fmt ? L.fmt(g) : F.num(g, 2), W + 8, Math.min(y0 + h - 8, Math.max(y0 + 10, y(g))));
  }
}
