window.MOTION_TEMPLATES.stat_punch = function (svg, params, p, timeSec, frameIdx, sceneIndex) {
  const C = window.MotionCommon;
  const badge = (params.badge || params.label || "KEY TAKEAWAY").trim();
  const bigStat = (params.big_stat || "3 SECONDS").trim();
  const note = (params.caption_note || params.sublabel || "").trim();

  // Monumental crimson/parchment stat typography sandwiched in 2.5D depth behind the foreground subject cutout!
  svg.innerHTML = C.render25DScene({
    params,
    p,
    sceneIndex: sceneIndex || 2,
    headline: bigStat,
    kicker: badge,
    subnote: note,
    textOpts: {
      maxLines: 3,
      startY: 505,
      invertMiddle: true,
    },
  });
  return badge;
};
