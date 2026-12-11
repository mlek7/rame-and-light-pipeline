window.MOTION_TEMPLATES = window.MOTION_TEMPLATES || {};

window.MotionCommon = {
  // Authentic Vox Editorial Paper-Collage Palette
  BG: "#F2E9D8",
  CARD: "#FFFDF7",
  PAPER: "#FFFDF7",
  NEWSPRINT: "#EAE0CB",
  INK: "#1B1A18",
  INK_DARK: "#1B1A18",
  MUTED: "#6F685C",
  YELLOW: "#F6C82E",
  ACCENT: "#D6452E",
  ACCENT_SOFT: "#E88B6E",
  SLATE: "#2E5E7E",
  TAPE: "#E3CFA0",
  HAIRLINE: "rgba(27,26,24,0.18)",
  SHADOW: "rgba(28,22,14,0.22)",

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

  // Quantize animation progress to tactile ~12fps stepped increments (Vox After Effects Posterize Time feel!)
  step12Progress(p, durationSec = 4.0) {
    const steps = Math.max(8, Math.round(durationSec * 12));
    return Math.min(1, Math.floor(this.clamp(p, 0, 1) * steps) / steps);
  },

  // Classic Vox 12fps tactile stop-motion micro-wiggle for cutouts, tape, & hand-drawn ink
  wiggle(frameIdx, seed = 1, amp = 1.3) {
    const step = Math.floor((frameIdx || 0) / 2.5);
    const v = Math.sin(step * 12.9898 + seed * 78.233) * 43758.5453;
    return ((v - Math.floor(v)) * 2 - 1) * amp;
  },

  // Translucent warm archival masking tape strip with subtle angled torn edges
  maskingTape(cx, cy, w = 114, h = 26, rot = -3) {
    const x = cx - w / 2;
    const y = cy - h / 2;
    return `
      <g transform="rotate(${rot.toFixed(1)} ${cx.toFixed(1)} ${cy.toFixed(1)})">
        <polygon points="${x + 4},${y} ${x + w - 3},${y + 1} ${x + w},${y + h - 2} ${x + 2},${y + h}"
          fill="${this.TAPE}" fill-opacity="0.86" stroke="rgba(27,26,24,0.16)" stroke-width="1" />
        <line x1="${x + 8}" y1="${y + h * 0.5}" x2="${x + w - 8}" y2="${y + h * 0.5}"
          stroke="rgba(255,255,255,0.28)" stroke-width="1" stroke-dasharray="6 4" />
      </g>
    `;
  },

  // Animated 2.5D Vox map push-pin with bouncing drop shadow
  pushPin(x, y, dropP = 1, color = "#D6452E") {
    const t = this.easeOutBack(this.clamp(dropP, 0, 1));
    const lift = this.lerp(-42, 0, t);
    const op = this.clamp(dropP * 3, 0, 1);
    return `
      <g opacity="${op.toFixed(2)}">
        <ellipse cx="${(x + 4).toFixed(1)}" cy="${(y + 14).toFixed(1)}" rx="${(11 * t).toFixed(1)}" ry="${(4.5 * t).toFixed(1)}" fill="rgba(27,26,24,0.28)" />
        <g transform="translate(0, ${lift.toFixed(1)})">
          <path d="M ${x} ${y + 12} C ${x - 15} ${y - 4} ${x - 17} ${y - 24} ${x} ${y - 24} C ${x + 17} ${y - 24} ${x + 15} ${y - 4} ${x} ${y + 12} Z"
            fill="${color}" stroke="${this.INK}" stroke-width="2.4" />
          <circle cx="${x}" cy="${y - 10}" r="5.5" fill="${this.PAPER}" stroke="${this.INK}" stroke-width="1.8" />
        </g>
      </g>
    `;
  },

  // Layered archival newspaper clipping background card (authentic Vox editorial texture!)
  newsClipping(x, y, w, h, rot = -2.2, masthead = "THE VISUAL ARCHIVE // FIELD NOTES") {
    const cx = x + w / 2;
    const cy = y + h / 2;
    let lines = "";
    for (let i = 0; i < 6; i++) {
      const ly = y + 54 + i * 24;
      const lw = w - 48 - (i % 3) * 32;
      if (ly < y + h - 22) {
        lines += `<rect x="${x + 24}" y="${ly}" width="${Math.max(60, lw)}" height="7" fill="rgba(27,26,24,0.09)" />`;
      }
    }
    return `
      <g transform="rotate(${rot.toFixed(2)} ${cx.toFixed(1)} ${cy.toFixed(1)})">
        <rect x="${x + 8}" y="${y + 10}" width="${w}" height="${h}" fill="${this.SHADOW}" />
        <rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${this.NEWSPRINT}" stroke="${this.INK}" stroke-width="2" />
        <line x1="${x + 18}" y1="${y + 34}" x2="${x + w - 18}" y2="${y + 34}" stroke="${this.INK}" stroke-width="2" />
        <line x1="${x + 18}" y1="${y + 39}" x2="${x + w - 18}" y2="${y + 39}" stroke="${this.INK}" stroke-width="0.9" />
        <text x="${x + 20}" y="${y + 26}" font-family="DejaVu Sans Mono, monospace" font-size="11" font-weight="800" letter-spacing="2" fill="${this.MUTED}">${this.escapeHtml(masthead)}</text>
        ${lines}
      </g>
    `;
  },

  // Subtle vintage map contour lines + animated dotted route path + coordinates
  mapBackdrop(x, y, w, h, routeP = 1) {
    const rp = this.easeOutExpo(this.clamp(routeP, 0, 1));
    const routeLen = 520;
    return `
      <g opacity="0.72">
        <rect x="${x}" y="${y}" width="${w}" height="${h}" fill="#EBE1CC" stroke="rgba(27,26,24,0.22)" stroke-width="1.5" />
        <path d="M ${x + 30} ${y + h * 0.35} Q ${x + w * 0.32} ${y + h * 0.14} ${x + w * 0.62} ${y + h * 0.38} T ${x + w - 24} ${y + h * 0.28}"
          fill="none" stroke="rgba(46,94,126,0.22)" stroke-width="2" />
        <path d="M ${x + 20} ${y + h * 0.72} Q ${x + w * 0.38} ${y + h * 0.52} ${x + w * 0.7} ${y + h * 0.76} T ${x + w - 20} ${y + h * 0.62}"
          fill="none" stroke="rgba(46,94,126,0.20)" stroke-width="2" />
        <path d="M ${x + 80} ${y + h - 50} Q ${x + w * 0.45} ${y + h * 0.45} ${x + w - 85} ${y + 85}"
          fill="none" stroke="${this.ACCENT}" stroke-width="3" stroke-dasharray="9 7"
          stroke-dashoffset="${(routeLen * (1 - rp)).toFixed(1)}" stroke-opacity="0.65" />
        <text x="${x + 16}" y="${y + 22}" font-family="DejaVu Sans Mono, monospace" font-size="11" font-weight="700" letter-spacing="1.5" fill="rgba(46,94,126,0.65)">48.8566° N, 2.3522° E // VISUAL MAP</text>
      </g>
    `;
  },

  // Signature Vox yellow/crimson highlighter marker sweep behind key text
  highlighterPill(x, y, w, h, progress, color = "#F6C82E") {
    const sw = Math.max(0, w * this.easeOutExpo(this.clamp(progress, 0, 1)));
    return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${sw.toFixed(1)}" height="${h.toFixed(1)}" rx="3" fill="${color}" />`;
  },

  // Hand-drawn animated ink/crimson callout arrow with stroke-dashoffset draw-in
  calloutArrow(x1, y1, cx, cy, x2, y2, drawP, color = "#D6452E") {
    const p = this.easeOutExpo(this.clamp(drawP, 0, 1));
    if (p <= 0.02) return "";
    const len = 460;
    const dash = len * (1 - p);
    const angle = Math.atan2(y2 - cy, x2 - cx);
    const ah = 14;
    const ax1 = x2 - ah * Math.cos(angle - 0.48);
    const ay1 = y2 - ah * Math.sin(angle - 0.48);
    const ax2 = x2 - ah * Math.cos(angle + 0.48);
    const ay2 = y2 - ah * Math.sin(angle + 0.48);
    const headOp = p > 0.72 ? (p - 0.72) / 0.28 : 0;
    return `
      <path d="M ${x1} ${y1} Q ${cx} ${cy} ${x2} ${y2}"
        fill="none" stroke="${color}" stroke-width="4" stroke-linecap="round"
        stroke-dasharray="${len}" stroke-dashoffset="${dash.toFixed(1)}" />
      <path d="M ${ax1.toFixed(1)} ${ay1.toFixed(1)} L ${x2} ${y2} L ${ax2.toFixed(1)} ${ay2.toFixed(1)}"
        fill="none" stroke="${color}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" opacity="${headOp.toFixed(2)}" />
    `;
  },

  // Animated hand-drawn editorial marker underline
  handUnderline(x1, y, x2, drawP, color = "#D6452E") {
    const p = this.easeOutExpo(this.clamp(drawP, 0, 1));
    const curX = this.lerp(x1, x2, p);
    const midX = (x1 + curX) / 2;
    return `<path d="M ${x1} ${y} Q ${midX.toFixed(1)} ${(y - 4).toFixed(1)} ${curX.toFixed(1)} ${(y + 1).toFixed(1)}" fill="none" stroke="${color}" stroke-width="5" stroke-linecap="round" />`;
  },

  // Odometer-style rolling number / stat reveal inside a clip slot
  odometerStat(text, x, y, fontSize, revealP, color = "#1B1A18", clipId = "odoClip") {
    const t = this.easeOutExpo(this.clamp(revealP, 0, 1));
    const slideY = this.lerp(fontSize * 1.15, 0, t);
    return `
      <clipPath id="${clipId}">
        <rect x="100" y="${(y - fontSize * 0.95).toFixed(1)}" width="720" height="${(fontSize * 1.25).toFixed(1)}" />
      </clipPath>
      <g clip-path="url(#${clipId})">
        <text x="${x}" y="${(y + slideY).toFixed(1)}" text-anchor="middle"
          font-family="Inter, DejaVu Sans, sans-serif" font-size="${fontSize}" font-weight="900" letter-spacing="-1.5" fill="${color}">${this.escapeHtml(text)}</text>
      </g>
    `;
  },

  // 35mm filmstrip sprocket holes along top and bottom edge of an archival frame
  filmSprockets(x, y, w, h, count = 12) {
    let out = "";
    const gap = w / count;
    for (let i = 0; i < count; i++) {
      const sx = x + i * gap + gap * 0.26;
      const sw = gap * 0.48;
      out += `<rect x="${sx.toFixed(1)}" y="${(y + 7).toFixed(1)}" width="${sw.toFixed(1)}" height="10" rx="2" fill="#F2E9D8" />`;
      out += `<rect x="${sx.toFixed(1)}" y="${(y + h - 17).toFixed(1)}" width="${sw.toFixed(1)}" height="10" rx="2" fill="#F2E9D8" />`;
    }
    return out;
  },

  // Editorial drafting registration crosshairs in dark ink on beige paper
  regMarks(x, y, w, h) {
    const pts = [[x, y], [x + w, y], [x, y + h], [x + w, y + h]];
    return pts.map(([px, py]) => `
      <line x1="${px - 10}" y1="${py}" x2="${px + 10}" y2="${py}" stroke="rgba(27,26,24,0.34)" stroke-width="1.6" />
      <line x1="${px}" y1="${py - 10}" x2="${px}" y2="${py + 10}" stroke="rgba(27,26,24,0.34)" stroke-width="1.6" />
    `).join("");
  },
};
