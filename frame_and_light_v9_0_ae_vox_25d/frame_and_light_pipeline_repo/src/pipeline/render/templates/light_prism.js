window.MOTION_TEMPLATES.light_prism = function (svg, params, p, timeSec, frameIdx, sceneIndex) {
  const C = window.MotionCommon;
  const kStart = Number(params.kelvin_start || 3200);
  const kEnd = Number(params.kelvin_end || 6500);
  const curK = Math.round(C.lerp(kStart, kEnd, C.easeInOutCubic(p)));
  const angle = Number(params.incident_angle_deg || 28);
  const beamShift = C.lerp(-60, 80, p);

  const overlaySvg = `
    <g opacity="0.52">
      <polygon points="${(160 + beamShift).toFixed(1)},240 ${(460 + beamShift).toFixed(1)},240 ${(960 + beamShift).toFixed(1)},1420 ${(520 + beamShift).toFixed(1)},1420"
        fill="url(#aeWarmSunbeam)" />
      <line x1="120" y1="1032" x2="960" y2="1032" stroke="rgba(242,232,213,0.34)" stroke-width="1.5" />
      <circle cx="${(120 + 840 * p).toFixed(1)}" cy="1032" r="7" fill="${C.CRIMSON_BRIGHT}" stroke="${C.PARCHMENT}" stroke-width="2" />
      <text x="120" y="1016" font-family="${C.MONO}" font-size="14" font-weight="800" letter-spacing="2" fill="${C.GOLD}">${kStart}K WARM</text>
      <text x="960" y="1016" text-anchor="end" font-family="${C.MONO}" font-size="14" font-weight="800" letter-spacing="2" fill="${C.PARCHMENT}">${kEnd}K COOL</text>
    </g>
  `;

  svg.innerHTML = C.render25DScene({
    params,
    p,
    sceneIndex: sceneIndex || 1,
    headline: params.label || "QUALITY OF LIGHT",
    kicker: `${curK}K // ${angle}° ANGLE`,
    subnote: params.sublabel || "LIGHT SHAPES EMOTION",
    overlaySvg,
    textOpts: { maxLines: 3, startY: 425, invertMiddle: true },
  });
  return `${params.label || "LIGHT"} // ${curK}K`;
};
