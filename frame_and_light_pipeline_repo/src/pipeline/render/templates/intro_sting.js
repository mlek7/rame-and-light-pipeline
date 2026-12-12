window.MOTION_TEMPLATES.intro_sting = function (svg, params, p, timeSec, frameIdx, sceneIndex) {
  const C = window.MotionCommon;
  const headline = (params.hook_headline || "WHY YOUR PHOTOS LOOK FLAT").trim();
  const kicker = (params.hook_kicker || "VISUAL ESSAY").trim();

  // Monumental opening hook: full-bleed 2.5D scene + giant stacked crimson/parchment serif+sans typography behind subject!
  svg.innerHTML = C.render25DScene({
    params,
    p,
    sceneIndex: sceneIndex || 0,
    headline,
    kicker,
    textOpts: {
      maxLines: 3,
      startY: 495,
      invertMiddle: true,
    },
  });
  return "";
};
