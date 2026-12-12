window.MOTION_TEMPLATES.aperture_iris = function (svg, params, p, timeSec, frameIdx, sceneIndex) {
  const C = window.MotionCommon;
  const fStart = Number(params.start_fstop || 1.4);
  const fEnd = Number(params.end_fstop || 16.0);
  const blades = Math.max(6, Math.min(12, Number(params.blade_count || 9)));
  const easeP = C.easeInOutCubic(C.clamp(p * Number(params.speed || 1.0), 0, 1));
  const curF = C.lerp(fStart, fEnd, easeP);
  const openR = C.lerp(240, 86, easeP);
  const cx = 540, cy = 830;

  let bladeLines = "";
  for (let i = 0; i < blades; i++) {
    const a1 = (i / blades) * Math.PI * 2 + easeP * 0.45;
    const a2 = ((i + 1) / blades) * Math.PI * 2 + easeP * 0.45;
    const x1 = cx + Math.cos(a1) * openR;
    const y1 = cy + Math.sin(a1) * openR;
    const x2 = cx + Math.cos(a2) * 320;
    const y2 = cy + Math.sin(a2) * 320;
    bladeLines += `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}"
      stroke="${C.PARCHMENT}" stroke-width="1.6" stroke-opacity="0.48" />`;
  }

  const overlaySvg = `
    <g opacity="0.88">
      <circle cx="${cx}" cy="${cy}" r="320" fill="none" stroke="rgba(242,232,213,0.34)" stroke-width="2" stroke-dasharray="10 8" />
      <circle cx="${cx}" cy="${cy}" r="${openR.toFixed(1)}" fill="none" stroke="${C.CRIMSON_BRIGHT}" stroke-width="3" />
      ${bladeLines}
      <text x="${cx}" y="${cy + 365}" text-anchor="middle"
        font-family="${C.MONO}" font-size="22" font-weight="800" letter-spacing="4" fill="${C.PARCHMENT}">
        f/${curF.toFixed(1)}  //  ${blades}-BLADE IRIS
      </text>
    </g>
  `;

  svg.innerHTML = C.render25DScene({
    params,
    p,
    sceneIndex: sceneIndex || 1,
    headline: `f/${curF.toFixed(1)}`,
    kicker: params.label || "APERTURE",
    subnote: params.sublabel || "CONTROLLING DEPTH & LIGHT",
    overlaySvg,
    textOpts: { maxLines: 1, startY: 465, fontSize: 196 },
  });
  return `${params.label || "APERTURE"} // f/${curF.toFixed(1)}`;
};
