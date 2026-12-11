window.MOTION_TEMPLATES.stat_punch = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const stat = (params.big_stat || "3 SECONDS").toUpperCase();
  const kicker = C.escapeHtml((params.badge || "THE SECRET").toUpperCase());
  const note = C.escapeHtml((params.caption_note || params.sublabel || "LIGHT BEATS EXPENSIVE GEAR").toUpperCase());
  const photo = params.photo_a || "";

  const wig = C.wiggle(frameIdx, 17, 0.8);
  const odoP = C.clamp((p - 0.12) * 2.6, 0, 1);
  const hlSwipe = C.clamp((p - 0.22) * 2.8, 0, 1);
  const pinDrop = C.clamp(p * 3.6, 0, 1);
  const kbScale = C.lerp(1.0, 1.028, p);

  // Uncropped 3:2 archival cutout photo (648x432) pinned above odometer takeaway card
  const px = 136, py = 114, pw = 648, ph = 432;
  const photoLayer = photo
    ? `
      <g clip-path="url(#statPhotoClip)">
        <rect x="${px}" y="${py}" width="${pw}" height="${ph}" fill="#1A1917" />
        <image href="${photo}" x="${px}" y="${py}" width="${pw}" height="${ph}" preserveAspectRatio="xMidYMid meet"
          transform="translate(${px + pw / 2} ${py + ph / 2}) scale(${kbScale.toFixed(4)}) translate(${-(px + pw / 2)} ${-(py + ph / 2)})" />
      </g>
    `
    : `<rect x="${px}" y="${py}" width="${pw}" height="${ph}" fill="#262420" />`;

  const statSize = stat.length > 15 ? 44 : stat.length > 10 ? 56 : stat.length > 7 ? 68 : 78;
  const noteSize = note.length > 40 ? 18 : note.length > 30 ? 20 : 23;
  const hlW = Math.min(672, Math.max(240, stat.length * (statSize * 0.6) + 46));

  svg.innerHTML = `
    <defs>
      <clipPath id="statPhotoClip"><rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="2" /></clipPath>
    </defs>
    ${C.regMarks(50, 44, 820, 732)}

    <!-- Vintage map & newsprint layers for 2.5D Vox collage depth -->
    ${C.mapBackdrop(64, 62, 792, 694, C.clamp(p * 1.5, 0, 1))}
    ${C.newsClipping(94, 84, 732, 492, -1.6 + wig * 0.1, "KEY EVIDENCE // EDITORIAL INDEX")}

    <!-- Top kicker stamp -->
    <rect x="${460 - Math.min(240, kicker.length * 9 + 34)}" y="60" width="${Math.min(480, kicker.length * 18 + 68)}" height="32" fill="${C.ACCENT}" stroke="${C.INK}" stroke-width="2" />
    <text x="460" y="82" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="15" font-weight="900" letter-spacing="3" fill="${C.PAPER}">${kicker}</text>

    <!-- Framed uncropped polaroid cutout photo -->
    <g transform="rotate(${(0.7 - wig * 0.1).toFixed(2)} 460 330)">
      <rect x="${px - 14}" y="${py - 12}" width="${pw + 28}" height="${ph + 28}" rx="3" fill="${C.SHADOW}" transform="translate(9 11)" />
      <rect x="${px - 14}" y="${py - 12}" width="${pw + 28}" height="${ph + 28}" rx="3" fill="${C.PAPER}" stroke="${C.INK}" stroke-width="2.5" />
      ${C.maskingTape(200, py - 12, 106, 22, -9)}
      ${C.maskingTape(720, py - 12, 106, 22, 8)}
      ${photoLayer}
      <rect x="${px}" y="${py}" width="${pw}" height="${ph}" fill="none" stroke="${C.INK}" stroke-width="2" />
    </g>

    <!-- Newspaper-cutout Odometer Stat Card below photo with Vox yellow highlighter sweep -->
    <g transform="rotate(${(-0.6 + wig * 0.1).toFixed(2)} 460 666)">
      <rect x="92" y="576" width="736" height="176" rx="3" fill="${C.INK}" transform="translate(7 8)" />
      <rect x="92" y="576" width="736" height="176" rx="3" fill="${C.PAPER}" stroke="${C.INK}" stroke-width="3" />
      ${C.highlighterPill(460 - hlW / 2, 594, hlW, statSize + 14, hlSwipe, C.YELLOW)}
      ${C.odometerStat(stat, 460, 594 + statSize + 2, statSize, odoP, C.INK, "statOdoClip")}
      <text x="460" y="728" text-anchor="middle"
        font-family="DejaVu Sans Mono, monospace" font-size="${noteSize}" font-weight="900" letter-spacing="1.2" fill="${C.ACCENT}">${note}</text>
    </g>

    <!-- Foreground red push-pin -->
    ${C.pushPin(776, 588, pinDrop, C.ACCENT)}
  `;
  return `${params.badge || "KEY TAKEAWAY"}`;
};
