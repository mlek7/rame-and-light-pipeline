window.MOTION_TEMPLATES.aperture_iris = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const wig = C.wiggle(frameIdx, 5, 1.1);
  const eased = C.easeInOutCubic(C.clamp(p * (params.speed || 1.0), 0, 1));
  const fStart = params.start_fstop ?? 1.4;
  const fEnd = params.end_fstop ?? 16.0;
  const fVal = C.lerp(fStart, fEnd, eased);

  // Physically accurate: smaller f-number = wider opening
  const normWide = 1.0 - C.clamp((Math.log2(fVal) - Math.log2(1.4)) / (Math.log2(16) - Math.log2(1.4)), 0, 1);
  const innerR = C.lerp(34, 145, normWide);
  const cx = 460;
  const cy = 325;
  const outerR = 185;
  const blades = params.blade_count || 9;
  const rotDeg = C.lerp(0, 42, eased);

  let bladeSvg = "";
  for (let i = 0; i < blades; i++) {
    const a1 = ((i / blades) * 360 + rotDeg) * (Math.PI / 180);
    const a2 = (((i + 1) / blades) * 360 + rotDeg) * (Math.PI / 180);
    const aOut = (((i + 1.8) / blades) * 360 + rotDeg) * (Math.PI / 180);
    const p1x = cx + Math.cos(a1) * innerR, p1y = cy + Math.sin(a1) * innerR;
    const p2x = cx + Math.cos(a2) * innerR, p2y = cy + Math.sin(a2) * innerR;
    const p3x = cx + Math.cos(aOut) * outerR, p3y = cy + Math.sin(aOut) * outerR;
    const p4x = cx + Math.cos(a1 + 0.35) * outerR, p4y = cy + Math.sin(a1 + 0.35) * outerR;
    bladeSvg += `<polygon points="${p1x.toFixed(1)},${p1y.toFixed(1)} ${p2x.toFixed(1)},${p2y.toFixed(1)} ${p3x.toFixed(1)},${p3y.toFixed(1)} ${p4x.toFixed(1)},${p4y.toFixed(1)}" fill="#1B1B19" stroke="${C.PAPER}" stroke-opacity="0.55" stroke-width="1.6" />`;
  }

  // Vox proportional f-stop circle comparison chart at bottom
  const stops = [
    { label: "f/1.4", r: 34 },
    { label: "f/2.8", r: 26 },
    { label: "f/5.6", r: 19 },
    { label: "f/11", r: 13 },
    { label: "f/16", r: 9 },
  ];
  let chartSvg = "";
  stops.forEach((st, idx) => {
    const sx = 175 + idx * 142;
    const active = Math.abs(Math.log2(fVal) - Math.log2(parseFloat(st.label.slice(2)))) < 0.7;
    chartSvg += `
      <circle cx="${sx}" cy="618" r="${st.r}" fill="${active ? C.ACCENT : "#2A2A27"}" stroke="${active ? "#141414" : C.PAPER}" stroke-width="2" />
      <text x="${sx}" y="676" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="800" fill="${active ? C.ACCENT : "#141414"}">${st.label}</text>
    `;
  });

  const fText = `f/${fVal < 10 ? fVal.toFixed(1) : Math.round(fVal)}`;
  svg.innerHTML = `
    ${C.regMarks(50, 45, 820, 730)}
    <g transform="rotate(-1.2 460 390)">
      <rect x="88" y="74" width="744" height="644" fill="#070707" fill-opacity="0.58" transform="translate(12 14)" />
      <rect x="88" y="74" width="744" height="644" fill="${C.PAPER}" stroke="#141414" stroke-width="2.5" />
      <rect x="398" y="60" width="124" height="26" fill="${C.ACCENT}" transform="rotate(${(2 + wig * 0.3).toFixed(1)} 460 73)" />
      <text x="118" y="114" font-family="DejaVu Sans Mono, monospace" font-size="17" font-weight="800" fill="#141414">LENS CUTAWAY // APERTURE SCALE</text>
      <text x="802" y="114" text-anchor="end" font-family="DejaVu Sans Mono, monospace" font-size="17" font-weight="900" fill="${C.ACCENT}">${fText}</text>
    </g>

    <rect x="118" y="136" width="684" height="390" fill="#141413" stroke="#141414" stroke-width="2.5" />
    <circle cx="${cx}" cy="${cy}" r="${outerR}" fill="none" stroke="${C.PAPER}" stroke-width="2.5" />
    ${bladeSvg}
    <circle cx="${cx}" cy="${cy}" r="${innerR.toFixed(1)}" fill="none" stroke="${C.ACCENT}" stroke-width="4" />
    <rect x="${cx - 64}" y="${cy - 22}" width="128" height="44" fill="${C.ACCENT}" />
    <text x="${cx}" y="${cy + 9}" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="28" font-weight="900" fill="#141414">${fText}</text>

    ${C.calloutArrow(675, 225, 620, 265, cx + innerR + 12, cy - 18, C.clamp(p * 2.4, 0, 1), C.ACCENT)}
    <rect x="612" y="182" width="174" height="32" fill="${C.PAPER}" />
    <text x="699" y="203" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="15" font-weight="900" fill="#141414">${normWide > 0.5 ? "WIDE = BOKEH" : "NARROW = SHARP"}</text>

    <!-- Bottom f-stop comparison scale -->
    ${chartSvg}
  `;
  return `${params.label || "APERTURE"} — ${params.sublabel || "THE EYE OF THE LENS"}`;
};
