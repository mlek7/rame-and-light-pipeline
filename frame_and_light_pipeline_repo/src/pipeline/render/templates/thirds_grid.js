window.MOTION_TEMPLATES.thirds_grid = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const wig = C.wiggle(frameIdx, 13, 1.2);
  const eased = C.easeInOutCubic(p);

  const x0 = 136, y0 = 148, w = 648, h = 440;
  const x1 = x0 + w / 3, x2 = x0 + (2 * w) / 3;
  const y1 = y0 + h / 3, y2 = y0 + (2 * h) / 3;
  const nodes = [
    { id: 1, x: x1, y: y1 },
    { id: 2, x: x2, y: y1 },
    { id: 3, x: x1, y: y2 },
    { id: 4, x: x2, y: y2 },
  ];
  const active = params.active_nodes || [1, 4];
  const fromN = nodes[(active[0] - 1 + 4) % 4];
  const toN = nodes[(active[active.length - 1] - 1 + 4) % 4];
  const sx = C.lerp(fromN.x, toN.x, eased);
  const sy = C.lerp(fromN.y, toN.y, eased);

  let nodeSvg = "";
  for (const n of nodes) {
    const isAct = active.includes(n.id);
    nodeSvg += `
      <circle cx="${n.x.toFixed(1)}" cy="${n.y.toFixed(1)}" r="${isAct ? 28 : 10}" fill="${isAct ? C.ACCENT : "none"}" fill-opacity="0.22" stroke="${isAct ? C.ACCENT : C.MUTED}" stroke-width="${isAct ? 3 : 1.5}" stroke-dasharray="${isAct ? "8 4" : ""}" />
      <circle cx="${n.x.toFixed(1)}" cy="${n.y.toFixed(1)}" r="5" fill="${isAct ? C.ACCENT : C.PAPER}" />
    `;
  }

  svg.innerHTML = `
    ${C.regMarks(50, 45, 820, 730)}
    <!-- Tilted Polaroid / Magazine Proof Card -->
    <g transform="rotate(-1.4 460 400)">
      <rect x="96" y="96" width="728" height="600" fill="#070707" fill-opacity="0.62" transform="translate(12 14)" />
      <rect x="96" y="96" width="728" height="600" fill="${C.PAPER}" stroke="#141414" stroke-width="2.5" />
      <rect x="400" y="82" width="116" height="26" fill="${C.ACCENT}" transform="rotate(${(-2.5 + wig * 0.3).toFixed(1)} 458 95)" />

      <rect x="${x0}" y="${y0}" width="${w}" height="${h}" fill="#171716" stroke="#141414" stroke-width="2.5" />
      <line x1="${x1.toFixed(1)}" y1="${y0}" x2="${x1.toFixed(1)}" y2="${y0 + h}" stroke="${C.PAPER}" stroke-opacity="0.35" stroke-width="2" />
      <line x1="${x2.toFixed(1)}" y1="${y0}" x2="${x2.toFixed(1)}" y2="${y0 + h}" stroke="${C.PAPER}" stroke-opacity="0.35" stroke-width="2" />
      <line x1="${x0}" y1="${y1.toFixed(1)}" x2="${x0 + w}" y2="${y1.toFixed(1)}" stroke="${C.PAPER}" stroke-opacity="0.35" stroke-width="2" />
      <line x1="${x0}" y1="${y2.toFixed(1)}" x2="${x0 + w}" y2="${y2.toFixed(1)}" stroke="${C.PAPER}" stroke-opacity="0.35" stroke-width="2" />

      <path d="M ${fromN.x.toFixed(1)} ${fromN.y.toFixed(1)} Q ${x0 + w * 0.5} ${y0 + h * 0.14} ${toN.x.toFixed(1)} ${toN.y.toFixed(1)}"
        fill="none" stroke="${C.ACCENT}" stroke-width="3.5" stroke-dasharray="10 7" />
      ${nodeSvg}
      <circle cx="${sx.toFixed(1)}" cy="${sy.toFixed(1)}" r="16" fill="${C.ACCENT}" stroke="${C.PAPER}" stroke-width="3" />

      ${C.calloutArrow(595, 225, 535, 225, fromN.x + 28, fromN.y - 10, C.clamp(p * 2.3, 0, 1), C.ACCENT)}
      <rect x="520" y="198" width="240" height="32" fill="${C.ACCENT}" />
      <text x="640" y="219" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="15" font-weight="900" fill="#141414">EYE LANDS HERE FIRST</text>

      <!-- Polaroid editorial caption footer -->
      <text x="136" y="646" font-family="Inter, DejaVu Sans, sans-serif" font-size="28" font-weight="900" fill="#141414">ASYMMETRIC GRAVITY</text>
      <text x="784" y="646" text-anchor="end" font-family="DejaVu Sans Mono, monospace" font-size="18" font-weight="800" fill="${C.ACCENT}">3 × 3 GRID</text>
    </g>
  `;
  return `${params.label || "RULE OF THIRDS"} — ${params.sublabel || "TENSION & GRAVITY"}`;
};
