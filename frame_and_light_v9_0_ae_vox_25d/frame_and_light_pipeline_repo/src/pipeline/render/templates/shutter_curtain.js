window.MOTION_TEMPLATES.shutter_curtain = function (svg, params, p) {
  const C = window.MotionCommon;
  const wipe = C.easeInOutCubic(C.clamp((p - 0.12) / 0.65, 0, 1));
  const splitX = C.lerp(780, 300, wipe);

  svg.innerHTML = C.renderWipeScene({
    params,
    p,
    splitX,
    title: (params.label || "SHUTTER SPEED").trim(),
    leftBadge: `FAST // ${(params.fast_label || "1/1000S").toUpperCase()}`,
    rightBadge: `SLOW // ${(params.slow_label || "1/4S").toUpperCase()}`,
  });
  return `${params.label || "SHUTTER SPEED"} // ${params.fast_label || "1/1000S"} VS ${params.slow_label || "1/4S"}`;
};
