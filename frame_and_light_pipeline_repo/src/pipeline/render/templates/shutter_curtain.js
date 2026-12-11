window.MOTION_TEMPLATES.shutter_curtain = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const wig = C.wiggle(frameIdx, 7, 0.85);

  const card1In = C.easeOutBack(C.clamp(p / 0.16, 0, 1));
  const card2In = C.easeOutBack(C.clamp((p - 0.36) / 0.18, 0, 1));
  const bar2Grow = C.easeOutExpo(C.clamp((p - 0.48) / 0.28, 0, 1));
  const arrowDraw = C.clamp((p - 0.28) * 3.2, 0, 1);

  const fastLabel = C.escapeHtml(params.fast_label || "1/1000s");
  const slowLabel = C.escapeHtml(params.slow_label || "1/4s");
  const titleLabel = C.escapeHtml((params.label || "SHUTTER SPEED").toUpperCase());
  const subLabel = C.escapeHtml((params.sublabel || "FREEZE VS MOTION").toUpperCase());
  const photoA = params.photo_a || "";
  const photoB = params.photo_b || "";

  const kbA = C.lerp(1.0, 1.025, p);
  const kbB = C.lerp(1.0, 1.025, C.clamp((p - 0.36) / 0.64, 0, 1));

  const ax = 122, ay = 132, aw = 432, ah = 270;
  const bx = 366, by = 438, bw = 432, bh = 270;

  const caseAVisual = photoA
    ? `<g clip-path="url(#clipCaseA)"><rect x="${ax}" y="${ay}" width="${aw}" height="${ah}" fill="#1A1917" />
       <image href="${photoA}" x="${ax}" y="${ay}" width="${aw}" height="${ah}" preserveAspectRatio="xMidYMid slice"
         transform="translate(${ax + aw / 2} ${ay + ah / 2}) scale(${kbA.toFixed(4)}) translate(${-(ax + aw / 2)} ${-(ay + ah / 2)})" /></g>`
    : `<rect x="${ax}" y="${ay}" width="${aw}" height="${ah}" fill="#262420" />`;

  const caseBVisual = photoB
    ? `<g clip-path="url(#clipCaseB)"><rect x="${bx}" y="${by}" width="${bw}" height="${bh}" fill="#1A1917" />
       <image href="${photoB}" x="${bx}" y="${by}" width="${bw}" height="${bh}" preserveAspectRatio="xMidYMid slice"
         transform="translate(${bx + bw / 2} ${by + bh / 2}) scale(${kbB.toFixed(4)}) translate(${-(bx + bw / 2)} ${-(by + bh / 2)})" /></g>`
    : `<rect x="${bx}" y="${by}" width="${bw}" height="${bh}" fill="#262420" />`;

  const c1Y = C.lerp(-32, 0, card1In);
  const c2Y = C.lerp(48, 0, card2In);
  const c2Op = C.clamp(card2In * 1.4, 0, 1);

  svg.innerHTML = `
    <defs>
      <clipPath id="clipCaseA"><rect x="${ax}" y="${ay}" width="${aw}" height="${ah}" rx="2" /></clipPath>
      <clipPath id="clipCaseB"><rect x="${bx}" y="${by}" width="${bw}" height="${bh}" rx="2" /></clipPath>
    </defs>
    ${C.regMarks(50, 44, 820, 732)}
    ${C.mapBackdrop(64, 108, 792, 650, C.clamp(p * 1.5, 0, 1))}

    <!-- Top Vox editorial headline strip -->
    <rect x="136" y="56" width="648" height="38" fill="${C.INK}" transform="translate(5 5)" />
    <rect x="136" y="56" width="648" height="38" fill="${C.YELLOW}" stroke="${C.INK}" stroke-width="2.5" />
    <text x="460" y="81" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="900" letter-spacing="2.5" fill="${C.INK}">${titleLabel} // ${subLabel}</text>

    <!-- CASE A: Fast Shutter Paper Cutout -->
    <g transform="translate(0, ${c1Y.toFixed(1)}) rotate(${(-1.4 + wig * 0.14).toFixed(2)} 338 270)">
      <rect x="106" y="108" width="464" height="332" rx="3" fill="${C.SHADOW}" transform="translate(8 10)" />
      <rect x="106" y="108" width="464" height="332" rx="3" fill="${C.NEWSPRINT}" stroke="${C.INK}" stroke-width="2.5" />
      ${C.maskingTape(338, 108, 114, 24, -4)}
      ${caseAVisual}
      <rect x="${ax}" y="${ay}" width="${aw}" height="${ah}" fill="none" stroke="${C.INK}" stroke-width="2" />

      <rect x="122" y="408" width="128" height="24" fill="${C.INK}" />
      <text x="186" y="425" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="14" font-weight="900" fill="${C.YELLOW}">${fastLabel}</text>
      <rect x="262" y="414" width="292" height="12" fill="rgba(27,26,24,0.16)" />
      <rect x="262" y="414" width="16" height="12" fill="${C.ACCENT}" />
    </g>

    ${C.calloutArrow(592, 240, 725, 265, 680, 412, arrowDraw, C.ACCENT)}

    <!-- CASE B: Slow Shutter Paper Cutout -->
    <g opacity="${c2Op.toFixed(2)}" transform="translate(0, ${c2Y.toFixed(1)}) rotate(${(1.3 - wig * 0.14).toFixed(2)} 582 578)">
      <rect x="350" y="414" width="464" height="334" rx="3" fill="${C.SHADOW}" transform="translate(8 10)" />
      <rect x="350" y="414" width="464" height="334" rx="3" fill="${C.PAPER}" stroke="${C.INK}" stroke-width="3" />
      ${caseBVisual}
      <rect x="${bx}" y="${by}" width="${bw}" height="${bh}" fill="none" stroke="${C.INK}" stroke-width="2.2" />

      <rect x="366" y="716" width="128" height="24" fill="${C.YELLOW}" stroke="${C.INK}" stroke-width="2" />
      <text x="430" y="733" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="14" font-weight="900" fill="${C.INK}">${slowLabel}</text>
      <rect x="506" y="722" width="292" height="12" fill="rgba(27,26,24,0.16)" />
      <rect x="506" y="722" width="${(292 * bar2Grow).toFixed(1)}" height="12" fill="${C.ACCENT}" />
    </g>
    ${C.pushPin(784, 428, C.clamp((p - 0.38) * 3.5, 0, 1), C.ACCENT)}
  `;
  return `${params.label || "SHUTTER SPEED"} — ${params.sublabel || "TIME COMPARISON"}`;
};
