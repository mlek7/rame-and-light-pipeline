window.MOTION_TEMPLATES.loop_outro = function (svg, params, p) {
  const C = window.MotionCommon;
  const brand = C.escapeHtml((params.brand_name || "FRAME & LIGHT").toUpperCase());
  const cue = C.escapeHtml((params.closing_cue || "LOOK AGAIN").toUpperCase());
  const photo = params.photo_a || "";

  const closeT = C.easeInOutCubic(p);
  const kbScale = C.lerp(1.06, 1.02, closeT);
  const px = 44, py = 46, pw = 832, ph = 548;

  svg.innerHTML = `
    <defs>
      <clipPath id="outroPhotoClip"><rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="12" /></clipPath>
    </defs>

    <rect x="${px + 8}" y="${py + 14}" width="${pw}" height="${ph}" rx="12" fill="rgba(0,0,0,0.55)" />
    ${C.coverPhoto(photo, "outroPhotoClip", px, py, pw, ph, kbScale)}
    <rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="12" fill="rgba(14,14,13,0.48)" />
    <rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="12" fill="none" stroke="rgba(246,200,46,0.55)" stroke-width="2.5" />
    ${C.viewfinderCorners(px + 22, py + 22, pw - 44, ph - 44, 28, C.YELLOW, 3.5)}

    <rect x="290" y="216" width="340" height="40" rx="4" fill="${C.YELLOW}" />
    <text x="460" y="242" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="18" font-weight="900" letter-spacing="3.5" fill="${C.INK}">${cue} ↺</text>

    <text x="460" y="346" text-anchor="middle" font-family="Inter, DejaVu Sans, sans-serif" font-size="58" font-weight="900" letter-spacing="6" fill="${C.CREAM}">${brand}</text>

    <rect x="236" y="400" width="448" height="38" rx="4" fill="${C.ACCENT}" />
    <text x="460" y="425" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="900" letter-spacing="3" fill="${C.CREAM}">FOLLOW FOR MORE VISUAL CRAFT</text>
  `;
  return "";
};
