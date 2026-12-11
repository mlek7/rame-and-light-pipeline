window.MOTION_TEMPLATES.intro_sting = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const kicker = C.escapeHtml((params.hook_kicker || "99% MISS THIS").toUpperCase());
  const rawHeadline = String(params.hook_headline || params.brand_name || "WHY YOUR PHOTOS LOOK FLAT")
    .trim()
    .toUpperCase();
  const photo = params.photo_a || "";

  const words = rawHeadline.split(/\s+/).filter(Boolean);
  let line1 = rawHeadline;
  let line2 = "";
  if (words.length >= 3) {
    const mid = Math.ceil(words.length / 2);
    line1 = words.slice(0, mid).join(" ");
    line2 = words.slice(mid).join(" ");
  }

  const swipe = C.easeOutExpo(C.clamp(p * 3.2 + 0.16, 0, 1));
  const pinDrop = C.clamp(p * 4.0, 0, 1);
  const arrowDraw = C.clamp((p - 0.12) * 3.0, 0, 1);
  const wig = C.wiggle(frameIdx, 4, 0.9);
  const kbScale = C.lerp(1.0, 1.028, p);

  // True 3:2 (696x464) uncropped archival cutout photo taped onto beige paper!
  const px = 112, py = 126, pw = 696, ph = 464;
  const photoLayer = photo
    ? `
      <g clip-path="url(#hookPhotoClip)">
        <rect x="${px}" y="${py}" width="${pw}" height="${ph}" fill="#1A1917" />
        <image href="${photo}" x="${px}" y="${py}" width="${pw}" height="${ph}" preserveAspectRatio="xMidYMid meet"
          transform="translate(${px + pw / 2} ${py + ph / 2}) scale(${kbScale.toFixed(4)}) translate(${-(px + pw / 2)} ${-(py + ph / 2)})" />
      </g>
    `
    : `<rect x="${px}" y="${py}" width="${pw}" height="${ph}" fill="#262420" />`;

  const headlineSize = Math.max(line1.length, line2.length) > 16 ? 42 : 48;
  const hlWidth = Math.min(720, Math.max(320, line2.length * (headlineSize * 0.62) + 52));

  svg.innerHTML = `
    <defs>
      <clipPath id="hookPhotoClip">
        <rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="2" />
      </clipPath>
    </defs>

    ${C.regMarks(50, 44, 820, 732)}

    <!-- Back layer: slightly rotated vintage newspaper clipping for Vox collage depth -->
    ${C.newsClipping(64, 86, 792, 650, -2.1 + wig * 0.12, "FRAME & LIGHT // EDITORIAL DISPATCH")}

    <!-- Mid layer: crisp white archival polaroid mount with hard paper shadow -->
    <g transform="rotate(${(0.8 + wig * 0.1).toFixed(2)} 460 390)">
      <rect x="92" y="72" width="744" height="688" rx="3" fill="${C.SHADOW}" transform="translate(10 12)" />
      <rect x="92" y="72" width="744" height="688" rx="3" fill="${C.PAPER}" stroke="${C.INK}" stroke-width="2.5" />

      <!-- Archival masking tape on top corners -->
      ${C.maskingTape(175, 76, 118, 26, -11)}
      ${C.maskingTape(745, 78, 112, 26, 9)}

      <!-- Top kicker sticker ABOVE photo (never overlaps faces!) -->
      <g transform="rotate(${(-1.2 + wig * 0.2).toFixed(2)} 220 98)">
        <rect x="114" y="84" width="${Math.min(390, kicker.length * 15 + 42)}" height="32" fill="${C.ACCENT}" stroke="${C.INK}" stroke-width="2" />
        <text x="132" y="106" font-family="DejaVu Sans Mono, monospace" font-size="18" font-weight="900" letter-spacing="2" fill="${C.PAPER}">${kicker}</text>
      </g>
      <text x="806" y="106" text-anchor="end" font-family="DejaVu Sans Mono, monospace" font-size="14" font-weight="800" letter-spacing="2" fill="${C.MUTED}">PLATE 01 // ARCHIVE</text>

      <!-- 100% uncropped 3:2 photograph -->
      ${photoLayer}
      <rect x="${px}" y="${py}" width="${pw}" height="${ph}" fill="none" stroke="${C.INK}" stroke-width="2.5" />

      <!-- Bold 2-line Vox Hook Headline with animated yellow highlighter swipe cleanly BELOW photo -->
      <text x="460" y="${line2 ? 654 : 686}" text-anchor="middle"
        font-family="Inter, DejaVu Sans, sans-serif" font-size="${headlineSize}" font-weight="900" letter-spacing="-0.6"
        fill="${C.INK}">${C.escapeHtml(line1)}</text>

      ${line2 ? `
        ${C.highlighterPill(460 - hlWidth / 2, 672, hlWidth, headlineSize + 14, swipe, C.YELLOW)}
        <text x="460" y="${672 + headlineSize + 1}" text-anchor="middle"
          font-family="Inter, DejaVu Sans, sans-serif" font-size="${headlineSize}" font-weight="900" letter-spacing="-0.6"
          fill="${C.INK}">${C.escapeHtml(line2)}</text>
      ` : ""}
    </g>

    <!-- Foreground 2.5D animated crimson map pin + hand-drawn pointer arrow -->
    ${C.pushPin(460, 74, pinDrop, C.ACCENT)}
    ${C.calloutArrow(848, 224, 868, 174, 816, 152, arrowDraw, C.ACCENT)}
  `;
  return "";
};
