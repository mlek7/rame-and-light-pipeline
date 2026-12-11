window.MOTION_TEMPLATES.exposure_meter = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const wig = C.wiggle(frameIdx, 19, 0.9);

  const leftIn = C.easeOutBack(C.clamp(p / 0.18, 0, 1));
  const rightIn = C.easeOutBack(C.clamp((p - 0.20) / 0.18, 0, 1));
  const sliderP = C.easeInOutCubic(C.clamp((p - 0.15) / 0.78, 0, 1));

  const photoA = params.photo_a || "";
  const photoB = params.photo_b || "";
  const kbL = C.lerp(1.0, 1.024, p);
  const kbR = C.lerp(1.0, 1.024, p);

  const knobX = C.lerp(185, 735, sliderP);
  const evVal = C.lerp(params.ev_start ?? -1.3, params.ev_end ?? 0.0, sliderP);
  let rulerTicks = "";
  for (let i = 0; i <= 16; i++) {
    const tx = 140 + (i / 16) * 640;
    const maj = i % 4 === 0;
    rulerTicks += `<line x1="${tx.toFixed(1)}" y1="620" x2="${tx.toFixed(1)}" y2="${maj ? 650 : 636}" stroke="${maj ? C.INK : C.MUTED}" stroke-width="${maj ? 2.5 : 1.4}" />`;
  }

  const leftPhoto = photoA
    ? `<g clip-path="url(#clipFreezeCard)"><rect x="116" y="246" width="298" height="200" fill="#1A1917" />
       <image href="${photoA}" x="116" y="246" width="298" height="200" preserveAspectRatio="xMidYMid slice"
         transform="translate(265 346) scale(${kbL.toFixed(4)}) translate(-265 -346)" /></g>`
    : `<rect x="116" y="246" width="298" height="200" fill="#262420" />`;

  const rightPhoto = photoB
    ? `<g clip-path="url(#clipRushCard)"><rect x="506" y="246" width="298" height="200" fill="#1A1917" />
       <image href="${photoB}" x="506" y="246" width="298" height="200" preserveAspectRatio="xMidYMid slice"
         transform="translate(655 346) scale(${kbR.toFixed(4)}) translate(-655 -346)" /></g>`
    : `<rect x="506" y="246" width="298" height="200" fill="#262420" />`;

  svg.innerHTML = `
    <defs>
      <clipPath id="clipFreezeCard"><rect x="116" y="246" width="298" height="200" /></clipPath>
      <clipPath id="clipRushCard"><rect x="506" y="246" width="298" height="200" /></clipPath>
    </defs>
    ${C.regMarks(50, 44, 820, 732)}

    <rect x="145" y="72" width="630" height="44" fill="${C.INK}" transform="translate(5 5)" />
    <rect x="145" y="72" width="630" height="44" fill="${C.YELLOW}" stroke="${C.INK}" stroke-width="2.5" />
    <text x="460" y="101" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="19" font-weight="900" letter-spacing="3" fill="${C.INK}">${C.escapeHtml((params.label || "EXPOSURE CHOICE").toUpperCase())} // SIDE BY SIDE</text>

    <!-- LEFT CUTOUT CARD -->
    <g transform="translate(${C.lerp(-50, 0, leftIn).toFixed(1)}, 0) rotate(${(-1.5 + wig * 0.14).toFixed(2)} 270 365)">
      <rect x="92" y="168" width="346" height="384" fill="${C.SHADOW}" transform="translate(8 10)" />
      <rect x="92" y="168" width="346" height="384" fill="${C.NEWSPRINT}" stroke="${C.INK}" stroke-width="2.5" />
      ${C.maskingTape(265, 168, 102, 22, -3)}
      <rect x="116" y="196" width="128" height="32" fill="${C.INK}" />
      <text x="180" y="218" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="900" fill="${C.PAPER}">FRAME A</text>
      ${leftPhoto}
      <rect x="116" y="246" width="298" height="200" fill="none" stroke="${C.INK}" stroke-width="2" />
      <text x="265" y="492" text-anchor="middle" font-family="Inter, DejaVu Sans, sans-serif" font-size="22" font-weight="900" fill="${C.INK}">CONTROL THE</text>
      <rect x="155" y="502" width="220" height="32" fill="${C.ACCENT}" />
      <text x="265" y="525" text-anchor="middle" font-family="Inter, DejaVu Sans, sans-serif" font-size="20" font-weight="900" fill="${C.PAPER}">PRECISION</text>
    </g>

    <!-- RIGHT CUTOUT CARD -->
    <g opacity="${C.clamp(rightIn * 1.4, 0, 1).toFixed(2)}" transform="translate(${C.lerp(50, 0, rightIn).toFixed(1)}, 0) rotate(${(1.5 - wig * 0.14).toFixed(2)} 650 365)">
      <rect x="482" y="168" width="346" height="384" fill="${C.SHADOW}" transform="translate(8 10)" />
      <rect x="482" y="168" width="346" height="384" fill="${C.PAPER}" stroke="${C.INK}" stroke-width="2.5" />
      ${C.maskingTape(655, 168, 102, 22, 3)}
      <rect x="506" y="196" width="128" height="32" fill="${C.YELLOW}" stroke="${C.INK}" stroke-width="2" />
      <text x="570" y="218" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="900" fill="${C.INK}">FRAME B</text>
      ${rightPhoto}
      <rect x="506" y="246" width="298" height="200" fill="none" stroke="${C.INK}" stroke-width="2" />
      <text x="655" y="492" text-anchor="middle" font-family="Inter, DejaVu Sans, sans-serif" font-size="22" font-weight="900" fill="${C.INK}">FEEL THE</text>
      <rect x="565" y="502" width="180" height="32" fill="${C.YELLOW}" stroke="${C.INK}" stroke-width="2" />
      <text x="655" y="525" text-anchor="middle" font-family="Inter, DejaVu Sans, sans-serif" font-size="20" font-weight="900" fill="${C.INK}">STORY</text>
    </g>

    <!-- Bottom Vox Spectrum Dial -->
    <rect x="92" y="586" width="736" height="128" fill="${C.PAPER}" stroke="${C.INK}" stroke-width="2.5" />
    ${rulerTicks}
    <line x1="140" y1="636" x2="780" y2="636" stroke="${C.HAIRLINE}" stroke-width="4" />
    <line x1="140" y1="636" x2="${knobX.toFixed(1)}" y2="636" stroke="${C.ACCENT}" stroke-width="5" />
    <circle cx="${knobX.toFixed(1)}" cy="636" r="15" fill="${C.YELLOW}" stroke="${C.INK}" stroke-width="3" />
    <text x="140" y="688" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="800" fill="${C.INK}">PRECISION</text>
    <text x="460" y="688" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="18" font-weight="900" fill="${C.ACCENT}">${evVal >= 0 ? "+" : ""}${evVal.toFixed(1)} EV DIAL</text>
    <text x="780" y="688" text-anchor="end" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="800" fill="${C.INK}">EMOTION</text>
  `;
  return `${params.label || "EXPOSURE CHOICE"} — ${params.sublabel || "FEELING OVER PERFECTION"}`;
};
