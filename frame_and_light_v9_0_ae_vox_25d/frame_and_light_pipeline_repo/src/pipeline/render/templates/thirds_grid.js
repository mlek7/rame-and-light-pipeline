window.MOTION_TEMPLATES.thirds_grid = function (svg, params, p, timeSec, frameIdx, sceneIndex) {
  const C = window.MotionCommon;
  const activeNodes = Array.isArray(params.active_nodes) ? params.active_nodes : [1, 4];
  const drawP = C.easeOutExpo(C.clamp(p * 2.4 + 0.12, 0, 1));
  const pulse = 1 + 0.16 * Math.sin(p * Math.PI * 4 * Number(params.tension_pulse || 1.0));

  // Full-bleed golden-ratio / rule-of-thirds architectural lines over 1080x1920
  const gx1 = 360, gx2 = 720, gy1 = 640, gy2 = 1280;
  const pts = [
    [gx1, gy1],
    [gx2, gy1],
    [gx1, gy2],
    [gx2, gy2],
  ];

  let nodesSvg = "";
  pts.forEach(([nx, ny], idx) => {
    const active = activeNodes.includes(idx + 1);
    const r = active ? 22 * pulse : 9;
    nodesSvg += `
      <circle cx="${nx}" cy="${ny}" r="${r.toFixed(1)}" fill="none"
        stroke="${active ? C.CRIMSON_BRIGHT : C.PARCHMENT}" stroke-width="${active ? 3.2 : 1.5}"
        opacity="${(active ? 0.92 : 0.45) * drawP}" />
      ${active ? `<circle cx="${nx}" cy="${ny}" r="5" fill="${C.CRIMSON_BRIGHT}" opacity="${drawP.toFixed(2)}" />` : ""}
    `;
  });

  const overlaySvg = `
    <g opacity="${(0.84 * drawP).toFixed(2)}">
      <line x1="${gx1}" y1="240" x2="${gx1}" y2="${(240 + 1320 * drawP).toFixed(1)}" stroke="rgba(242,232,213,0.42)" stroke-width="1.6" stroke-dasharray="8 8" />
      <line x1="${gx2}" y1="240" x2="${gx2}" y2="${(240 + 1320 * drawP).toFixed(1)}" stroke="rgba(242,232,213,0.42)" stroke-width="1.6" stroke-dasharray="8 8" />
      <line x1="60" y1="${gy1}" x2="${(60 + 960 * drawP).toFixed(1)}" y2="${gy1}" stroke="rgba(242,232,213,0.42)" stroke-width="1.6" stroke-dasharray="8 8" />
      <line x1="60" y1="${gy2}" x2="${(60 + 960 * drawP).toFixed(1)}" y2="${gy2}" stroke="rgba(242,232,213,0.42)" stroke-width="1.6" stroke-dasharray="8 8" />
      ${nodesSvg}
    </g>
  `;

  svg.innerHTML = C.render25DScene({
    params,
    p,
    sceneIndex: sceneIndex || 2,
    headline: params.label || "RULE OF THIRDS",
    kicker: "COMPOSITION",
    subnote: params.sublabel || "VISUAL TENSION & GRAVITY",
    overlaySvg,
    textOpts: { maxLines: 3, startY: 420, invertMiddle: true },
  });
  return `${params.label || "COMPOSITION"} // ${params.sublabel || "RULE OF THIRDS"}`;
};
