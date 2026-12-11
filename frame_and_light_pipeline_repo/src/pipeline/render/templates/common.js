window.MOTION_TEMPLATES = window.MOTION_TEMPLATES || {};

window.MotionCommon = {
  BG: "#111110",
  CARD: "#1B1A18",
  PAPER: "#F7F4EC",
  NEWSPRINT: "#24221F",
  INK: "#141413",
  INK_DARK: "#141413",
  CREAM: "#F5F3EC",
  MUTED: "#B5B0A4",
  YELLOW: "#F6C82E",
  ACCENT: "#E04D34",
  ACCENT_SOFT: "#EE826A",
  SLATE: "#3B7EA1",
  TAPE: "#D8C089",
  HAIRLINE: "rgba(245,243,236,0.22)",
  SHADOW: "rgba(0,0,0,0.48)",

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

  step12Progress(p) {
    return this.clamp(p, 0, 1);
  },

  wiggle(frameIdx, seed = 1, amp = 0.35) {
    const t = (frameIdx || 0) / 30.0;
    return Math.sin(t * 2.1 + seed * 1.7) * amp;
  },

  coverPhoto(photoUrl, clipId, x, y, w, h, scale = 1.0, panX = 0, panY = 0) {
    if (!photoUrl) {
      return `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="#1E1D1B" />`;
    }
    const cx = x + w / 2;
    const cy = y + h / 2;
    return `
      <g clip-path="url(#${clipId})">
        <rect x="${x}" y="${y}" width="${w}" height="${h}" fill="#141413" />
        <image href="${photoUrl}" x="${x}" y="${y}" width="${w}" height="${h}"
          preserveAspectRatio="xMidYMid slice"
          transform="translate(${(cx + panX).toFixed(2)} ${(cy + panY).toFixed(2)}) scale(${scale.toFixed(4)}) translate(${(-cx).toFixed(2)} ${(-cy).toFixed(2)})" />
      </g>
    `;
  },

  viewfinderCorners(x, y, w, h, len = 26, color = "#F6C82E", strokeW = 3.5) {
    return `
      <g stroke="${color}" stroke-width="${strokeW}" fill="none" stroke-linecap="square">
        <path d="M ${x} ${y + len} L ${x} ${y} L ${x + len} ${y}" />
        <path d="M ${x + w - len} ${y} L ${x + w} ${y} L ${x + w} ${y + len}" />
        <path d="M ${x} ${y + h - len} L ${x} ${y + h} L ${x + len} ${y + h}" />
        <path d="M ${x + w - len} ${y + h} L ${x + w} ${y + h} L ${x + w} ${y + h - len}" />
      </g>
    `;
  },

  maskingTape(cx, cy, w = 114, h = 24, rot = -3) {
    const x = cx - w / 2;
    const y = cy - h / 2;
    return `
      <g transform="rotate(${rot.toFixed(1)} ${cx.toFixed(1)} ${cy.toFixed(1)})">
        <polygon points="${x + 4},${y} ${x + w - 3},${y + 1} ${x + w},${y + h - 2} ${x + 2},${y + h}"
          fill="${this.TAPE}" fill-opacity="0.72" stroke="rgba(255,255,255,0.18)" stroke-width="1" />
      </g>
    `;
  },

  pushPin(x, y, dropP = 1, color = "#E04D34") {
    const t = this.easeOutBack(this.clamp(dropP, 0, 1));
    const lift = this.lerp(-30, 0, t);
    const op = this.clamp(dropP * 3, 0, 1);
    return `
      <g opacity="${op.toFixed(2)}" transform="translate(0, ${lift.toFixed(1)})">
        <circle cx="${x}" cy="${y}" r="11" fill="${color}" stroke="${this.CREAM}" stroke-width="2.5" />
        <circle cx="${x}" cy="${y}" r="3.5" fill="${this.CREAM}" />
      </g>
    `;
  },

  newsClipping(x, y, w, h, rot = -1.2, masthead = "FRAME & LIGHT // STUDY") {
    const cx = x + w / 2;
    const cy = y + h / 2;
    return `
      <g transform="rotate(${rot.toFixed(2)} ${cx.toFixed(1)} ${cy.toFixed(1)})">
        <rect x="${x + 10}" y="${y + 14}" width="${w}" height="${h}" rx="6" fill="rgba(0,0,0,0.42)" />
        <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="6" fill="rgba(24,23,21,0.88)" stroke="rgba(245,243,236,0.18)" stroke-width="1.6" />
        <text x="${x + 22}" y="${y + 26}" font-family="DejaVu Sans Mono, monospace" font-size="11" font-weight="800" letter-spacing="2.2" fill="rgba(245,243,236,0.48)">${this.escapeHtml(masthead)}</text>
      </g>
    `;
  },

  mapBackdrop(x, y, w, h, routeP = 1) {
    const rp = this.easeOutExpo(this.clamp(routeP, 0, 1));
    return `
      <g opacity="0.55">
        <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="8" fill="rgba(18,18,17,0.52)" stroke="rgba(245,243,236,0.12)" stroke-width="1.2" />
        <line x1="${x}" y1="${(y + h * 0.33).toFixed(1)}" x2="${(x + w * rp).toFixed(1)}" y2="${(y + h * 0.33).toFixed(1)}" stroke="rgba(245,243,236,0.08)" stroke-width="1" />
        <line x1="${x}" y1="${(y + h * 0.66).toFixed(1)}" x2="${(x + w * rp).toFixed(1)}" y2="${(y + h * 0.66).toFixed(1)}" stroke="rgba(245,243,236,0.08)" stroke-width="1" />
      </g>
    `;
  },

  highlighterPill(x, y, w, h, progress, color = "#F6C82E") {
    const sw = Math.max(0, w * this.easeOutExpo(this.clamp(progress, 0, 1)));
    return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${sw.toFixed(1)}" height="${h.toFixed(1)}" rx="4" fill="${color}" />`;
  },

  calloutArrow(x1, y1, cx, cy, x2, y2, drawP, color = "#F6C82E") {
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
    const headOp = p > 0.7 ? (p - 0.7) / 0.3 : 0;
    return `
      <path d="M ${x1} ${y1} Q ${cx} ${cy} ${x2} ${y2}"
        fill="none" stroke="${color}" stroke-width="4" stroke-linecap="round"
        stroke-dasharray="${len}" stroke-dashoffset="${dash.toFixed(1)}" />
      <path d="M ${ax1.toFixed(1)} ${ay1.toFixed(1)} L ${x2} ${y2} L ${ax2.toFixed(1)} ${ay2.toFixed(1)}"
        fill="none" stroke="${color}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round" opacity="${headOp.toFixed(2)}" />
    `;
  },

  handUnderline(x1, y, x2, drawP, color = "#E04D34") {
    const p = this.easeOutExpo(this.clamp(drawP, 0, 1));
    const curX = this.lerp(x1, x2, p);
    return `<line x1="${x1}" y1="${y}" x2="${curX.toFixed(1)}" y2="${y}" stroke="${color}" stroke-width="5" stroke-linecap="round" />`;
  },

  odometerStat(text, x, y, fontSize, revealP, color = "#141413", clipId = "odoClip") {
    const t = this.easeOutExpo(this.clamp(revealP, 0, 1));
    const slideY = this.lerp(fontSize * 1.15, 0, t);
    return `
      <clipPath id="${clipId}">
        <rect x="60" y="${(y - fontSize * 0.95).toFixed(1)}" width="800" height="${(fontSize * 1.25).toFixed(1)}" />
      </clipPath>
      <g clip-path="url(#${clipId})">
        <text x="${x}" y="${(y + slideY).toFixed(1)}" text-anchor="middle"
          font-family="Inter, DejaVu Sans, sans-serif" font-size="${fontSize}" font-weight="900" letter-spacing="-1.5" fill="${color}">${this.escapeHtml(text)}</text>
      </g>
    `;
  },

  filmSprockets(x, y, w, h, count = 12) {
    let out = "";
    const gap = w / count;
    for (let i = 0; i < count; i++) {
      const sx = x + i * gap + gap * 0.26;
      const sw = gap * 0.48;
      out += `<rect x="${sx.toFixed(1)}" y="${(y + 7).toFixed(1)}" width="${sw.toFixed(1)}" height="10" rx="2" fill="rgba(245,243,236,0.22)" />`;
      out += `<rect x="${sx.toFixed(1)}" y="${(y + h - 17).toFixed(1)}" width="${sw.toFixed(1)}" height="10" rx="2" fill="rgba(245,243,236,0.22)" />`;
    }
    return out;
  },

  regMarks(x, y, w, h) {
    const pts = [[x, y], [x + w, y], [x, y + h], [x + w, y + h]];
    return pts.map(([px, py]) => `
      <line x1="${px - 8}" y1="${py}" x2="${px + 8}" y2="${py}" stroke="rgba(245,243,236,0.22)" stroke-width="1.4" />
      <line x1="${px}" y1="${py - 8}" x2="${px}" y2="${py + 8}" stroke="rgba(245,243,236,0.22)" stroke-width="1.4" />
    `).join("");
  },
};
