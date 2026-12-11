window.MOTION_TEMPLATES.stat_punch = function (svg, params, p) {
  const C = window.MotionCommon;
  const stat = (params.big_stat || "3 SECONDS").toUpperCase();
  const kicker = C.escapeHtml((params.badge || "THE DIFFERENCE").toUpperCase());
  const note = C.escapeHtml((params.caption_note || params.sublabel || "LIGHT BEATS EXPENSIVE GEAR").toUpperCase());
  const photo = params.photo_a || "";

  const odoP = C.clamp((p - 0.08) * 3.0, 0, 1);
  const hlSwipe = C.clamp((p - 0.16) * 3.0, 0, 1);
  const kbScale = C.lerp(1.01, 1.09, p);

  const px = 44, py = 46, pw = 832, ph = 472;
  const statSize = stat.length > 15 ? 48 : stat.length > 10 ? 60 : stat.length > 7 ? 72 : 84;
  const noteSize = note.length > 38 ? 18 : 21;
  const hlW = Math.min(760, Math.max(260, stat.length * (statSize * 0.62) + 52));
  const kickerW = Math.min(440, kicker.length * 14 + 44);

  svg.innerHTML = `
    <defs>
      <clipPath id="statPhotoClip"><rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="12" /></clipPath>
    </defs>

    <rect x="${px + 8}" y="${py + 14}" width="${pw}" height="${ph}" rx="12" fill="rgba(0,0,0,0.55)" />
    ${C.coverPhoto(photo, "statPhotoClip", px, py, pw, ph, kbScale)}
    <rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="12" fill="none" stroke="rgba(245,243,236,0.28)" stroke-width="2" />

    <rect x="${px + 24}" y="${py + 24}" width="${kickerW}" height="34" rx="4" fill="${C.ACCENT}" />
    <text x="${px + 44}" y="${py + 46}" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="900" letter-spacing="2.2" fill="${C.CREAM}">${kicker}</text>

    <!-- High-Contrast Darkroom Takeaway Stat Card -->
    <rect x="64" y="544" width="792" height="222" rx="12" fill="rgba(18,18,17,0.92)" stroke="rgba(245,243,236,0.24)" stroke-width="2" />
    ${C.highlighterPill(460 - hlW / 2, 574, hlW, statSize + 18, hlSwipe, C.YELLOW)}
    ${C.odometerStat(stat, 460, 574 + statSize + 4, statSize, odoP, C.INK, "statOdoClip")}
    <text x="460" y="732" text-anchor="middle"
      font-family="DejaVu Sans Mono, monospace" font-size="${noteSize}" font-weight="900" letter-spacing="1.4" fill="${C.CREAM}">${note}</text>
  `;
  return `${params.badge || "KEY TAKEAWAY"}`;
};
