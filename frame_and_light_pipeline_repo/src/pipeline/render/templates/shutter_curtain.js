window.MOTION_TEMPLATES.shutter_curtain = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const wig = C.wiggle(frameIdx, 7, 1.3);

  const card1In = C.easeOutBack(C.clamp(p / 0.14, 0, 1));
  const callout1 = C.clamp((p - 0.14) / 0.18, 0, 1);
  const card2In = C.easeOutBack(C.clamp((p - 0.45) / 0.16, 0, 1));
  const bar2Grow = C.easeOutExpo(C.clamp((p - 0.56) / 0.28, 0, 1));
  const callout2 = C.clamp((p - 0.64) / 0.18, 0, 1);

  const fastLabel = C.escapeHtml(params.fast_label || "1/1000s");
  const slowLabel = C.escapeHtml(params.slow_label || "1/4s");
  const photoA = params.photo_a || "";
  const photoB = params.photo_b || "";

  const kbA = C.lerp(1.02, 1.12, p);
  const kbB = C.lerp(1.03, 1.14, C.clamp((p - 0.45) / 0.55, 0, 1));
  const panB = C.lerp(-14, 14, C.clamp((p - 0.45) / 0.55, 0, 1));

  // Realistic frozen-rain photograph inside Case A frame (procedural fallback if absent)
  const caseAVisual = photoA
    ? `
      <g clip-path="url(#clipCaseA)">
        <image href="${photoA}" x="122" y="146" width="680" height="146" preserveAspectRatio="xMidYMid slice"
          transform="translate(462 219) scale(${kbA.toFixed(4)}) translate(-462 -219)" />
        <rect x="122" y="146" width="680" height="146" fill="#141414" fill-opacity="0.18" />
      </g>
    `
    : `<rect x="122" y="146" width="680" height="146" fill="#131312" />`;

  // Realistic slow-shutter street rush photograph inside Case B frame
  const caseBVisual = photoB
    ? `
      <g clip-path="url(#clipCaseB)">
        <image href="${photoB}" x="122" y="498" width="680" height="146" preserveAspectRatio="xMidYMid slice"
          transform="translate(${(462 + panB).toFixed(1)} 571) scale(${kbB.toFixed(4)}) translate(-462 -571)" />
        <rect x="122" y="498" width="680" height="146" fill="#141414" fill-opacity="0.16" />
      </g>
    `
    : `<rect x="122" y="498" width="680" height="146" fill="#121211" />`;

  const c1Y = C.lerp(-50, 0, card1In);
  const c2Y = C.lerp(140, 0, card2In);
  const c2Op = C.clamp(card2In * 1.4, 0, 1);

  svg.innerHTML = `
    <defs>
      <clipPath id="clipCaseA"><rect x="122" y="146" width="680" height="146" /></clipPath>
      <clipPath id="clipCaseB"><rect x="122" y="498" width="680" height="146" /></clipPath>
    </defs>
    ${C.regMarks(50, 40, 820, 740)}

    <!-- CASE A: 1/1000s Archival Filmstrip Card with Real Frozen-Rain Macro Photo -->
    <g transform="translate(0, ${c1Y.toFixed(1)}) rotate(-1.1 460 220)">
      <rect x="92" y="68" width="740" height="300" fill="#070707" fill-opacity="0.62" transform="translate(10 12)" />
      <rect x="92" y="68" width="740" height="300" fill="#1D1D1B" stroke="${C.PAPER}" stroke-opacity="0.82" stroke-width="2.2" />
      ${C.filmSprockets(92, 68, 740, 300, 14)}

      <!-- Header pill -->
      <rect x="122" y="98" width="150" height="36" fill="${C.PAPER}" />
      <text x="197" y="123" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="22" font-weight="900" fill="#141414">${fastLabel}</text>
      <text x="290" y="123" font-family="DejaVu Sans Mono, monospace" font-size="18" font-weight="700" letter-spacing="3" fill="${C.ACCENT}">TIME FROZEN LIKE GLASS</text>

      <!-- Real frozen rain photograph with Ken Burns zoom -->
      ${caseAVisual}
      <rect x="122" y="146" width="680" height="146" fill="none" stroke="${C.PAPER}" stroke-opacity="0.35" stroke-width="1.5" />

      <!-- Vox hand-drawn circle + callout arrow pointing at real suspended raindrop -->
      <g opacity="${C.easeOutExpo(callout1).toFixed(2)}">
        <circle cx="468" cy="218" r="${(30 + wig * 0.4).toFixed(1)}" fill="none" stroke="${C.ACCENT}" stroke-width="3.4" stroke-dasharray="10 5" />
        ${C.calloutArrow(576, 178, 530, 172, 498, 204, callout1, C.ACCENT)}
        <rect x="578" y="160" width="198" height="30" fill="${C.ACCENT}" />
        <text x="677" y="180" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="15" font-weight="900" fill="#141414">0.001 SEC SLICE</text>
      </g>

      <!-- Vox exposure bar -->
      <text x="122" y="325" font-family="DejaVu Sans Mono, monospace" font-size="15" font-weight="700" fill="${C.MUTED}">EXPOSURE WINDOW</text>
      <rect x="292" y="311" width="510" height="16" fill="#2A2A27" />
      <rect x="292" y="311" width="8" height="16" fill="${C.ACCENT}" />
    </g>

    <!-- CASE B: 1/4s Archival Filmstrip Card with Real Motion-Blur Photo -->
    <g opacity="${c2Op.toFixed(2)}" transform="translate(0, ${c2Y.toFixed(1)}) rotate(1.1 460 560)">
      <rect x="92" y="420" width="740" height="314" fill="#070707" fill-opacity="0.65" transform="translate(10 12)" />
      <rect x="92" y="420" width="740" height="314" fill="#1D1D1B" stroke="${C.ACCENT}" stroke-width="2.5" />
      ${C.filmSprockets(92, 420, 740, 314, 14)}
      <rect x="665" y="406" width="96" height="24" fill="${C.PAPER}" fill-opacity="0.9" transform="rotate(6 713 418)" />

      <!-- Header pill -->
      <rect x="122" y="450" width="124" height="36" fill="${C.ACCENT}" />
      <text x="184" y="475" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="22" font-weight="900" fill="#141414">${slowLabel}</text>
      <text x="264" y="475" font-family="DejaVu Sans Mono, monospace" font-size="18" font-weight="700" letter-spacing="3" fill="${C.PAPER}">MOTION STOPS HIDING</text>

      <!-- Real slow-shutter street motion photo -->
      ${caseBVisual}
      <rect x="122" y="498" width="680" height="146" fill="none" stroke="${C.ACCENT}" stroke-opacity="0.5" stroke-width="1.5" />

      <!-- Vox 250x data comparison bar chart -->
      <text x="122" y="680" font-family="DejaVu Sans Mono, monospace" font-size="15" font-weight="700" fill="${C.PAPER}">250× MORE TIME</text>
      <rect x="292" y="666" width="510" height="18" fill="#2A2A27" />
      <rect x="292" y="666" width="${(510 * bar2Grow).toFixed(1)}" height="18" fill="${C.ACCENT}" />

      <g opacity="${C.easeOutExpo(callout2).toFixed(2)}">
        <rect x="578" y="610" width="212" height="28" fill="${C.PAPER}" />
        <text x="684" y="629" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="14" font-weight="900" fill="#141414">CURTAIN STAYS OPEN</text>
      </g>
    </g>
  `;
  return `${params.label || "SHUTTER SPEED"} — ${params.sublabel || "TIME COMPARISON"}`;
};
