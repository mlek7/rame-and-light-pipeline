window.MOTION_TEMPLATES.loop_outro = function (svg, params, p, timeSec, frameIdx, sceneIndex) {
  const C = window.MotionCommon;
  const brand = (params.brand_name || "FRAME & LIGHT").trim();
  const cue = (params.closing_cue || "LOOK AGAIN").trim();

  const fadeOut = 1 - C.clamp((p - 0.86) / 0.14, 0, 1) * 0.18;

  svg.innerHTML = `
    <g opacity="${fadeOut.toFixed(3)}">
      ${C.render25DScene({
        params,
        p,
        sceneIndex: sceneIndex || 4,
        headline: brand,
        kicker: cue,
        subnote: "FOLLOW TO SEE DIFFERENTLY",
        darkMood: true,
        textOpts: {
          maxLines: 2,
          startY: 540,
          invertMiddle: true,
        },
      })}
    </g>
  `;
  return "";
};
