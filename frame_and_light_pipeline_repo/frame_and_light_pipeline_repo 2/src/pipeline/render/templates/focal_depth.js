window.MOTION_TEMPLATES.focal_depth = function (svg, params, p, timeSec, frameIdx) {
  const C = window.MotionCommon;
  const eased = C.easeInOutCubic(p);
  const focusPos = C.lerp(params.focus_start ?? 0.15, params.focus_end ?? 0.85, eased);
  const maxBlur = params.max_blur_px ?? 12.0;
  const labels = params.plane_labels || ["FOREGROUND", "SUBJECT", "DISTANCE"];
  const photo = params.photo_a || "";

  const planes = [
    { z: 0.15, x: 130, y: 185, w: 235, h: 350, rot: -2.2, label: labels[0] || "NEAR" },
    { z: 0.50, x: 342, y: 140, w: 235, h: 410, rot: 0.6, label: labels[1] || "SUBJECT" },
    { z: 0.85, x: 554, y: 185, w: 235, h: 350, rot: 2.0, label: labels[2] || "FAR" },
  ];

  let defs = "";
  let cards = "";
  planes.forEach((pl, idx) => {
    const dist = Math.abs(focusPos - pl.z);
    const blur = C.clamp(dist * maxBlur * 1.4, 0, maxBlur);
    const sharp = dist < 0.18;
    const fid = `voxPlaneBlur${idx}`;
    const cid = `voxPlaneClip${idx}`;
    defs += `<filter id="${fid}" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="${blur.toFixed(2)}" /></filter>`;
    defs += `<clipPath id="${cid}"><rect x="${pl.x + 16}" y="${pl.y + 18}" width="${pl.w - 32}" height="${pl.h - 102}" /></clipPath>`;
    const innerImg = photo
      ? `<image href="${photo}" x="${pl.x + 16}" y="${pl.y + 18}" width="${pl.w - 32}" height="${pl.h - 102}" preserveAspectRatio="xMidYMid slice" clip-path="url(#${cid})" />`
      : `<circle cx="${pl.x + pl.w / 2}" cy="${pl.y + pl.h * 0.36}" r="${sharp ? 42 : 34}" fill="${sharp ? C.ACCENT : C.SLATE}" fill-opacity="${sharp ? 0.95 : 0.4}" />`;

    cards += `
      <g filter="url(#${fid})" transform="rotate(${pl.rot} ${pl.x + pl.w / 2} ${pl.y + pl.h / 2})">
        <rect x="${pl.x + 9}" y="${pl.y + 11}" width="${pl.w}" height="${pl.h}" fill="${C.SHADOW}" />
        <rect x="${pl.x}" y="${pl.y}" width="${pl.w}" height="${pl.h}"
          fill="${sharp ? C.PAPER : C.NEWSPRINT}"
          stroke="${sharp ? C.ACCENT : C.INK}" stroke-width="${sharp ? 4 : 2.2}" />
        <rect x="${pl.x + 16}" y="${pl.y + 18}" width="${pl.w - 32}" height="${pl.h - 102}" fill="#1A1917" />
        ${innerImg}
        <rect x="${pl.x + 16}" y="${pl.y + pl.h - 68}" width="${pl.w - 32}" height="38" fill="${sharp ? C.YELLOW : C.INK}" stroke="${C.INK}" stroke-width="2" />
        <text x="${pl.x + pl.w / 2}" y="${pl.y + pl.h - 43}" text-anchor="middle"
          font-family="DejaVu Sans Mono, monospace" font-size="15" font-weight="900" fill="${sharp ? C.INK : C.PAPER}">${C.escapeHtml(pl.label)}</text>
      </g>
    `;
  });

  const sliderX = C.lerp(160, 760, focusPos);
  svg.innerHTML = `
    <defs>${defs}</defs>
    ${C.regMarks(50, 44, 820, 732)}
    <rect x="165" y="72" width="590" height="40" fill="${C.INK}" transform="translate(5 5)" />
    <rect x="165" y="72" width="590" height="40" fill="${C.YELLOW}" stroke="${C.INK}" stroke-width="2.5" />
    <text x="460" y="99" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="18" font-weight="900" letter-spacing="3" fill="${C.INK}">DEPTH LAYERS // RACK FOCUS DIAGRAM</text>
    ${cards}
    <rect x="115" y="612" width="690" height="96" fill="${C.PAPER}" stroke="${C.INK}" stroke-width="2.5" />
    <line x1="160" y1="652" x2="760" y2="652" stroke="${C.HAIRLINE}" stroke-width="4" />
    <line x1="160" y1="652" x2="${sliderX.toFixed(1)}" y2="652" stroke="${C.ACCENT}" stroke-width="5" />
    <circle cx="${sliderX.toFixed(1)}" cy="652" r="14" fill="${C.YELLOW}" stroke="${C.INK}" stroke-width="3" />
    <text x="160" y="692" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="800" fill="${C.MUTED}">0.5M NEAR</text>
    <text x="460" y="692" text-anchor="middle" font-family="DejaVu Sans Mono, monospace" font-size="17" font-weight="900" fill="${C.ACCENT}">SHARP PLANE</text>
    <text x="760" y="692" text-anchor="end" font-family="DejaVu Sans Mono, monospace" font-size="16" font-weight="800" fill="${C.MUTED}">∞ FAR</text>
  `;
  return `${params.label || "DEPTH OF FIELD"} — ${params.sublabel || "WHAT YOU CHOOSE TO FORGET"}`;
};
