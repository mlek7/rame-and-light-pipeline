window.MOTION_TEMPLATES.intro_sting = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const brand = C.escapeHtml((params.brand_name || "FRAME & LIGHT").toUpperCase());
  const kicker = C.escapeHtml((params.hook_kicker || "TIME & MOTION").toUpperCase());
  const accent = params.accent_color || C.ACCENT;
  const photo = params.photo_a || "";

  const t1 = C.easeOutBack(C.clamp(p * 1.9, 0, 1));
  const t2 = C.easeOutExpo(C.clamp((p - 0.12) * 2.1, 0, 1));
  const t3 = C.easeOutExpo(C.clamp((p - 0.28) * 2.2, 0, 1));
  const wig = C.wiggle(frameIdx, 3, 1.1);

  const backRot = C.lerp(0, -4.2, t1) + wig * 0.25;
  const frontRot = C.lerp(0, 1.6, t1);
  const cardSlideY = C.lerp(90, 0, t1);
  const hlW = 540 * t2;
  const kbScale = C.lerp(1.04, 1.13, p);

  const photoLayer = photo
    ? `
      <g clip-path="url(#introPhotoClip)">
        <image href="${photo}" x="130" y="206" width="660" height="378" preserveAspectRatio="xMidYMid slice"
          transform="translate(460 395) scale(${kbScale.toFixed(4)}) translate(-460 -395)" opacity="0.62" />
        <rect x="130" y="206" width="660" height="378" fill="url(#introScrim)" />
      </g>
    `
    : "";

  svg.innerHTML = `
    <defs>
      <clipPath id="introPhotoClip">
        <rect x="130" y="206" width="660" height="378" />
      </clipPath>
      <linearGradient id="introScrim" x1="0%" y1="0%" x2="0%" y2="100%">
        <stop offset="0%" stop-color="#141414" stop-opacity="0.58" />
        <stop offset="50%" stop-color="#141414" stop-opacity="0.46" />
        <stop offset="100%" stop-color="#141414" stop-opacity="0.72" />
      </linearGradient>
    </defs>
    ${C.regMarks(60, 70, 800, 680)}
    <g transform="translate(0, ${cardSlideY.toFixed(1)})">
      <!-- Tilted off-white newsprint backing card -->
      <g transform="rotate(${backRot.toFixed(2)} 460 400)">
        <rect x="115" y="155" width="690" height="470" fill="#070707" fill-opacity="0.55" transform="translate(14 16)" />
        <rect x="115" y="155" width="690" height="470" fill="${C.PAPER}" stroke="#141414" stroke-width="3" />
        <text x="150" y="192" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="700" fill="#141414" fill-opacity="0.6">ARCHIVE // 35MM VISUAL ESSAY</text>
        <text x="770" y="192" text-anchor="end" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="800" fill="${accent}">NO. 01</text>
      </g>

      <!-- Dark 35mm editorial hero cutout card with real vintage Leica shutter-dial photo -->
      <g transform="rotate(${frontRot.toFixed(2)} 460 400)">
        <rect x="130" y="180" width="660" height="430" fill="#050505" fill-opacity="0.68" transform="translate(12 14)" />
        <rect x="130" y="180" width="660" height="430" fill="#141413" stroke="${C.PAPER}" stroke-opacity="0.9" stroke-width="2.5" />
        ${photoLayer}
        ${C.filmSprockets(130, 180, 660, 430, 12)}

        <!-- Terracotta tape strip on top -->
        <rect x="405" y="164" width="110" height="28" fill="${accent}" fill-opacity="0.94" transform="rotate(${(-2.5 + wig * 0.4).toFixed(1)} 460 178)" />

        <!-- Editorial kicker pill -->
        <g opacity="${t2.toFixed(2)}">
          <rect x="305" y="254" width="310" height="36" fill="${C.PAPER}" />
          <text x="460" y="278" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="18" font-weight="800" letter-spacing="4" fill="#141414">${kicker}</text>
        </g>

        <!-- Signature Vox terracotta highlighter swipe behind Brand Name -->
        <rect x="190" y="324" width="${hlW.toFixed(1)}" height="86" fill="${accent}" />
        <text x="460" y="384" text-anchor="middle" font-family="Inter, DejaVu Sans, sans-serif" font-size="54" font-weight="900" letter-spacing="7" fill="${t2 > 0.35 ? "#141414" : C.PAPER}">${brand}</text>

        <!-- Annotated editorial sub-rule -->
        <g opacity="${t3.toFixed(2)}">
          <line x1="210" y1="448" x2="710" y2="448" stroke="${C.PAPER}" stroke-opacity="0.45" stroke-width="2" stroke-dasharray="6 6" />
          <text x="460" y="492" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="20" font-weight="700" letter-spacing="3" fill="${C.PAPER}">PHOTOGRAPHY EXPLAINED IN MOTION</text>
          <circle cx="178" cy="485" r="6" fill="${accent}" />
          <circle cx="742" cy="485" r="6" fill="${accent}" />
        </g>
      </g>
    </g>
  `;
  return "";
};
