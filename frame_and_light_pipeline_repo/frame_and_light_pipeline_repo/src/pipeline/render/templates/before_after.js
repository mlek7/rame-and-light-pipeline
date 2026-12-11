window.MOTION_TEMPLATES.before_after = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const title = C.escapeHtml((params.label || "VISUAL CONTRAST").toUpperCase());
  const topLabel = C.escapeHtml((params.left_label || "BEFORE // FLAT").toUpperCase());
  const botLabel = C.escapeHtml((params.right_label || "AFTER // SCULPTED").toUpperCase());
  const photoA = params.photo_a || "";
  const photoB = params.photo_b || "";

  const wig = C.wiggle(frameIdx, 15, 0.85);
  const topIn = C.easeOutExpo(C.clamp(p * 4.2 + 0.2, 0, 1));
  const botIn = C.easeOutBack(C.clamp((p - 0.30) * 3.4, 0, 1));
  const arrowDraw = C.clamp((p - 0.22) * 3.2, 0, 1);
  const kbA = C.lerp(1.0, 1.025, p);
  const kbB = C.lerp(1.0, 1.025, C.clamp((p - 0.30) / 0.70, 0, 1));

  const ax = 114, ay = 138, aw = 432, ah = 270;
  const bx = 374, by = 438, bw = 432, bh = 270;

  const imgA = photoA
    ? `<g clip-path="url(#baClipA)"><rect x="${ax}" y="${ay}" width="${aw}" height="${ah}" fill="#1A1917" />
       <image href="${photoA}" x="${ax}" y="${ay}" width="${aw}" height="${ah}" preserveAspectRatio="xMidYMid meet"
         transform="translate(${ax + aw / 2} ${ay + ah / 2}) scale(${kbA.toFixed(4)}) translate(${-(ax + aw / 2)} ${-(ay + ah / 2)})" /></g>`
    : `<rect x="${ax}" y="${ay}" width="${aw}" height="${ah}" fill="#262420" />`;

  const imgB = photoB
    ? `<g clip-path="url(#baClipB)"><rect x="${bx}" y="${by}" width="${bw}" height="${bh}" fill="#1A1917" />
       <image href="${photoB}" x="${bx}" y="${by}" width="${bw}" height="${bh}" preserveAspectRatio="xMidYMid meet"
         transform="translate(${bx + bw / 2} ${by + bh / 2}) scale(${kbB.toFixed(4)}) translate(${-(bx + bw / 2)} ${-(by + bh / 2)})" /></g>`
    : `<rect x="${bx}" y="${by}" width="${bw}" height="${bh}" fill="#262420" />`;

  svg.innerHTML = `
    <defs>
      <clipPath id="baClipA"><rect x="${ax}" y="${ay}" width="${aw}" height="${ah}" rx="2" /></clipPath>
      <clipPath id="baClipB"><rect x="${bx}" y="${by}" width="${bw}" height="${bh}" rx="2" /></clipPath>
    </defs>
    ${C.regMarks(50, 44, 820, 732)}

    <!-- Vintage editorial comparison grid backdrop -->
    ${C.mapBackdrop(64, 108, 792, 650, C.clamp(p * 1.6, 0, 1))}

    <!-- Top Vox editorial headline tape strip -->
    <rect x="138" y="56" width="644" height="40" fill="${C.INK}" transform="translate(5 5)" />
    <rect x="138" y="56" width="644" height="40" fill="${C.YELLOW}" stroke="${C.INK}" stroke-width="2.5" />
    <text x="460" y="83" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="18" font-weight="900" letter-spacing="3" fill="${C.INK}">${title}</text>

    <!-- BEFORE / MISTAKE CUTOUT CARD (top-left, newsprint mount, tilted -1.8deg) -->
    <g transform="translate(${C.lerp(-44, 0, topIn).toFixed(1)}, 0) rotate(${(-1.8 + wig * 0.14).toFixed(2)} 330 285)">
      <rect x="100" y="122" width="460" height="332" rx="3" fill="${C.SHADOW}" transform="translate(9 11)" />
      <rect x="100" y="122" width="460" height="332" rx="3" fill="${C.NEWSPRINT}" stroke="${C.INK}" stroke-width="2.5" />
      ${C.maskingTape(330, 122, 114, 24, -4)}
      ${imgA}
      <rect x="${ax}" y="${ay}" width="${aw}" height="${ah}" fill="none" stroke="${C.INK}" stroke-width="2" />
      <rect x="114" y="416" width="${Math.min(432, topLabel.length * 12 + 34)}" height="28" fill="${C.INK}" />
      <text x="130" y="435" font-family="DejaVu Sans Mono, monospace" font-size="14" font-weight="900" fill="${C.PAPER}">${topLabel}</text>
    </g>

    <!-- Hand-drawn curved crimson cause-and-effect arrow from A -> B -->
    <g opacity="${C.clamp(arrowDraw * 2.5, 0, 1).toFixed(2)}">
      ${C.calloutArrow(592, 236, 738, 260, 692, 412, arrowDraw, C.ACCENT)}
      <circle cx="696" cy="244" r="32" fill="${C.ACCENT}" stroke="${C.INK}" stroke-width="2.5" />
      <text x="696" y="252" text-anchor="middle" font-family="Inter, DejaVu Sans, sans-serif" font-size="22" font-weight="900" fill="${C.PAPER}">VS</text>
    </g>

    <!-- AFTER / FIX CUTOUT CARD (bottom-right, crisp cream paper + yellow marker border, tilted +1.5deg) -->
    <g opacity="${C.clamp(botIn * 1.6, 0, 1).toFixed(2)}" transform="translate(${C.lerp(44, 0, botIn).toFixed(1)}, 0) rotate(${(1.5 - wig * 0.14).toFixed(2)} 590 585)">
      <rect x="360" y="422" width="460" height="332" rx="3" fill="${C.SHADOW}" transform="translate(9 11)" />
      <rect x="360" y="422" width="460" height="332" rx="3" fill="${C.PAPER}" stroke="${C.INK}" stroke-width="3" />
      ${imgB}
      <rect x="${bx}" y="${by}" width="${bw}" height="${bh}" fill="none" stroke="${C.INK}" stroke-width="2.2" />
      <rect x="374" y="716" width="${Math.min(432, botLabel.length * 12 + 34)}" height="28" fill="${C.YELLOW}" stroke="${C.INK}" stroke-width="2" />
      <text x="390" y="735" font-family="DejaVu Sans Mono, monospace" font-size="14" font-weight="900" fill="${C.INK}">${botLabel}</text>
    </g>

    <!-- Red map push-pins anchoring both cards -->
    ${C.pushPin(126, 134, C.clamp(p * 3.5, 0, 1), C.SLATE)}
    ${C.pushPin(794, 434, C.clamp((p - 0.32) * 3.8, 0, 1), C.ACCENT)}
  `;
  return `${params.label || "VISUAL CONTRAST"} — ${params.sublabel || "SEE THE DIFFERENCE"}`;
};
