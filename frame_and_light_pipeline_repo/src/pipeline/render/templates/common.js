window.MOTION_TEMPLATES = window.MOTION_TEMPLATES || {};

window.MotionCommon = {
  BG: "#141414",
  CARD: "#1E1E1C",
  PAPER: "#F5F5F0",
  INK: "#F5F5F0",
  INK_DARK: "#141414",
  MUTED: "#9A9A92",
  ACCENT: "#D95D39",
  ACCENT_SOFT: "#E88B6E",
  SLATE: "#7C8F9D",
  HAIRLINE: "rgba(245,245,240,0.16)",

  clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v));
  },
  lerp(a, b, t) {
    return a + (b - a) * t;
  },
  easeOutExpo(t) {
    t = Math.max(0, Math.min(1, t));
    return t === 1 ? 1 : 1 - Math.pow(2, -10 * t);
  },
  easeOutBack(t) {
    t = Math.max(0, Math.min(1, t));
    const c1 = 1.70158;
    const c3 = c1 + 1;
    return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
  },
  easeInOutCubic(t) {
    t = Math.max(0, Math.min(1, t));
    return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  },
  escapeHtml(str) {
    return String(str)
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  },
  // Classic Vox 10fps tactile stop-motion micro-wiggle for hand-drawn & taped elements
  wiggle(frameIdx, seed = 1, amp = 1.4) {
    const step = Math.floor((frameIdx || 0) / 3);
    const v = Math.sin(step * 12.9898 + seed * 78.233) * 43758.5453;
    return ((v - Math.floor(v)) * 2 - 1) * amp;
  },
  // Vox editorial newspaper / archival card with drop shadow, registration crosses, & optional paper tape
  paperCard(x, y, w, h, opts = {}) {
    const fill = opts.light ? "#F5F5F0" : "#1C1C1A";
    const stroke = opts.light ? "#141414" : "rgba(245,245,240,0.28)";
    const rot = opts.rot || 0;
    const cx = x + w / 2;
    const cy = y + h / 2;
    const tape = opts.tape
      ? `<rect x="${cx - 46}" y="${y - 12}" width="92" height="22" fill="#D95D39" fill-opacity="0.82" transform="rotate(${(rot * -1.4).toFixed(1)} ${cx} ${y})" />`
      : "";
    return `
      <g transform="rotate(${rot.toFixed(2)} ${cx} ${cy})">
        <rect x="${x + 10}" y="${y + 12}" width="${w}" height="${h}" fill="#080808" fill-opacity="0.62" />
        <rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${fill}" stroke="${stroke}" stroke-width="2" />
        ${tape}
      </g>
    `;
  },
  // Vox terracotta highlighter marker swipe behind text
  highlighterPill(x, y, w, h, progress, color = "#D95D39") {
    const sw = Math.max(0, w * this.easeOutExpo(this.clamp(progress, 0, 1)));
    return `<rect x="${x}" y="${y}" width="${sw.toFixed(1)}" height="${h}" fill="${color}" />`;
  },
  // Vox animated hand-drawn callout arrow with stroke-dashoffset draw-in
  calloutArrow(x1, y1, cx, cy, x2, y2, drawP, color = "#D95D39") {
    const p = this.easeOutExpo(this.clamp(drawP, 0, 1));
    if (p <= 0.02) return "";
    const len = 420;
    const dash = len * (1 - p);
    const angle = Math.atan2(y2 - cy, x2 - cx);
    const ah = 12;
    const ax1 = x2 - ah * Math.cos(angle - 0.45);
    const ay1 = y2 - ah * Math.sin(angle - 0.45);
    const ax2 = x2 - ah * Math.cos(angle + 0.45);
    const ay2 = y2 - ah * Math.sin(angle + 0.45);
    const headOp = p > 0.78 ? (p - 0.78) / 0.22 : 0;
    return `
      <path d="M ${x1} ${y1} Q ${cx} ${cy} ${x2} ${y2}"
        fill="none" stroke="${color}" stroke-width="3.2" stroke-linecap="round"
        stroke-dasharray="${len}" stroke-dashoffset="${dash.toFixed(1)}" />
      <path d="M ${ax1.toFixed(1)} ${ay1.toFixed(1)} L ${x2} ${y2} L ${ax2.toFixed(1)} ${ay2.toFixed(1)}"
        fill="none" stroke="${color}" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round" opacity="${headOp.toFixed(2)}" />
    `;
  },
  // 35mm filmstrip sprocket holes along top and bottom edge of an archival frame
  filmSprockets(x, y, w, h, count = 12) {
    let out = "";
    const gap = w / count;
    for (let i = 0; i < count; i++) {
      const sx = x + i * gap + gap * 0.26;
      const sw = gap * 0.48;
      out += `<rect x="${sx.toFixed(1)}" y="${(y + 7).toFixed(1)}" width="${sw.toFixed(1)}" height="11" rx="2" fill="#141414" />`;
      out += `<rect x="${sx.toFixed(1)}" y="${(y + h - 18).toFixed(1)}" width="${sw.toFixed(1)}" height="11" rx="2" fill="#141414" />`;
    }
    return out;
  },
  // Editorial drafting registration crosshairs
  regMarks(x, y, w, h) {
    const pts = [[x, y], [x + w, y], [x, y + h], [x + w, y + h]];
    return pts.map(([px, py]) => `
      <line x1="${px - 10}" y1="${py}" x2="${px + 10}" y2="${py}" stroke="rgba(245,245,240,0.38)" stroke-width="1.6" />
      <line x1="${px}" y1="${py - 10}" x2="${px}" y2="${py + 10}" stroke="rgba(245,245,240,0.38)" stroke-width="1.6" />
    `).join("");
  },
};
