window.MOTION_TEMPLATES.light_prism = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const wig = C.wiggle(frameIdx, 11, 1.2);
  const cardIn = C.easeOutBack(C.clamp(p / 0.18, 0, 1));
  const sweep = C.easeInOutCubic(C.clamp(p * 1.1, 0, 1));
  const calloutA = C.clamp((p - 0.14) / 0.22, 0, 1);
  const calloutB = C.clamp((p - 0.42) / 0.22, 0, 1);

  const photoA = params.photo_a || "";
  const kb = C.lerp(1.02, 1.12, p);
  const panX = C.lerp(-10, 10, p);

  const kStart = params.kelvin_start ?? 3200;
  const kEnd = params.kelvin_end ?? 5400;
  const kVal = Math.round(C.lerp(kStart, kEnd, sweep));
  const flagX = C.lerp(180, 620, sweep);

  const photoViewport = photoA
    ? `
      <g clip-path="url(#nightStreetClip)">
        <image href="${photoA}" x="116" y="140" width="688" height="404" preserveAspectRatio="xMidYMid slice"
          transform="translate(${(460 + panX).toFixed(1)} 342) scale(${kb.toFixed(4)}) translate(-460 -342)" />
        <rect x="116" y="140" width="688" height="404" fill="#141414" fill-opacity="0.14" />
      </g>
    `
    : `<rect x="116" y="140" width="688" height="404" fill="#141413" />`;

  svg.innerHTML = `
    <defs>
      <clipPath id="nightStreetClip"><rect x="116" y="140" width="688" height="404" /></clipPath>
      <linearGradient id="kelvinBar" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stop-color="#D95D39" />
        <stop offset="55%" stop-color="#E8B89A" />
        <stop offset="100%" stop-color="#7C8F9D" />
      </linearGradient>
    </defs>
    ${C.regMarks(50, 45, 820, 730)}
    <g transform="translate(0, ${C.lerp(60, 0, cardIn).toFixed(1)})">
      <!-- Off-white archival backing sheet -->
      <g transform="rotate(-1.6 460 390)">
        <rect x="88" y="84" width="744" height="624" fill="#070707" fill-opacity="0.6" transform="translate(12 14)" />
        <rect x="88" y="84" width="744" height="624" fill="${C.PAPER}" stroke="#141414" stroke-width="2.5" />
        <text x="116" y="118" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="800" fill="#141414">LONG EXPOSURE // NIGHT STREET STUDY</text>
        <text x="804" y="118" text-anchor="end" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="900" fill="${C.ACCENT}">1/4 SEC</text>
      </g>

      <!-- Real long-exposure night-street photograph pasted onto archival sheet -->
      ${photoViewport}
      <rect x="116" y="140" width="688" height="404" fill="none" stroke="#141414" stroke-width="3" />

      <!-- Subtle dashed Vox editorial overlay framing the amber trails -->
      <g opacity="${C.easeOutExpo(calloutA).toFixed(2)}">
        <ellipse cx="465" cy="400" rx="${(115 + wig * 0.5).toFixed(1)}" ry="52" fill="none" stroke="${C.ACCENT}" stroke-width="3.2" stroke-dasharray="12 6" transform="rotate(-10 465 400)" />
        ${C.calloutArrow(250, 200, 315, 290, 385, 365, calloutA, C.ACCENT)}
        <rect x="134" y="168" width="222" height="34" fill="${C.ACCENT}" transform="rotate(${(-1.2 + wig * 0.3).toFixed(1)} 245 185)" />
        <text x="245" y="191" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="900" fill="#141414">AMBER RIBBONS</text>
      </g>

      <!-- Vox Callout B pointing straight to the real ghosted pedestrians on the right sidewalk -->
      <g opacity="${C.easeOutExpo(calloutB).toFixed(2)}">
        <circle cx="710" cy="382" r="46" fill="none" stroke="${C.PAPER}" stroke-width="3" stroke-dasharray="9 5" />
        ${C.calloutArrow(675, 226, 705, 280, 710, 334, calloutB, C.PAPER)}
        <rect x="558" y="192" width="228" height="34" fill="${C.PAPER}" transform="rotate(${(1.1 - wig * 0.3).toFixed(1)} 672 209)" />
        <text x="672" y="215" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="900" fill="#141414">GHOSTED CROWD</text>
      </g>

      <!-- Bottom Vox Kelvin Spectrum Data Bar -->
      <text x="122" y="592" font-family="DejaVu Sans Mono, monospace" font-size="15" font-weight="800" fill="#141414">LIGHT TEMPERATURE SPECTRUM</text>
      <rect x="122" y="608" width="676" height="22" fill="url(#kelvinBar)" stroke="#141414" stroke-width="2" />
      <polygon points="${flagX.toFixed(1)},634 ${(flagX - 10).toFixed(1)},650 ${(flagX + 10).toFixed(1)},650" fill="#141414" />
      <rect x="${(flagX - 50).toFixed(1)}" y="650" width="100" height="28" fill="#141414" />
      <text x="${flagX.toFixed(1)}" y="670" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="800" fill="${C.PAPER}">${kVal}K</text>
    </g>
  `;
  return `${params.label || "LIGHT IN MOTION"} — ${params.sublabel || "EMOTION IN EXPOSURE"}`;
};
