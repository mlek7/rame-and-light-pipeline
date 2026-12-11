window.MOTION_TEMPLATES.story_frame = function (svg, params, p) {
  const C = window.MotionCommon;
  const badge = C.escapeHtml((params.badge || params.label || "VISUAL PROOF").toUpperCase());
  const headline = C.escapeHtml((params.headline || params.sublabel || "").toUpperCase());
  const subnote = C.escapeHtml((params.subnote || "").toUpperCase());
  const photo = params.photo_a || "";

  const cardIn = C.easeOutExpo(C.clamp(p * 4.5 + 0.22, 0, 1));
  const hlSwipe = C.clamp((p - 0.10) * 3.2, 0, 1);
  const kbScale = C.lerp(1.01, 1.09, p);
  const panX = C.lerp(-10, 10, p);
  const slideY = C.lerp(18, 0, cardIn);

  const px = 44, py = 46, pw = 832, ph = 552;
  const hlSize = headline.length > 34 ? 30 : headline.length > 22 ? 36 : 44;
  const hlBarW = Math.min(820, Math.max(280, headline.length * (hlSize * 0.58) + 44));
  const badgeW = Math.min(440, badge.length * 13 + 42);

  svg.innerHTML = `
    <defs>
      <clipPath id="storyPhotoClip"><rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="12" /></clipPath>
      <linearGradient id="storyGrad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#0B0B0A" stop-opacity="0.10" />
        <stop offset="68%" stop-color="#0B0B0A" stop-opacity="0.16" />
        <stop offset="100%" stop-color="#0B0B0A" stop-opacity="0.86" />
      </linearGradient>
    </defs>

    <g transform="translate(0, ${slideY.toFixed(1)})">
      <rect x="${px + 8}" y="${py + 14}" width="${pw}" height="${ph}" rx="12" fill="rgba(0,0,0,0.55)" />
      ${C.coverPhoto(photo, "storyPhotoClip", px, py, pw, ph, kbScale, panX, 0)}
      <rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="12" fill="url(#storyGrad)" />
      <rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="12" fill="none" stroke="rgba(245,243,236,0.26)" stroke-width="2" />
      ${C.viewfinderCorners(px + 20, py + 20, pw - 40, ph - 40, 22, "rgba(245,243,236,0.65)", 2.2)}

      <rect x="${px + 24}" y="${py + 24}" width="${badgeW}" height="34" rx="4" fill="${C.YELLOW}" />
      <text x="${px + 42}" y="${py + 46}" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="900" letter-spacing="2" fill="${C.INK}">${badge}</text>

      ${headline ? `
        ${C.highlighterPill(460 - hlBarW / 2, subnote ? 626 : 648, hlBarW, hlSize + 16, hlSwipe, C.YELLOW)}
        <text x="460" y="${subnote ? 626 + hlSize + 2 : 648 + hlSize + 2}" text-anchor="middle"
          font-family="Inter, DejaVu Sans, sans-serif" font-size="${hlSize}" font-weight="900" letter-spacing="-0.6" fill="${C.INK}">${headline}</text>
      ` : ""}
      ${subnote ? `
        <text x="460" y="730" text-anchor="middle"
          font-family="DejaVu Sans Mono, monospace" font-size="18" font-weight="800" letter-spacing="1.6" fill="${C.CREAM}">${subnote}</text>
        ${C.handUnderline(260, 744, 660, hlSwipe, C.ACCENT)}
      ` : ""}
    </g>
  `;
  return `${params.badge || params.label || "VISUAL STUDY"}`;
};
