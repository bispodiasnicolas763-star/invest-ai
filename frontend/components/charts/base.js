/** Base dos gráficos em Canvas: densidade de pixels, redimensionamento, cores do tema. */
const live = new Set();
export const redrawAll = () => {
  for (const c of live) {
    c.readTheme();
    c.schedule();
  }
};

export class CanvasChart {
  constructor(host, { height = 220, label = 'Gráfico', signal, interactive = false } = {}) {
    this.host = host;
    this.heightOpt = height;
    this.canvas = document.createElement('canvas');
    this.canvas.setAttribute('role', 'img');
    this.canvas.setAttribute('aria-label', label);
    if (interactive) this.canvas.tabIndex = 0;
    this.host.append(this.canvas);
    this.ctx = this.canvas.getContext('2d');
    this.w = 0;
    this.h = 0;
    this.pending = 0;
    this.readTheme();
    this.ro = new ResizeObserver(() => this.resize());
    this.ro.observe(this.host);
    live.add(this);
    signal?.addEventListener('abort', () => this.destroy(), { once: true });
    document.fonts?.ready.then(() => this.schedule());
    this.resize();
  }

  readTheme() {
    const s = getComputedStyle(document.documentElement);
    const v = (n) => s.getPropertyValue(n).trim();
    this.c = {
      bg: v('--surface'),
      tx: v('--tx'),
      tx2: v('--tx-2'),
      tx3: v('--tx-3'),
      grid: v('--grid'),
      line: v('--line-strong'),
      raised: v('--raised'),
      accent: v('--accent'),
      pos: v('--pos'),
      neg: v('--neg'),
      warn: v('--warn'),
      info: v('--info'),
      s1: v('--s1'),
      s2: v('--s2'),
      s3: v('--s3'),
      s4: v('--s4'),
      s5: v('--s5'),
    };
    this.fontPx = Math.round(parseFloat(s.fontSize) * 0.72);
    this.font = `500 ${this.fontPx}px Archivo, system-ui, sans-serif`;
  }

  color(name) {
    return this.c[name] ?? name;
  }

  resize() {
    const w = Math.floor(this.host.clientWidth);
    if (!w) return;
    const h = typeof this.heightOpt === 'function' ? this.heightOpt(w) : this.heightOpt;
    const dpr = Math.min(3, window.devicePixelRatio || 1);
    if (w === this.w && h === this.h && dpr === this.dpr) return;
    Object.assign(this, { w, h, dpr });
    this.canvas.width = Math.round(w * dpr);
    this.canvas.height = Math.round(h * dpr);
    this.canvas.style.height = `${h}px`;
    this.schedule();
  }

  schedule() {
    if (this.pending || !this.w) return;
    this.pending = requestAnimationFrame(() => {
      this.pending = 0;
      const { ctx } = this;
      ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
      ctx.clearRect(0, 0, this.w, this.h);
      ctx.font = this.font;
      ctx.lineJoin = 'round';
      this.draw(ctx);
      this.canvas.dataset.drawn = '1';
    });
  }

  watermark(ctx, text, x, y) {
    if (!text) return;
    ctx.save();
    ctx.globalAlpha = 0.16;
    ctx.fillStyle = this.c.tx2;
    ctx.font = `700 ${Math.round(this.fontPx * 1.7)}px Archivo, system-ui, sans-serif`;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'alphabetic';
    ctx.fillText(text, x, y);
    ctx.restore();
  }

  destroy() {
    cancelAnimationFrame(this.pending);
    this.ro.disconnect();
    live.delete(this);
    this.canvas.remove();
  }
}

/** Marcas "redondas" para o eixo de valores. */
export function ticks(min, max, count) {
  const span = max - min;
  if (!(span > 0)) return [min];
  const raw = span / Math.max(1, count);
  const mag = 10 ** Math.floor(Math.log10(raw));
  const n = raw / mag;
  const step = (n < 1.5 ? 1 : n < 3 ? 2 : n < 7 ? 5 : 10) * mag;
  const out = [];
  for (let v = Math.ceil(min / step) * step; v <= max + step * 1e-6; v += step)
    out.push(Math.abs(v) < step * 1e-6 ? 0 : v);
  return out;
}
