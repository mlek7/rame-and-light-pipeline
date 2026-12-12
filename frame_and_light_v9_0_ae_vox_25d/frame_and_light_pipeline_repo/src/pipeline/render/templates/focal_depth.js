window.MOTION_TEMPLATES.focal_depth = function (svg, params, p, timeSec, frameIdx, sceneIndex) {
  const C = window.MotionCommon;
  const fStart = Number(params.focus_start ?? 0.15);
  const fEnd = Number(params.focus_end ?? 0.85);
  const focusPos = C.lerp(fStart, fEnd, C.easeInOutCubic(p));
  const planes = Array.isArray(params.plane_labels) && params.plane_labels.length >= 3
    ? params.plane_labels
    : ["FOREGROUND", "SUBJECT", "DISTANCE"];

  const bracketX = C.lerp(180, 900, focusPos);
  const overlaySvg = `
    <g opacity="0.88">
      <!-- Sleek cinematic focus-plane rangefinder rail -->
      <line x1="160" y1="1040" x2="920" y2="1040" stroke="rgba(242,232,213,0.36)" stroke-width="2" />
      <rect x="${(bracketX - 18).toFixed(1)}" y="1028" width="36" height="24" rx="2" fill="${C.CRIMSON_BRIGHT}" />
      <text x="160" y="1016" font-family="${C.MONO}" font-size="14" font-weight="800" letter-spacing="2" fill="${C.PARCHMENT}">${C.escapeHtml(planes[0])}</text>
      <text x="540" y="1016" text-anchor="middle" font-family="${C.MONO}" font-size="14" font-weight="800" letter-spacing="2" fill="${C.GOLD}">${C.escapeHtml(planes[1])}</text>
      <text x="920" y="1016" text-anchor="end" font-family="${C.MONO}" font-size="14" font-weight="800" letter-spacing="2" fill="${C.PARCHMENT}">${C.escapeHtml(planes[2])}</text>
    </g>
  `;

  svg.innerHTML = C.render25DScene({
    params,
    p,
    sceneIndex: sceneIndex || 3,
    headline: params.label || "DEPTH OF FIELD",
    kicker: "FOCUS PLANE",
    subnote: params.sublabel || "SEPARATE SUBJECT FROM NOISE",
    overlaySvg,
    textOpts: { maxLines: 3, startY: 425, invertMiddle: true },
  });
  return `${params.label || "DEPTH OF FIELD"}`;
};
