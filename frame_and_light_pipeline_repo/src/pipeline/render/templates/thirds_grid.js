window.MOTION_TEMPLATES.thirds_grid = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const wig = C.wiggle(frameIdx, 13, 0.9);
  const eased = C.easeInOutCubic(p);
  const photo = params.photo_a || "";
  const kbScale = C.lerp(1.0, 1.024, p);

  const x0 = 136, y0 = 148, w = 648, h = 432;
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
      <circle cx="${n.x.toFixed(1)}" cy="${n.y.toFixed(1)}" r="${isAct ? 28 : 10}" fill="${isAct ? C.YELLOW : "none"}" fill-opacity="0.32" stroke="${isAct ? C.YELLOW : C.PAPER}" stroke-width="${isAct ? 3.5 : 1.8}" stroke-dasharray="${isAct ? "8 4" : ""}" />
      <circle cx="${n.x.toFixed(1)}" cy="${n.y.toFixed(1)}" r="6" fill="${isAct ? C.ACCENT : C.PAPER}" stroke="${C.INK}" stroke-width="1.5" />
    `;
  }

  const photoLayer = photo
    ? `
      <g clip-path="url(#thirdsPhotoClip)">
        <rect x="${x0}" y="${y0}" width="${w}" height="${h}" fill="#1A1917" />
        <image href="${photo}" x="${x0}" y="${y0}" width="${w}" height="${h}" preserveAspectRatio="xMidYMid slice"
          transform="translate(${x0 + w / 2} ${y0 + h / 2}) scale(${kbScale.toFixed(4)}) translate(${-(x0 + w / 2)} ${-(y0 + h / 2)})" />
      </g>
    `
    : "";

  svg.innerHTML = `
    <defs>
      <clipPath id="thirdsPhotoClip"><rect x="${x0}" y="${y0}" width="${w}" height="${h}" /></clipPath>
    </defs>
    ${C.regMarks(50, 44, 820, 732)}
    ${C.newsClipping(74, 82, 772, 634, 1.8 - wig * 0.1, "COMPOSITION ATLAS // GRID STUDY")}
    <g transform="rotate(${(-1.2 + wig * 0.12).toFixed(2)} 460 400)">
      <rect x="96" y="96" width="728" height="608" rx="3" fill="${C.SHADOW}" transform="translate(10 12)" />
      <rect x="96" y="96" width="728" height="608" rx="3" fill="${C.PAPER}" stroke="${C.INK}" stroke-width="2.5" />
      ${C.maskingTape(460, 96, 130, 26, -2.5 + wig * 0.25)}

      <rect x="${x0}" y="${y0}" width="${w}" height="${h}" fill="#1A1917" stroke="${C.INK}" stroke-width="2.5" />
      ${photoLayer}
      <line x1="${x1.toFixed(1)}" y1="${y0}" x2="${x1.toFixed(1)}" y2="${y0 + h}" stroke="${C.YELLOW}" stroke-opacity="0.85" stroke-width="2.4" stroke-dasharray="10 6" />
      <line x1="${x2.toFixed(1)}" y1="${y0}" x2="${x2.toFixed(1)}" y2="${y0 + h}" stroke="${C.YELLOW}" stroke-opacity="0.85" stroke-width="2.4" stroke-dasharray="10 6" />
      <line x1="${x0}" y1="${y1.toFixed(1)}" x2="${x0 + w}" y2="${y1.toFixed(1)}" stroke="${C.YELLOW}" stroke-opacity="0.85" stroke-width="2.4" stroke-dasharray="10 6" />
      <line x1="${x0}" y1="${y2.toFixed(1)}" x2="${x0 + w}" y2="${y2.toFixed(1)}" stroke="${C.YELLOW}" stroke-opacity="0.85" stroke-width="2.4" stroke-dasharray="10 6" />

      <path d="M ${fromN.x.toFixed(1)} ${fromN.y.toFixed(1)} Q ${x0 + w * 0.5} ${y0 + h * 0.14} ${toN.x.toFixed(1)} ${toN.y.toFixed(1)}"
        fill="none" stroke="${C.ACCENT}" stroke-width="4.5" stroke-dasharray="10 7" />
      ${nodeSvg}
      <circle cx="${sx.toFixed(1)}" cy="${sy.toFixed(1)}" r="15" fill="${C.ACCENT}" stroke="${C.PAPER}" stroke-width="3" />

      ${C.calloutArrow(595, 224, 535, 224, fromN.x + 28, fromN.y - 10, C.clamp(p * 2.4, 0, 1), C.ACCENT)}
      <rect x="520" y="196" width="244" height="34" fill="${C.YELLOW}" stroke="${C.INK}" stroke-width="2" />
      <text x="642" y="218" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="14" font-weight="900" fill="${C.INK}">EYE LANDS HERE FIRST</text>

      ${C.highlighterPill(134, 616, 368, 40, C.clamp(p * 2.5, 0, 1), C.YELLOW)}
      <text x="142" y="646" font-family="Inter, DejaVu Sans, sans-serif" font-size="28" font-weight="900" fill="${C.INK}">ASYMMETRIC GRAVITY</text>
      <text x="784" y="646" text-anchor="end" font-family="DejaVu Sans Mono, monospace" font-size="18" font-weight="900" fill="${C.ACCENT}">3 × 3 GRID</text>
    </g>
    ${C.pushPin(126, 114, C.clamp(p * 3.5, 0, 1), C.ACCENT)}
  `;
  return `${params.label || "RULE OF THIRDS"} — ${params.sublabel || "TENSION & GRAVITY"}`;
};
