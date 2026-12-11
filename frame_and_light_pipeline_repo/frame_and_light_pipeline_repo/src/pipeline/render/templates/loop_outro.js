window.MOTION_TEMPLATES.loop_outro = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const brand = C.escapeHtml((params.brand_name || "FRAME & LIGHT").toUpperCase());
  const cue = C.escapeHtml((params.closing_cue || "WATCH THE LOOP").toUpperCase());
  const photo = params.photo_a || "";
  const wig = C.wiggle(frameIdx, 23, 0.9);

  const closeT = C.easeInOutCubic(p);
  const backRot = C.lerp(-3.8, 0, closeT);
  const frontRot = C.lerp(1.4, 0, closeT);
  const scale = C.lerp(1.0, 0.97, closeT);
  const kbScale = C.lerp(1.02, 1.0, closeT);

  const photoLayer = photo
    ? `
      <g clip-path="url(#outroPhotoClip)">
        <rect x="148" y="210" width="624" height="364" fill="#1A1917" />
        <image href="${photo}" x="148" y="210" width="624" height="364" preserveAspectRatio="xMidYMid meet"
          transform="translate(460 392) scale(${kbScale.toFixed(4)}) translate(-460 -392)" opacity="0.55" />
        <rect x="148" y="210" width="624" height="364" fill="#1B1A18" fill-opacity="0.46" />
      </g>
    `
    : `<rect x="148" y="210" width="624" height="364" fill="#1B1A18" />`;

  svg.innerHTML = `
    <defs>
      <clipPath id="outroPhotoClip"><rect x="148" y="210" width="624" height="364" /></clipPath>
    </defs>
    ${C.regMarks(54, 62, 812, 696)}
    <g transform="translate(460 400) scale(${scale.toFixed(3)}) translate(-460 -400)">
      <!-- Stacked newsprint clipping behind -->
      <g transform="rotate(${backRot.toFixed(2)} 460 400)">
        ${C.newsClipping(106, 152, 708, 496, 0, "FRAME & LIGHT // SEAMLESS LOOP EDITION")}
      </g>

      <!-- Front archival cutout card closing cleanly back to Frame 0 -->
      <g transform="rotate(${frontRot.toFixed(2)} 460 400)">
        <rect x="128" y="176" width="664" height="444" rx="3" fill="${C.SHADOW}" transform="translate(10 12)" />
        <rect x="128" y="176" width="664" height="444" rx="3" fill="${C.PAPER}" stroke="${C.INK}" stroke-width="3" />
        ${photoLayer}
        <rect x="148" y="210" width="624" height="364" fill="none" stroke="${C.INK}" stroke-width="2.5" />
        ${C.maskingTape(460, 176, 134, 28, -2.5 + wig * 0.3)}

        <rect x="296" y="248" width="328" height="38" fill="${C.YELLOW}" stroke="${C.INK}" stroke-width="2.5" />
        <text x="460" y="274" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="18" font-weight="900" letter-spacing="4" fill="${C.INK}">${cue} ↺</text>

        <text x="460" y="392" text-anchor="middle" font-family="Inter, DejaVu Sans, sans-serif" font-size="52" font-weight="900" letter-spacing="7" fill="${C.PAPER}">${brand}</text>
        <rect x="242" y="456" width="436" height="34" fill="${C.ACCENT}" />
        <text x="460" y="479" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="900" letter-spacing="3.5" fill="${C.PAPER}">FOLLOW TO SEE DIFFERENTLY</text>
      </g>
    </g>
  `;
  return "";
};
