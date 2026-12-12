window.MOTION_TEMPLATES.story_frame = function (svg, params, p, timeSec, frameIdx, sceneIndex) {
  const C = window.MotionCommon;
  const badge = (params.badge || params.label || "VISUAL STORY").trim();
  const headline = (params.headline || params.sublabel || "").trim();
  const subnote = (params.subnote || "").trim();

  svg.innerHTML = C.render25DScene({
    params,
    p,
    sceneIndex: sceneIndex || 1,
    headline,
    kicker: badge,
    subnote,
    textOpts: {
      maxLines: 3,
      startY: 495,
      invertMiddle: false,
    },
  });
  return badge;
};
