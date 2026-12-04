window.MOTION_TEMPLATES.loop_outro = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const brand = C.escapeHtml((params.brand_name || "FRAME & LIGHT").toUpperCase());
  const cue = C.escapeHtml((params.closing_cue || "WATCH THE LOOP").toUpperCase());
  const accent = params.accent_color || C.ACCENT;
  const photo = params.photo_a || "";
  const wig = C.wiggle(frameIdx, 23, 1.0);

  const closeT = C.easeInOutCubic(p);
  const backRot = C.lerp(-4.2, 0, closeT);
  const frontRot = C.lerp(1.6, 0, closeT);
  const scale = C.lerp(1.0, 0.96, closeT);
  const kbScale = C.lerp(1.02, 1.0, closeT);

  const photoLayer = photo
    ? `
      <g clip-path="url(#outroPhotoClip)">
        <rect x="130" y="206" width="660" height="378" fill="#101010" />
        <image href="${photo}" x="130" y="206" width="660" height="378" preserveAspectRatio="xMidYMid meet"
          transform="translate(460 395) scale(${kbScale.toFixed(4)}) translate(-460 -395)" opacity="0.68" />
        <rect x="130" y="206" width="660" height="378" fill="#141414" fill-opacity="0.45" />
      </g>
    `
    : "";

  svg.innerHTML = `
    <defs>
      <clipPath id="outroPhotoClip"><rect x="130" y="206" width="660" height="378" /></clipPath>
    </defs>
    ${C.regMarks(60, 70, 800, 680)}
    <g transform="translate(460 400) scale(${scale.toFixed(3)}) translate(-460 -400)">
      <g transform="rotate(${backRot.toFixed(2)} 460 400)">
        <rect x="115" y="155" width="690" height="470" fill="#070707" fill-opacity="0.55" transform="translate(14 16)" />
        <rect x="115" y="155" width="690" height="470" fill="${C.PAPER}" stroke="#141414" stroke-width="3" />
      </g>

      <g transform="rotate(${frontRot.toFixed(2)} 460 400)">
        <rect x="130" y="180" width="660" height="430" fill="#050505" fill-opacity="0.68" transform="translate(12 14)" />
        <rect x="130" y="180" width="660" height="430" fill="#141413" stroke="${C.PAPER}" stroke-opacity="0.9" stroke-width="2.5" />
        ${photoLayer}
        ${C.filmSprockets(130, 180, 660, 430, 12)}
        <rect x="405" y="164" width="110" height="28" fill="${accent}" fill-opacity="0.94" transform="rotate(${(-2.5 + wig * 0.3).toFixed(1)} 460 178)" />

        <rect x="305" y="254" width="310" height="36" fill="${accent}" />
        <text x="460" y="278" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="18" font-weight="900" letter-spacing="4" fill="#141414">${cue} ↺</text>

        <text x="460" y="384" text-anchor="middle" font-family="Inter, DejaVu Sans, sans-serif" font-size="52" font-weight="900" letter-spacing="7" fill="${C.PAPER}">${brand}</text>
        <text x="460" y="484" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="18" font-weight="700" letter-spacing="4" fill="${C.PAPER}" fill-opacity="0.82">FOLLOW TO SEE DIFFERENTLY</text>
      </g>
    </g>
  `;
  return "";
};
