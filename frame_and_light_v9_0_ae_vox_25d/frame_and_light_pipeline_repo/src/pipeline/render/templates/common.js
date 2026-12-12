window.MOTION_TEMPLATES = window.MOTION_TEMPLATES || {};

window.MotionCommon = {
  // Cinematic After Effects Vox 2.5D Palette (modeled on reference Short 30qXDNYWzzs)
  BG: "#0E0C0A",
  CRIMSON: "#C41E2B",
  CRIMSON_DEEP: "#A81622",
  CRIMSON_BRIGHT: "#DF2635",
  PARCHMENT: "#F2E8D5",
  GOLD: "#F0C97A",
  INK: "#12100E",
  MUTED: "#B8AE9E",
  WHITE: "#FFFFFF",
  ACCENT: "#C41E2B",
  SERIF: "Liberation Serif, DejaVu Serif, Georgia, serif",
  SANS: "Inter Display, Inter, DejaVu Sans, Liberation Sans, sans-serif",
  MONO: "DejaVu Sans Mono, Liberation Mono, monospace",

  clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v));
  },
  lerp(a, b, t) {
    return a + (b - a) * t;
  },
  easeOutExpo(t) {
    t = Math.max(0, Math.min(1, t));
    return t === 1 ? 1 : 1 - Math.pow(2, -10 * t);
  },
  easeOutCubic(t) {
    t = Math.max(0, Math.min(1, t));
    return 1 - Math.pow(1 - t, 3);
  },
  easeInOutCubic(t) {
    t = Math.max(0, Math.min(1, t));
    return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  },
  escapeHtml(str) {
    return String(str || "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;");
  },

  cinemaDefs() {
    return `
      <radialGradient id="aeWarmSunbeam" cx="50%" cy="22%" r="65%">
        <stop offset="0%" stop-color="#F6DFB0" stop-opacity="0.18" />
        <stop offset="55%" stop-color="#D49B54" stop-opacity="0.06" />
        <stop offset="100%" stop-color="#0E0B08" stop-opacity="0.0" />
      </radialGradient>
    `;
  },

  // Update persistent HTML <img> layer cleanly without re-decoding PNGs on every frame!
  setMediaLayer(id, stateKey, url, transformCss, clipCss = "", opacity = 1, filterCss = "") {
    const el = document.getElementById(id);
    if (!el) return;
    if (!url) {
      el.style.display = "none";
      return;
    }
    if (window.MOTION_STATE[stateKey] !== url) {
      el.src = url;
      window.MOTION_STATE[stateKey] = url;
    }
    el.style.display = "block";
    el.style.transform = transformCss;
    el.style.clipPath = clipCss || "none";
    el.style.opacity = String(opacity);
    el.style.filter = filterCss || "none";
  },

  splitDisplayLines(text, maxLines = 3) {
    const clean = String(text || "").trim().toUpperCase().replace(/\s+/g, " ");
    if (!clean) return [];
    const words = clean.split(" ");
    if (words.length <= 1) return [clean];
    if (words.length === 2) return [words[0], words[1]];
    if (words.length === 3) return [words[0], words[1], words[2]];

    const lines = [];
    const targetPerLine = Math.ceil(words.length / maxLines);
    for (let i = 0; i < words.length; i += targetPerLine) {
      lines.push(words.slice(i, i + targetPerLine).join(" "));
    }
    return lines.slice(0, maxLines);
  },

  // Signature After Effects Vox Stacked Typography (Alternating Tall Italic Serif + Heavy Sans in Crimson Red!)
  // Rendered into Z-Layer 9 (#hero-text-svg), strictly BELOW Z-Layer 14 (#fg-img-a) so subject passes in front!
  heroStackedTypography(headline, p, opts = {}) {
    const lines = Array.isArray(headline) ? headline : this.splitDisplayLines(headline, opts.maxLines || 3);
    if (!lines.length) return "";

    const isLightBg = opts.luminanceMode === "light";
    const hasCutout = Boolean(opts.hasCutout);
    // Cleanly clear top HUD rail (y=256..304) AND let bottom line sit just behind subject's head/shoulders!
    const startY = opts.startY ?? (lines.length === 2 ? 560 : 485);
    const maxLen = Math.max(...lines.map((l) => l.length));

    const baseSize = opts.fontSize || (
      maxLen <= 5 ? 192 :
      maxLen <= 8 ? 156 :
      maxLen <= 11 ? 128 :
      maxLen <= 15 ? 104 : 84
    );
    const lineStep = Math.round(baseSize * (lines.length >= 3 ? 0.94 : 1.04));

    const midScale = this.lerp(1.0, 1.042, p);
    const midY = this.lerp(10, -8, p);

    let rowsSvg = "";
    lines.forEach((rawLine, i) => {
      const line = this.escapeHtml(rawLine);
      const isSerifItalic = i % 2 === 0;
      const delay = i * 0.085;
      const t = this.easeOutExpo(this.clamp((p - delay) * 3.4 + 0.14, 0, 1));
      const slideY = this.lerp(50, 0, t);
      const op = this.clamp(t * 1.25, 0, isLightBg ? 0.93 : 0.96);

      const y = startY + i * lineStep;
      const lineFit = Math.min(1.06, Math.max(0.76, (930 / Math.max(1, rawLine.length * baseSize * 0.64))));
      const fs = Math.round(baseSize * Math.min(1.0, lineFit));

      const fill = isLightBg
        ? (isSerifItalic ? "#B61724" : "#C71E2C")
        : (opts.invertMiddle && i === 1 ? this.PARCHMENT : (isSerifItalic ? "#E22836" : "#F3E8D4"));

      const clipId = `heroLineClip_${i}_${Math.round(startY)}`;
      const yStretch = isSerifItalic ? 1.18 : 1.0;
      // Slightly wider tracking on the last line when behind a centered head so letters flank cleanly on both sides
      const track = (hasCutout && i === lines.length - 1 && rawLine.length <= 6)
        ? "0.08em"
        : (isSerifItalic ? "-0.02em" : "-0.04em");

      const shadowDrop = isLightBg
        ? ""
        : `<text x="0" y="6" text-anchor="middle"
             font-family="${isSerifItalic ? this.SERIF : this.SANS}"
             font-style="${isSerifItalic ? "italic" : "normal"}"
             font-weight="${isSerifItalic ? "700" : "900"}"
             font-size="${fs}" letter-spacing="${track}"
             fill="#080605" fill-opacity="0.52">${line}</text>`;

      rowsSvg += `
        <clipPath id="${clipId}">
          <rect x="40" y="${y - fs * 1.16}" width="1000" height="${fs * 1.44}" />
        </clipPath>
        <g clip-path="url(#${clipId})" opacity="${op.toFixed(3)}">
          <g transform="translate(540, ${(y + slideY).toFixed(1)}) scale(1, ${yStretch})">
            ${shadowDrop}
            <text x="0" y="0" text-anchor="middle"
              font-family="${isSerifItalic ? this.SERIF : this.SANS}"
              font-style="${isSerifItalic ? "italic" : "normal"}"
              font-weight="${isSerifItalic ? "700" : "900"}"
              font-size="${fs}" letter-spacing="${track}"
              fill="${fill}">${line}</text>
          </g>
        </g>
      `;
    });

    // Refined kicker cleanly BELOW top HUD rail (y = 336) with zero collision!
    let kickerSvg = "";
    if (opts.kicker) {
      const kt = this.easeOutExpo(this.clamp(p * 4.2 + 0.2, 0, 1));
      const ky = 342;
      const kickerText = this.escapeHtml(String(opts.kicker).toUpperCase());
      kickerSvg = `
        <g opacity="${(kt * 0.92).toFixed(3)}" transform="translate(0, ${this.lerp(14, 0, kt).toFixed(1)})">
          <text x="540" y="${ky}" text-anchor="middle"
            font-family="${this.MONO}" font-size="18" font-weight="800" letter-spacing="5"
            fill="${isLightBg ? "#1B1612" : this.PARCHMENT}">${kickerText}</text>
          <line x1="420" y1="${ky + 12}" x2="660" y2="${ky + 12}" stroke="${this.CRIMSON_BRIGHT}" stroke-width="2" opacity="0.82" />
        </g>
      `;
    }

    return `
      <g transform="translate(540, 720) scale(${midScale.toFixed(4)}) translate(-540, ${(midY - 720).toFixed(1)})">
        ${kickerSvg}
        <g ${isLightBg ? 'style="mix-blend-mode:multiply"' : ""}>
          ${rowsSvg}
        </g>
      </g>
    `;
  },

  // Fast 2.5D After Effects Scene Compositor (persistent HTML <img> layers + sandwiched SVG typography!)
  render25DScene({
    params,
    p,
    sceneIndex = 0,
    headline = "",
    kicker = "",
    subnote = "",
    overlaySvg = "",
    textOpts = {},
    darkMood = false,
  }) {
    const photoBg = params.photo_a || "";
    const photoFg = params.photo_a_fg || "";
    const hasCutout = Boolean(photoFg);
    const lumMode = params.luminance_mode || "dark";

    const dir = sceneIndex % 2 === 0 ? 1 : -1;
    const bgScale = this.lerp(1.04, 1.095, p);
    const bgX = dir * this.lerp(-14, 14, p);
    const bgY = this.lerp(8, -10, p);

    const fgScale = this.lerp(1.04, 1.145, p);
    const fgX = dir * this.lerp(10, -16, p);
    const fgY = this.lerp(18, -12, p);

    // Drive persistent HTML <img> layers (zero re-decoding per frame!)
    this.setMediaLayer(
      "bg-img-b",
      "activeBgB",
      "",
      "none"
    );
    this.setMediaLayer(
      "bg-img-a",
      "activeBgA",
      photoBg,
      `translate3d(${bgX.toFixed(2)}px, ${bgY.toFixed(2)}px, 0) scale(${bgScale.toFixed(4)})`,
      "",
      1,
      darkMood ? "brightness(0.76) contrast(1.08)" : ""
    );
    this.setMediaLayer(
      "fg-img-a",
      "activeFgA",
      photoFg,
      `translate3d(${fgX.toFixed(2)}px, ${fgY.toFixed(2)}px, 0) scale(${fgScale.toFixed(4)})`,
      "",
      1,
      darkMood ? "brightness(0.84) contrast(1.06)" : ""
    );

    const scrimEl = document.getElementById("top-scrim");
    if (scrimEl) scrimEl.style.opacity = lumMode === "light" ? "0.24" : "0.62";

    // Write giant typography into Z-Layer 9 (#hero-text-svg), strictly BEHIND #fg-img-a (Z-Layer 14)!
    const heroSvg = document.getElementById("hero-text-svg");
    if (heroSvg) {
      heroSvg.innerHTML = headline
        ? this.heroStackedTypography(headline, p, {
            luminanceMode: lumMode,
            hasCutout,
            kicker,
            ...textOpts,
          })
        : "";
    }

    // Refined editorial takeaway bar in Z-Layer 18 (#scene-svg) neatly above captions
    let subnoteSvg = "";
    if (subnote) {
      const st = this.easeOutExpo(this.clamp((p - 0.16) * 3.2, 0, 1));
      const cleanSub = this.escapeHtml(String(subnote).toUpperCase());
      const barW = Math.min(820, Math.max(260, cleanSub.length * 14 + 44));
      subnoteSvg = `
        <g opacity="${(st * 0.94).toFixed(3)}" transform="translate(0, ${this.lerp(18, 0, st).toFixed(1)})">
          <rect x="${(540 - barW / 2).toFixed(1)}" y="1142" width="${barW.toFixed(1)}" height="42" rx="2"
            fill="rgba(14, 11, 8, 0.80)" stroke="rgba(224, 41, 56, 0.78)" stroke-width="1.5" />
          <text x="540" y="1169" text-anchor="middle"
            font-family="${this.MONO}" font-size="18" font-weight="800" letter-spacing="2.4"
            fill="${this.PARCHMENT}">${cleanSub}</text>
        </g>
      `;
    }

    return `
      <defs>${this.cinemaDefs()}</defs>
      <rect x="0" y="0" width="1080" height="1920" fill="url(#aeWarmSunbeam)" />
      ${overlaySvg}
      ${subnoteSvg}
    `;
  },

  // Fast full-bleed sliding wipe comparison for before_after & shutter_curtain using persistent #bg-img-a & #bg-img-b!
  renderWipeScene({ params, p, splitX, title, leftBadge, rightBadge }) {
    const photoA = params.photo_a || "";
    const photoB = params.photo_b || photoA;
    const scaleA = this.lerp(1.04, 1.095, p);
    const scaleB = this.lerp(1.04, 1.105, p);
    const rightPct = ((1080 - splitX) / 1080) * 100;

    this.setMediaLayer("fg-img-a", "activeFgA", "", "none");
    this.setMediaLayer(
      "bg-img-b",
      "activeBgB",
      photoB,
      `scale(${scaleB.toFixed(4)})`,
      "",
      1,
      ""
    );
    this.setMediaLayer(
      "bg-img-a",
      "activeBgA",
      photoA,
      `scale(${scaleA.toFixed(4)})`,
      `inset(0 ${rightPct.toFixed(2)}% 0 0)`,
      1,
      "brightness(0.84) saturate(0.75)"
    );

    const scrimEl = document.getElementById("top-scrim");
    if (scrimEl) scrimEl.style.opacity = "0.52";

    const heroSvg = document.getElementById("hero-text-svg");
    if (heroSvg) {
      const cleanWords = String(title || "").trim().split(/\s+/);
      const compactLines = cleanWords.length === 3
        ? [cleanWords[0], `${cleanWords[1]} ${cleanWords[2]}`]
        : this.splitDisplayLines(title, 2);
      heroSvg.innerHTML = this.heroStackedTypography(compactLines, p, {
        luminanceMode: "dark",
        maxLines: 2,
        startY: 430,
        fontSize: 104,
        invertMiddle: true,
      });
    }

    const labelOp = this.easeOutExpo(this.clamp(p * 3.5 + 0.2, 0, 1));
    const lEsc = this.escapeHtml(leftBadge);
    const rEsc = this.escapeHtml(rightBadge);
    const lw = Math.min(390, lEsc.length * 13 + 38);
    const rw = Math.min(390, rEsc.length * 13 + 38);

    return `
      <line x1="${splitX.toFixed(1)}" y1="240" x2="${splitX.toFixed(1)}" y2="1600"
        stroke="${this.PARCHMENT}" stroke-width="3" opacity="0.92" />
      <line x1="${splitX.toFixed(1)}" y1="240" x2="${splitX.toFixed(1)}" y2="1600"
        stroke="${this.CRIMSON_BRIGHT}" stroke-width="10" opacity="0.24" />
      <g transform="translate(${splitX.toFixed(1)}, 890)">
        <circle cx="0" cy="0" r="28" fill="rgba(14,11,8,0.88)" stroke="${this.CRIMSON_BRIGHT}" stroke-width="3" />
        <path d="M -11 0 L -4 -7 M -11 0 L -4 7 M 11 0 L 4 -7 M 11 0 L 4 7"
          fill="none" stroke="${this.PARCHMENT}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" />
      </g>
      <g opacity="${labelOp.toFixed(2)}">
        <rect x="86" y="1130" width="${lw}" height="40" rx="2"
          fill="rgba(14,11,8,0.84)" stroke="rgba(242,232,213,0.45)" stroke-width="1.5" />
        <text x="106" y="1156" font-family="${this.MONO}" font-size="17" font-weight="800" letter-spacing="2" fill="${this.PARCHMENT}">${lEsc}</text>

        <rect x="${(994 - rw).toFixed(1)}" y="1130" width="${rw}" height="40" rx="2"
          fill="${this.CRIMSON}" stroke="rgba(242,232,213,0.65)" stroke-width="1.5" />
        <text x="974" y="1156" text-anchor="end" font-family="${this.MONO}" font-size="17" font-weight="800" letter-spacing="2" fill="#FFFFFF">${rEsc}</text>
      </g>
    `;
  },
};
