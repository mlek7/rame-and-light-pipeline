window.MOTION_TEMPLATES.intro_sting = function (svg, params, p) {
  const C = window.MotionCommon;
  const kicker = C.escapeHtml((params.hook_kicker || "LOOK CLOSER").toUpperCase());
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

  const punch = C.easeOutExpo(C.clamp(p * 3.8 + 0.25, 0, 1));
  const swipe = C.easeOutExpo(C.clamp(p * 3.4 + 0.12, 0, 1));
  const kbScale = C.lerp(1.02, 1.11, p);
  const bracketInset = C.lerp(28, 0, punch);

  const px = 44, py = 46, pw = 832, ph = 548;
  const headlineSize = Math.max(line1.length, line2.length) > 17 ? 44 : 52;
  const hlWidth = Math.min(820, Math.max(300, line2.length * (headlineSize * 0.62) + 46));
  const kickerW = Math.min(440, kicker.length * 14 + 44);

  svg.innerHTML = `
    <defs>
      <clipPath id="hookPhotoClip">
        <rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="12" />
      </clipPath>
      <linearGradient id="hookBottomScrim" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="#0B0B0A" stop-opacity="0.05" />
        <stop offset="58%" stop-color="#0B0B0A" stop-opacity="0.18" />
        <stop offset="100%" stop-color="#0B0B0A" stop-opacity="0.88" />
      </linearGradient>
    </defs>

    <rect x="${px + 8}" y="${py + 14}" width="${pw}" height="${ph}" rx="12" fill="rgba(0,0,0,0.55)" />
    ${C.coverPhoto(photo, "hookPhotoClip", px, py, pw, ph, kbScale)}
    <rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="12" fill="url(#hookBottomScrim)" />
    <rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="12" fill="none" stroke="rgba(245,243,236,0.28)" stroke-width="2" />

    ${C.viewfinderCorners(
      px + 22 + bracketInset,
      py + 22 + bracketInset,
      pw - 44 - bracketInset * 2,
      ph - 44 - bracketInset * 2,
      30,
      C.YELLOW,
      3.5
    )}

    <rect x="${px + 28}" y="${py + 28}" width="${kickerW}" height="38" rx="4" fill="${C.ACCENT}" />
    <text x="${px + 48}" y="${py + 53}" font-family="DejaVu Sans Mono, monospace" font-size="18" font-weight="900" letter-spacing="2.2" fill="${C.CREAM}">${kicker}</text>

    <text x="460" y="${line2 ? 662 : 706}" text-anchor="middle"
      font-family="Inter, DejaVu Sans, sans-serif" font-size="${headlineSize}" font-weight="900" letter-spacing="-0.8"
      fill="${C.CREAM}">${C.escapeHtml(line1)}</text>

    ${line2 ? `
      ${C.highlighterPill(460 - hlWidth / 2, 682, hlWidth, headlineSize + 18, swipe, C.YELLOW)}
      <text x="460" y="${682 + headlineSize + 4}" text-anchor="middle"
        font-family="Inter, DejaVu Sans, sans-serif" font-size="${headlineSize}" font-weight="900" letter-spacing="-0.8"
        fill="${C.INK}">${C.escapeHtml(line2)}</text>
    ` : ""}
  `;
  return "";
};
