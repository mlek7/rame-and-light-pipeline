window.MOTION_TEMPLATES.intro_sting = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const kicker = C.escapeHtml((params.hook_kicker || "99% MISS THIS").toUpperCase());
  const rawHeadline = String(params.hook_headline || params.brand_name || "WHY YOUR PHOTOS LOOK FLAT")
    .trim()
    .toUpperCase();
  const accent = params.accent_color || C.ACCENT;
  const photo = params.photo_a || "";

  const words = rawHeadline.split(/\s+/).filter(Boolean);
  let line1 = rawHeadline;
  let line2 = "";
  if (words.length >= 3) {
    const mid = Math.ceil(words.length / 2);
    line1 = words.slice(0, mid).join(" ");
    line2 = words.slice(mid).join(" ");
  }

  // Gentle crisp settle with zero edge clipping inside 920x820 stage
  const swipe = C.easeOutExpo(C.clamp(p * 3.0 + 0.18, 0, 1));
  const wig = C.wiggle(frameIdx, 4, 0.8);
  const kbScale = C.lerp(1.0, 1.025, p);

  // True 3:2 (720x480) matte gallery window — shows 100% of landscape photo UNCROPPED!
  const px = 100, py = 122, pw = 720, ph = 480;
  const photoLayer = photo
    ? `
      <g clip-path="url(#hookPhotoClip)">
        <rect x="${px}" y="${py}" width="${pw}" height="${ph}" fill="#101010" />
        <image href="${photo}" x="${px}" y="${py}" width="${pw}" height="${ph}" preserveAspectRatio="xMidYMid meet"
          transform="translate(${px + pw / 2} ${py + ph / 2}) scale(${kbScale.toFixed(4)}) translate(${-(px + pw / 2)} ${-(py + ph / 2)})" />
      </g>
    `
    : `<rect x="${px}" y="${py}" width="${pw}" height="${ph}" fill="#1C1C1B" />`;

  const headlineSize = Math.max(line1.length, line2.length) > 16 ? 44 : 50;
  const hlWidth = Math.min(680, Math.max(320, line2.length * (headlineSize * 0.62) + 48)) * swipe;

  svg.innerHTML = `
    <defs>
      <clipPath id="hookPhotoClip">
        <rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="4" />
      </clipPath>
    </defs>

    ${C.regMarks(54, 48, 812, 724)}

    <!-- Crisp matte editorial frame strictly bounded within 920x820 -->
    <rect x="82" y="64" width="756" height="696" rx="8" fill="#050505" fill-opacity="0.6" transform="translate(8 10)" />
    <rect x="82" y="64" width="756" height="696" rx="8" fill="#181817" stroke="${C.PAPER}" stroke-opacity="0.9" stroke-width="2.5" />

    <!-- Top header strip ABOVE the photo (never covers subject's head!) -->
    <g transform="rotate(${(-0.9 + wig * 0.18).toFixed(2)} 220 92)">
      <rect x="100" y="76" width="${Math.min(400, kicker.length * 16 + 44)}" height="36" fill="${accent}" rx="3" />
      <text x="122" y="100" font-family="Inter, DejaVu Sans, sans-serif" font-size="20" font-weight="900" letter-spacing="2" fill="${C.PAPER}">${kicker}</text>
    </g>
    <circle cx="806" cy="94" r="6.5" fill="${accent}" />
    <text x="790" y="100" text-anchor="end" font-family="DejaVu Sans Mono, monospace" font-size="15" font-weight="800" letter-spacing="2" fill="${C.PAPER}" fill-opacity="0.82">VISUAL PROOF</text>

    <!-- 100% uncropped 3:2 photograph -->
    ${photoLayer}
    <rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="4" fill="none" stroke="${C.PAPER}" stroke-opacity="0.22" stroke-width="1.5" />

    <!-- Bold 2-line Hook Headline cleanly BELOW the photo (zero photo overlap!) -->
    <text x="460" y="${line2 ? 662 : 694}" text-anchor="middle"
      font-family="Inter, DejaVu Sans, sans-serif" font-size="${headlineSize}" font-weight="900" letter-spacing="-0.5"
      fill="${C.PAPER}">${C.escapeHtml(line1)}</text>

    ${line2 ? `
      <rect x="${(460 - hlWidth / 2).toFixed(1)}" y="680" width="${hlWidth.toFixed(1)}" height="${headlineSize + 14}" fill="${accent}" rx="4" />
      <text x="460" y="${680 + headlineSize + 2}" text-anchor="middle"
        font-family="Inter, DejaVu Sans, sans-serif" font-size="${headlineSize}" font-weight="900" letter-spacing="-0.5"
        fill="#141414">${C.escapeHtml(line2)}</text>
    ` : ""}
  `;
  return "";
};
