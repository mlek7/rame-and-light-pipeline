window.MOTION_TEMPLATES.before_after = function (svg, params, p) {
  const C = window.MotionCommon;
  const title = C.escapeHtml((params.label || "VISUAL CONTRAST").toUpperCase());
  const leftLabel = C.escapeHtml((params.left_label || "BEFORE").toUpperCase());
  const rightLabel = C.escapeHtml((params.right_label || "AFTER").toUpperCase());
  const photoA = params.photo_a || "";
  const photoB = params.photo_b || "";

  const px = 44, py = 92, pw = 832, ph = 640;
  const wipeT = C.easeInOutCubic(C.clamp((p - 0.14) / 0.68, 0, 1));
  const splitX = C.lerp(px + pw * 0.18, px + pw * 0.84, wipeT);
  const kb = C.lerp(1.01, 1.07, p);

  const lW = Math.min(340, leftLabel.length * 13 + 38);
  const rW = Math.min(340, rightLabel.length * 13 + 38);

  svg.innerHTML = `
    <defs>
      <clipPath id="baFullClip"><rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="12" /></clipPath>
      <clipPath id="baRightClip"><rect x="${px}" y="${py}" width="${Math.max(0, splitX - px).toFixed(1)}" height="${ph}" /></clipPath>
    </defs>

    <text x="460" y="64" text-anchor="middle"
      font-family="DejaVu Sans Mono, monospace" font-size="20" font-weight="900" letter-spacing="3.2" fill="${C.YELLOW}">${title}</text>

    <rect x="${px + 8}" y="${py + 14}" width="${pw}" height="${ph}" rx="12" fill="rgba(0,0,0,0.55)" />

    <g clip-path="url(#baFullClip)">
      ${C.coverPhoto(photoA, "baFullClip", px, py, pw, ph, kb)}
      <g clip-path="url(#baRightClip)">
        ${C.coverPhoto(photoB || photoA, "baFullClip", px, py, pw, ph, kb)}
      </g>

      <line x1="${splitX.toFixed(1)}" y1="${py}" x2="${splitX.toFixed(1)}" y2="${py + ph}" stroke="${C.YELLOW}" stroke-width="5" />
      <circle cx="${splitX.toFixed(1)}" cy="${py + ph / 2}" r="26" fill="${C.YELLOW}" stroke="${C.INK}" stroke-width="3" />
      <text x="${splitX.toFixed(1)}" y="${py + ph / 2 + 7}" text-anchor="middle"
        font-family="Inter, sans-serif" font-size="20" font-weight="900" fill="${C.INK}">⇄</text>

      <rect x="${px + 20}" y="${py + ph - 58}" width="${rW}" height="38" rx="4" fill="${C.YELLOW}" />
      <text x="${px + 38}" y="${py + ph - 33}" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="900" fill="${C.INK}">${rightLabel}</text>

      <rect x="${px + pw - lW - 20}" y="${py + 20}" width="${lW}" height="38" rx="4" fill="rgba(20,20,19,0.88)" stroke="rgba(245,243,236,0.35)" stroke-width="1.5" />
      <text x="${px + pw - lW - 2}" y="${py + 45}" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="900" fill="${C.CREAM}">${leftLabel}</text>
    </g>

    <rect x="${px}" y="${py}" width="${pw}" height="${ph}" rx="12" fill="none" stroke="rgba(245,243,236,0.3)" stroke-width="2" />
  `;
  return `${params.label || "VISUAL CONTRAST"}`;
};
