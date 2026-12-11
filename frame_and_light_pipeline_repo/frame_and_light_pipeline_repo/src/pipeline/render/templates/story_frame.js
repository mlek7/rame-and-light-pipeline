window.MOTION_TEMPLATES.story_frame = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const badge = C.escapeHtml((params.badge || params.label || "VISUAL STORY").toUpperCase());
  const headline = C.escapeHtml((params.headline || params.sublabel || "").toUpperCase());
  const subnote = C.escapeHtml(params.subnote || "");
  const photo = params.photo_a || "";

  const cardIn = C.easeOutExpo(C.clamp(p * 4.2 + 0.2, 0, 1));
  const hlSwipe = C.clamp((p - 0.14) * 3.0, 0, 1);
  const pinDrop = C.clamp((p - 0.08) * 3.8, 0, 1);
  const arrowDraw = C.clamp((p - 0.24) * 2.8, 0, 1);
  const kbScale = C.lerp(1.0, 1.03, p);
  const wig = C.wiggle(frameIdx, 9, 0.85);
  const slideY = C.lerp(28, 0, cardIn);

  // True 3:2 matte gallery cutout (714x476) — 100% uncropped photograph!
  const px = 103, py = 122, pw = 714, ph = 476;
  const photoLayer = photo
    ? `
      <g clip-path="url(#storyPhotoClip)">
        <rect x="${px}" y="${py}" width="${pw}" height="${ph}" fill="#1A1917" />
        <image href="${photo}" x="${px}" y="${py}" width="${pw}" height="${ph}" preserveAspectRatio="xMidYMid meet"
          transform="translate(${px + pw / 2} ${py + ph / 2}) scale(${kbScale.toFixed(4)}) translate(${-(px + pw / 2)} ${-(py + ph / 2)})" />
      </g>
    `
    : `<rect x="${px}" y="${py}" width="${pw}" height="${ph}" fill="#262420" />`;

  const hlSize = headline.length > 34 ? 28 : headline.length > 22 ? 34 : 40;
  const hlBarW = Math.min(736, Math.max(260, headline.length * (hlSize * 0.58) + 40));

  svg.innerHTML = `
    <defs>
      <clipPath id="storyPhotoClip"><rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="2" /></clipPath>
    </defs>
    ${C.regMarks(50, 44, 820, 732)}

    <!-- Layered vintage map + newspaper clipping backing for 2.5D depth -->
    ${C.mapBackdrop(60, 62, 800, 694, C.clamp(p * 1.8, 0, 1))}
    ${C.newsClipping(78, 92, 764, 646, 1.9 - wig * 0.1, "DOCUMENTARY DOSSIER // VISUAL EVIDENCE")}

    <g transform="translate(0, ${slideY.toFixed(1)}) rotate(${(-0.9 + wig * 0.12).toFixed(2)} 460 400)">
      <rect x="82" y="70" width="756" height="678" rx="3" fill="${C.SHADOW}" transform="translate(10 12)" />
      <rect x="82" y="70" width="756" height="678" rx="3" fill="${C.PAPER}" stroke="${C.INK}" stroke-width="2.5" />

      <!-- Masking tape strips -->
      ${C.maskingTape(460, 70, 134, 26, -2.5 + wig * 0.25)}

      <!-- Scene-specific editorial badge header ABOVE photo -->
      <rect x="103" y="84" width="${Math.min(440, badge.length * 14 + 34)}" height="28" fill="${C.INK}" />
      <text x="120" y="103" font-family="DejaVu Sans Mono, monospace" font-size="14" font-weight="900" letter-spacing="2" fill="${C.YELLOW}">${badge}</text>
      <text x="817" y="103" text-anchor="end" font-family="DejaVu Sans Mono, monospace" font-size="13" font-weight="800" letter-spacing="1.5" fill="${C.ACCENT}">FIELD EXHIBIT</text>

      <!-- 100% uncropped bespoke photograph -->
      ${photoLayer}
      <rect x="${px}" y="${py}" width="${pw}" height="${ph}" fill="none" stroke="${C.INK}" stroke-width="2.5" />

      <!-- Yellow highlighter sweep behind bold ink headline BELOW photo -->
      ${C.highlighterPill(460 - hlBarW / 2, subnote ? 616 : 636, hlBarW, hlSize + 14, hlSwipe, C.YELLOW)}
      <text x="460" y="${subnote ? 656 : 676}" text-anchor="middle"
        font-family="Inter, DejaVu Sans, sans-serif" font-size="${hlSize}" font-weight="900" letter-spacing="-0.5" fill="${C.INK}">${headline}</text>
      ${subnote ? `
        <text x="460" y="710" text-anchor="middle"
          font-family="DejaVu Sans Mono, monospace" font-size="17" font-weight="800" letter-spacing="1.4" fill="${C.ACCENT}">${subnote.toUpperCase()}</text>
        ${C.handUnderline(250, 722, 670, hlSwipe, C.ACCENT)}
      ` : ""}
    </g>

    <!-- Foreground 2.5D pin + directional callout arrow -->
    ${C.pushPin(112, 86, pinDrop, C.ACCENT)}
    ${C.calloutArrow(862, 540, 880, 440, 826, 380, arrowDraw, C.ACCENT)}
  `;
  return `${params.badge || params.label || "VISUAL STUDY"}`;
};
