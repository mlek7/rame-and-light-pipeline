window.MOTION_TEMPLATES.light_prism = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const wig = C.wiggle(frameIdx, 11, 0.9);
  const cardIn = C.easeOutBack(C.clamp(p / 0.18, 0, 1));
  const sweep = C.easeInOutCubic(C.clamp(p * 1.1, 0, 1));
  const calloutA = C.clamp((p - 0.14) / 0.22, 0, 1);
  const calloutB = C.clamp((p - 0.42) / 0.22, 0, 1);

  const photoA = params.photo_a || "";
  const kb = C.lerp(1.0, 1.024, p);

  const kStart = params.kelvin_start ?? 3200;
  const kEnd = params.kelvin_end ?? 5400;
  const kVal = Math.round(C.lerp(kStart, kEnd, sweep));
  const flagX = C.lerp(180, 620, sweep);

  const photoViewport = photoA
    ? `<g clip-path="url(#nightStreetClip)"><rect x="116" y="140" width="688" height="404" fill="#1A1917" />
       <image href="${photoA}" x="116" y="140" width="688" height="404" preserveAspectRatio="xMidYMid slice"
         transform="translate(460 342) scale(${kb.toFixed(4)}) translate(-460 -342)" /></g>`
    : `<rect x="116" y="140" width="688" height="404" fill="#262420" />`;

  svg.innerHTML = `
    <defs>
      <clipPath id="nightStreetClip"><rect x="116" y="140" width="688" height="404" /></clipPath>
      <linearGradient id="kelvinBar" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stop-color="#D6452E" />
        <stop offset="50%" stop-color="#F6C82E" />
        <stop offset="100%" stop-color="#2E5E7E" />
      </linearGradient>
    </defs>
    ${C.regMarks(50, 44, 820, 732)}
    ${C.newsClipping(72, 96, 776, 614, 1.5 - wig * 0.1, "COLOR TEMPERATURE // LIGHT SPECTRUM")}
    <g transform="translate(0, ${C.lerp(42, 0, cardIn).toFixed(1)})">
      <g transform="rotate(${(-1.2 + wig * 0.1).toFixed(2)} 460 390)">
        <rect x="88" y="84" width="744" height="632" rx="3" fill="${C.SHADOW}" transform="translate(10 12)" />
        <rect x="88" y="84" width="744" height="632" rx="3" fill="${C.PAPER}" stroke="${C.INK}" stroke-width="2.5" />
        ${C.maskingTape(460, 84, 130, 26, -2)}
        <text x="116" y="118" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="900" fill="${C.INK}">${C.escapeHtml((params.label || "QUALITY OF LIGHT").toUpperCase())} // VISUAL STUDY</text>
        <text x="804" y="118" text-anchor="end" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="900" fill="${C.ACCENT}">${kVal}K</text>
      </g>

      ${photoViewport}
      <rect x="116" y="140" width="688" height="404" fill="none" stroke="${C.INK}" stroke-width="2.5" />

      <g opacity="${C.easeOutExpo(calloutA).toFixed(2)}">
        <ellipse cx="465" cy="400" rx="${(110 + wig * 0.5).toFixed(1)}" ry="48" fill="none" stroke="${C.YELLOW}" stroke-width="3.6" stroke-dasharray="12 6" transform="rotate(-10 465 400)" />
        ${C.calloutArrow(250, 200, 315, 290, 385, 365, calloutA, C.ACCENT)}
        <rect x="134" y="168" width="236" height="34" fill="${C.YELLOW}" stroke="${C.INK}" stroke-width="2" transform="rotate(${(-1.2 + wig * 0.25).toFixed(1)} 252 185)" />
        <text x="252" y="191" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="14" font-weight="900" fill="${C.INK}">HIGHLIGHT DIRECTION</text>
      </g>

      <g opacity="${C.easeOutExpo(calloutB).toFixed(2)}">
        <circle cx="710" cy="382" r="44" fill="none" stroke="${C.PAPER}" stroke-width="3.2" stroke-dasharray="9 5" />
        ${C.calloutArrow(675, 226, 705, 280, 710, 334, calloutB, C.ACCENT)}
        <rect x="558" y="192" width="228" height="34" fill="${C.PAPER}" stroke="${C.INK}" stroke-width="2" transform="rotate(${(1.1 - wig * 0.25).toFixed(1)} 672 209)" />
        <text x="672" y="215" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="14" font-weight="900" fill="${C.INK}">SHADOW CONTRAST</text>
      </g>

      <text x="122" y="592" font-family="DejaVu Sans Mono, monospace" font-size="15" font-weight="900" fill="${C.INK}">LIGHT TEMPERATURE SPECTRUM</text>
      <rect x="122" y="608" width="676" height="22" fill="url(#kelvinBar)" stroke="${C.INK}" stroke-width="2" />
      <polygon points="${flagX.toFixed(1)},634 ${(flagX - 10).toFixed(1)},650 ${(flagX + 10).toFixed(1)},650" fill="${C.INK}" />
      <rect x="${(flagX - 52).toFixed(1)}" y="650" width="104" height="30" fill="${C.YELLOW}" stroke="${C.INK}" stroke-width="2" />
      <text x="${flagX.toFixed(1)}" y="671" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="900" fill="${C.INK}">${kVal}K</text>
    </g>
    ${C.pushPin(796, 102, C.clamp(p * 3.5, 0, 1), C.ACCENT)}
  `;
  return `${params.label || "LIGHT IN MOTION"} — ${params.sublabel || "EMOTION IN EXPOSURE"}`;
};
