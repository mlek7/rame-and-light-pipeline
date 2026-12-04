window.MOTION_TEMPLATES.aperture_iris = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const wig = C.wiggle(frameIdx, 5, 0.8);
  const eased = C.easeInOutCubic(C.clamp(p * (params.speed || 1.0), 0, 1));
  const fStart = params.start_fstop ?? 1.4;
  const fEnd = params.end_fstop ?? 16.0;
  const fVal = C.lerp(fStart, fEnd, eased);
  const photo = params.photo_a || "";

  // Physically accurate: smaller f-number = wider opening & softer bokeh blur
  const normWide = 1.0 - C.clamp((Math.log2(fVal) - Math.log2(1.4)) / (Math.log2(16) - Math.log2(1.4)), 0, 1);
  const innerR = C.lerp(42, 138, normWide);
  const bokehBlur = C.lerp(0.2, 7.5, normWide);
  const cx = 460;
  const cy = 330;
  const outerR = 172;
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
    bladeSvg += `<polygon points="${p1x.toFixed(1)},${p1y.toFixed(1)} ${p2x.toFixed(1)},${p2y.toFixed(1)} ${p3x.toFixed(1)},${p3y.toFixed(1)} ${p4x.toFixed(1)},${p4y.toFixed(1)}" fill="#1B1B19" fill-opacity="0.86" stroke="${C.PAPER}" stroke-opacity="0.58" stroke-width="1.5" />`;
  }

  const stops = [
    { label: "f/1.4", r: 30 },
    { label: "f/2.8", r: 24 },
    { label: "f/5.6", r: 18 },
    { label: "f/11", r: 13 },
    { label: "f/16", r: 9 },
  ];
  let chartSvg = "";
  stops.forEach((st, idx) => {
    const sx = 188 + idx * 136;
    const active = Math.abs(Math.log2(fVal) - Math.log2(parseFloat(st.label.slice(2)))) < 0.7;
    chartSvg += `
      <circle cx="${sx}" cy="616" r="${st.r}" fill="${active ? C.ACCENT : "#2A2A27"}" stroke="${active ? "#141414" : C.PAPER}" stroke-width="2" />
      <text x="${sx}" y="672" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="800" fill="${active ? C.ACCENT : "#141414"}">${st.label}</text>
    `;
  });

  const photoLayer = photo
    ? `
      <g clip-path="url(#aperturePhotoClip)">
        <rect x="128" y="136" width="664" height="388" fill="#111111" />
        <image href="${photo}" x="128" y="136" width="664" height="388" preserveAspectRatio="xMidYMid meet" filter="url(#irisBokehBlur)" opacity="0.82" />
        <rect x="128" y="136" width="664" height="388" fill="#0D0D0D" fill-opacity="0.28" />
      </g>
      <g clip-path="url(#irisInnerClip)">
        <image href="${photo}" x="128" y="136" width="664" height="388" preserveAspectRatio="xMidYMid meet" opacity="0.98" />
      </g>
    `
    : "";

  const fText = `f/${fVal < 10 ? fVal.toFixed(1) : Math.round(fVal)}`;
  svg.innerHTML = `
    <defs>
      <clipPath id="aperturePhotoClip"><rect x="128" y="136" width="664" height="388" /></clipPath>
      <clipPath id="lensBarrelClip"><circle cx="${cx}" cy="${cy}" r="${outerR}" /></clipPath>
      <clipPath id="irisInnerClip"><circle cx="${cx}" cy="${cy}" r="${innerR.toFixed(1)}" /></clipPath>
      <filter id="irisBokehBlur"><feGaussianBlur stdDeviation="${bokehBlur.toFixed(2)}" /></filter>
    </defs>
    ${C.regMarks(54, 48, 812, 724)}
    <g transform="rotate(-0.8 460 390)">
      <rect x="96" y="76" width="728" height="638" fill="#070707" fill-opacity="0.56" transform="translate(10 12)" />
      <rect x="96" y="76" width="728" height="638" fill="${C.PAPER}" stroke="#141414" stroke-width="2.5" />
      <rect x="398" y="64" width="124" height="24" fill="${C.ACCENT}" transform="rotate(${(1.5 + wig * 0.25).toFixed(1)} 460 76)" />
      <text x="128" y="114" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="800" fill="#141414">LENS CUTAWAY // APERTURE SCALE</text>
      <text x="792" y="114" text-anchor="end" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="900" fill="${C.ACCENT}">${fText}</text>
    </g>

    <rect x="128" y="136" width="664" height="388" fill="#141413" stroke="#141414" stroke-width="2.5" />
    ${photoLayer}
    <g clip-path="url(#lensBarrelClip)">
      ${bladeSvg}
    </g>
    <circle cx="${cx}" cy="${cy}" r="${outerR}" fill="none" stroke="${C.PAPER}" stroke-width="2.5" />
    <circle cx="${cx}" cy="${cy}" r="${innerR.toFixed(1)}" fill="none" stroke="${C.ACCENT}" stroke-width="4" />
    <rect x="${cx - 60}" y="${cy - 21}" width="120" height="42" fill="${C.ACCENT}" rx="3" />
    <text x="${cx}" y="${cy + 9}" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="26" font-weight="900" fill="#141414">${fText}</text>

    <rect x="606" y="152" width="174" height="30" fill="${C.PAPER}" rx="2" />
    <text x="693" y="172" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="14" font-weight="900" fill="#141414">${normWide > 0.5 ? "WIDE = BOKEH" : "NARROW = SHARP"}</text>

    ${chartSvg}
  `;
  return `${params.label || "APERTURE"} — ${params.sublabel || "THE EYE OF THE LENS"}`;
};
