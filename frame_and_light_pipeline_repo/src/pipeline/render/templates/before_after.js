window.MOTION_TEMPLATES.before_after = function (svg, params, p) {
  const C = window.MotionCommon;
  const wipeT = C.easeInOutCubic(C.clamp((p - 0.14) / 0.62, 0, 1));
  const splitX = C.lerp(820, 260, wipeT);

  svg.innerHTML = C.renderWipeScene({
    params,
    p,
    splitX,
    title: (params.label || "THE DIFFERENCE").trim(),
    leftBadge: (params.left_label || "BEFORE").toUpperCase(),
    rightBadge: (params.right_label || "AFTER").toUpperCase(),
  });
  return `${params.label || "CONTRAST"} // ${params.sublabel || "SEE THE SHIFT"}`;
};
