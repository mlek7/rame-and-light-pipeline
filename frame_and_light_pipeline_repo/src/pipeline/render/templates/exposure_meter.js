window.MOTION_TEMPLATES.exposure_meter = function (svg, params, p, timeSec, frameIdx, sceneIndex) {
  const C = window.MotionCommon;
  const evStart = Number(params.ev_start ?? -1.7);
  const evEnd = Number(params.ev_end ?? 0.0);
  const curEv = C.lerp(evStart, evEnd, C.easeInOutCubic(p));
  const evNorm = C.clamp((curEv + 3.0) / 6.0, 0, 1);
  const needleX = C.lerp(180, 900, evNorm);
  const evSign = curEv > 0.05 ? "+" : "";

  let ticks = "";
  for (let i = -3; i <= 3; i++) {
    const tx = C.lerp(180, 900, (i + 3) / 6);
    ticks += `
      <line x1="${tx.toFixed(1)}" y1="1028" x2="${tx.toFixed(1)}" y2="${i === 0 ? 1054 : 1044}"
        stroke="${i === 0 ? C.CRIMSON_BRIGHT : C.PARCHMENT}" stroke-width="${i === 0 ? 3 : 1.5}" opacity="0.82" />
      <text x="${tx.toFixed(1)}" y="1018" text-anchor="middle" font-family="${C.MONO}" font-size="14" font-weight="800" fill="${C.PARCHMENT}">${i > 0 ? "+" + i : i}</text>
    `;
  }

  const overlaySvg = `
    <g opacity="0.90">
      <line x1="180" y1="1040" x2="900" y2="1040" stroke="rgba(242,232,213,0.34)" stroke-width="2" />
      ${ticks}
      <polygon points="${needleX.toFixed(1)},1046 ${(needleX - 11).toFixed(1)},1068 ${(needleX + 11).toFixed(1)},1068" fill="${C.CRIMSON_BRIGHT}" />
    </g>
  `;

  svg.innerHTML = C.render25DScene({
    params,
    p,
    sceneIndex: sceneIndex || 2,
    headline: `${evSign}${curEv.toFixed(1)} EV`,
    kicker: params.label || "EXPOSURE METER",
    subnote: params.sublabel || "BALANCE LIGHT BEFORE THE SHOT",
    overlaySvg,
    textOpts: { maxLines: 1, startY: 465, fontSize: 174 },
  });
  return `${params.label || "EXPOSURE"} // ${evSign}${curEv.toFixed(1)} EV`;
};
