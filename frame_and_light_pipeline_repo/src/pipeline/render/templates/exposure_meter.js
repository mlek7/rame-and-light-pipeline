window.MOTION_TEMPLATES.exposure_meter = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const wig = C.wiggle(frameIdx, 19, 1.1);

  const leftIn = C.easeOutBack(C.clamp(p / 0.18, 0, 1));
  const rightIn = C.easeOutBack(C.clamp((p - 0.22) / 0.18, 0, 1));
  const sliderP = C.easeInOutCubic(C.clamp((p - 0.15) / 0.78, 0, 1));

  const photoA = params.photo_a || "";
  const photoB = params.photo_b || "";
  const kbL = C.lerp(1.02, 1.11, p);
  const kbR = C.lerp(1.03, 1.12, p);

  const ecgDraw = C.easeOutExpo(C.clamp((p - 0.08) / 0.35, 0, 1));
  const ecgDash = 380;

  let wavePath = "M 512 418";
  for (let i = 0; i <= 28; i++) {
    const x = 512 + i * 10.2;
    const y = 418 + Math.sin(i * 0.45 - p * 9.0) * 18;
    wavePath += ` L ${x.toFixed(1)} ${y.toFixed(1)}`;
  }

  const knobX = C.lerp(185, 735, sliderP);
  const evVal = C.lerp(params.ev_start ?? -1.3, params.ev_end ?? 0.0, sliderP);
  let rulerTicks = "";
  for (let i = 0; i <= 16; i++) {
    const tx = 140 + (i / 16) * 640;
    const maj = i % 4 === 0;
    rulerTicks += `<line x1="${tx.toFixed(1)}" y1="620" x2="${tx.toFixed(1)}" y2="${maj ? 650 : 636}" stroke="${maj ? C.PAPER : C.MUTED}" stroke-width="${maj ? 2.5 : 1.4}" />`;
  }

  const leftPhoto = photoA
    ? `
      <g clip-path="url(#clipFreezeCard)">
        <image href="${photoA}" x="116" y="246" width="298" height="214" preserveAspectRatio="xMidYMid slice"
          transform="translate(265 353) scale(${kbL.toFixed(4)}) translate(-265 -353)" />
        <rect x="116" y="246" width="298" height="214" fill="#141414" fill-opacity="0.22" />
      </g>
    `
    : `<rect x="116" y="246" width="298" height="214" fill="#121211" />`;

  const rightPhoto = photoB
    ? `
      <g clip-path="url(#clipRushCard)">
        <image href="${photoB}" x="506" y="246" width="298" height="214" preserveAspectRatio="xMidYMid slice"
          transform="translate(655 353) scale(${kbR.toFixed(4)}) translate(-655 -353)" />
        <rect x="506" y="246" width="298" height="214" fill="#141414" fill-opacity="0.20" />
      </g>
    `
    : `<rect x="506" y="246" width="298" height="214" fill="#141413" />`;

  svg.innerHTML = `
    <defs>
      <clipPath id="clipFreezeCard"><rect x="116" y="246" width="298" height="214" /></clipPath>
      <clipPath id="clipRushCard"><rect x="506" y="246" width="298" height="214" /></clipPath>
    </defs>
    ${C.regMarks(50, 45, 820, 730)}

    <!-- Top Vox editorial banner -->
    <rect x="145" y="76" width="630" height="46" fill="${C.PAPER}" />
    <text x="460" y="106" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="20" font-weight="900" letter-spacing="3" fill="#141414">THE CREATIVE CHOICE // STILLNESS VS ENERGY</text>

    <!-- LEFT CARD: FREEZE THE HEARTBEAT with real frozen-splash photo + crisp ECG graphic overlay -->
    <g transform="translate(${C.lerp(-70, 0, leftIn).toFixed(1)}, 0) rotate(-1.5 270 365)">
      <rect x="92" y="168" width="346" height="384" fill="#070707" fill-opacity="0.62" transform="translate(10 12)" />
      <rect x="92" y="168" width="346" height="384" fill="#1C1C1A" stroke="${C.PAPER}" stroke-width="2.2" />
      <rect x="215" y="156" width="98" height="22" fill="${C.ACCENT}" transform="rotate(${(-3 + wig * 0.3).toFixed(1)} 264 167)" />

      <rect x="116" y="196" width="128" height="32" fill="${C.PAPER}" />
      <text x="180" y="218" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="18" font-weight="900" fill="#141414">1/1000s</text>

      ${leftPhoto}
      <rect x="116" y="246" width="298" height="214" fill="none" stroke="${C.PAPER}" stroke-opacity="0.35" stroke-width="1.5" />
      <!-- Crisp Vox ECG overlay along bottom edge of photo -->
      <path d="M 128 424 L 200 424 L 216 404 L 234 446 L 254 374 L 274 442 L 292 424 L 402 424"
        fill="none" stroke="${C.ACCENT}" stroke-width="3.6" stroke-linejoin="round" stroke-linecap="round"
        stroke-dasharray="${ecgDash}" stroke-dashoffset="${(ecgDash * (1 - ecgDraw)).toFixed(1)}" />

      <text x="265" y="498" text-anchor="middle" font-family="Inter, DejaVu Sans, sans-serif" font-size="25" font-weight="900" fill="${C.PAPER}">FREEZE THE</text>
      <rect x="155" y="508" width="220" height="30" fill="${C.ACCENT}" />
      <text x="265" y="530" text-anchor="middle" font-family="Inter, DejaVu Sans, sans-serif" font-size="22" font-weight="900" fill="#141414">HEARTBEAT</text>
    </g>

    <!-- RIGHT CARD: FEEL THE RUSH with real night-train blur photo + kinetic wave overlay -->
    <g opacity="${C.clamp(rightIn * 1.4, 0, 1).toFixed(2)}" transform="translate(${C.lerp(70, 0, rightIn).toFixed(1)}, 0) rotate(1.5 650 365)">
      <rect x="482" y="168" width="346" height="384" fill="#070707" fill-opacity="0.62" transform="translate(10 12)" />
      <rect x="482" y="168" width="346" height="384" fill="${C.PAPER}" stroke="#141414" stroke-width="2.5" />
      <rect x="605" y="156" width="98" height="22" fill="#141414" transform="rotate(${(3 - wig * 0.3).toFixed(1)} 654 167)" />

      <rect x="506" y="196" width="96" height="32" fill="${C.ACCENT}" />
      <text x="554" y="218" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="18" font-weight="900" fill="#141414">1/4s</text>

      ${rightPhoto}
      <rect x="506" y="246" width="298" height="214" fill="none" stroke="#141414" stroke-width="2" />
      <path d="${wavePath}" fill="none" stroke="${C.ACCENT}" stroke-width="4.5" stroke-linecap="round" stroke-opacity="0.92" />

      <text x="655" y="498" text-anchor="middle" font-family="Inter, DejaVu Sans, sans-serif" font-size="25" font-weight="900" fill="#141414">FEEL THE</text>
      <rect x="575" y="508" width="160" height="30" fill="#141414" />
      <text x="655" y="530" text-anchor="middle" font-family="Inter, DejaVu Sans, sans-serif" font-size="22" font-weight="900" fill="${C.PAPER}">RUSH</text>
    </g>

    <!-- Bottom Vox Spectrum Dial -->
    <rect x="92" y="586" width="736" height="128" fill="#1A1A18" stroke="${C.HAIRLINE}" stroke-width="2" />
    ${rulerTicks}
    <line x1="140" y1="636" x2="780" y2="636" stroke="${C.HAIRLINE}" stroke-width="4" />
    <line x1="140" y1="636" x2="${knobX.toFixed(1)}" y2="636" stroke="${C.ACCENT}" stroke-width="5" />
    <circle cx="${knobX.toFixed(1)}" cy="636" r="15" fill="${C.ACCENT}" stroke="${C.PAPER}" stroke-width="3" />
    <text x="140" y="688" font-family="DejaVu Sans Mono, monospace" font-size="17" font-weight="700" fill="${C.PAPER}">PRECISION</text>
    <text x="460" y="688" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="18" font-weight="800" fill="${C.ACCENT}">${evVal >= 0 ? "+" : ""}${evVal.toFixed(1)} EV DIAL</text>
    <text x="780" y="688" text-anchor="end" font-family="DejaVu Sans Mono, monospace" font-size="17" font-weight="700" fill="${C.PAPER}">EMOTION</text>
  `;
  return `${params.label || "EXPOSURE CHOICE"} — ${params.sublabel || "FEELING OVER PERFECTION"}`;
};
