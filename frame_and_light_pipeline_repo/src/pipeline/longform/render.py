"""High-retention 16:9 (1920x1080) chunked sub-pixel documentary renderer + high-CTR 1280x720 thumbnail engine."""

from __future__ import annotations

import logging
import math
import shutil
import subprocess
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

from pipeline.config import VIDEO_SPEC
from pipeline.longform.models import LongFormChapter, LongFormScript, LongFormTopic, VisualBeat
from pipeline.render.engine import _launch_browser
from pipeline.state.models import WordTiming

logger = logging.getLogger(__name__)

PLATE_HTML_PATH = Path(__file__).resolve().parent / "plate.html"
MAX_BEAT_SEC = 9.0
MIN_BEAT_SEC = 3.2
FALLBACK_PHOTOS = [
    "vintage_camera_dial.jpg",
    "rain_frozen_glass.jpg",
    "night_amber_trails.jpg",
    "freeze_heartbeat.jpg",
    "feel_the_rush.jpg",
]
XFADE_TRANSITIONS = [
    "fade",
    "smoothleft",
    "dissolve",
    "wipeleft",
    "fadeblack",
]


def is_valid_image_file(path: Path) -> bool:
    """Verify an archival image exists, is non-trivial, and has valid JPEG/PNG/WebP magic bytes."""
    if not path.exists() or not path.is_file():
        return False
    try:
        if path.stat().st_size < 4096:
            return False
        head = path.read_bytes()[:12]
    except OSError:
        return False
    return (
        head.startswith(b"\xff\xd8\xff")
        or head.startswith(b"\x89PNG\r\n\x1a\n")
        or (head[:4] == b"RIFF" and head[8:12] == b"WEBP")
    )


def resolve_beat_image_uri(
    beat: VisualBeat,
    chapter: LongFormChapter,
    flat_index: int,
    assets_dir: Path,
    *,
    allow_generic_fallback: bool = False,
) -> tuple[str, str]:
    """Return (file:// URI, attribution) ONLY from verified beat/chapter visuals; never silently swap unrelated stock."""
    for img_obj in (beat.image, chapter.image):
        if img_obj and img_obj.local_path:
            cand = Path(img_obj.local_path).resolve()
            if is_valid_image_file(cand):
                return cand.as_uri(), img_obj.attribution

    if not allow_generic_fallback:
        raise RuntimeError(
            f"Missing script-matched visual asset for Ch.{chapter.chapter_num} ({beat.beat_style}: {beat.headline!r}). "
            "Silent fallback to unrelated bundled photos is disabled in V8.1."
        )

    photos_dir = (assets_dir / "photos").resolve()
    fallback_name = FALLBACK_PHOTOS[flat_index % len(FALLBACK_PHOTOS)]
    fallback_path = photos_dir / fallback_name
    if fallback_path.exists():
        return fallback_path.as_uri(), "OFFLINE PLACEHOLDER (DO NOT PUBLISH)"
    return "", "MISSING ASSET"


def _snap_to_sentence_boundary(
    target_sec: float,
    min_sec: float,
    max_sec: float,
    words: list[WordTiming],
    voice_offset_sec: float,
) -> float:
    """Snap a visual cut cleanly to the nearest spoken punctuation boundary within [min_sec, max_sec]."""
    best_t = target_sec
    best_dist = float("inf")
    for idx, w in enumerate(words):
        if not w.word.endswith((".", "!", "?", ";", ":")):
            continue
        if idx + 1 < len(words):
            cand = words[idx + 1].start_sec + voice_offset_sec - 0.12
        else:
            cand = w.end_sec + voice_offset_sec + 0.05
        if min_sec <= cand <= max_sec:
            dist = abs(cand - target_sec)
            if dist < best_dist:
                best_dist = dist
                best_t = cand
    return round(best_t, 3)


def _auto_subdivide_long_beats(
    chapter: LongFormChapter,
    words: list[WordTiming],
    voice_offset_sec: float,
) -> None:
    """Ensure no visual beat stays frozen longer than MAX_BEAT_SEC by inserting a detail_zoom companion beat."""
    refined: list[VisualBeat] = []
    for beat in chapter.beats:
        dur = beat.end_sec - beat.start_sec
        if dur <= MAX_BEAT_SEC + 1.5 or dur < MIN_BEAT_SEC * 2.0:
            refined.append(beat)
            continue

        pieces = max(2, int(math.ceil(dur / MAX_BEAT_SEC)))
        step = dur / pieces
        cursor = beat.start_sec
        for part_idx in range(pieces):
            if part_idx == pieces - 1:
                part_end = beat.end_sec
            else:
                ideal = beat.start_sec + step * (part_idx + 1)
                lo = max(cursor + MIN_BEAT_SEC, ideal - 2.2)
                hi = min(beat.end_sec - MIN_BEAT_SEC, ideal + 2.2)
                part_end = (
                    _snap_to_sentence_boundary(ideal, lo, hi, words, voice_offset_sec)
                    if lo < hi
                    else round(ideal, 3)
                )

            if part_idx == 0:
                refined.append(
                    beat.model_copy(
                        update={"start_sec": round(cursor, 3), "end_sec": round(part_end, 3)}
                    )
                )
            else:
                refined.append(
                    beat.model_copy(
                        update={
                            "beat_style": "detail_zoom" if part_idx % 2 == 1 else "full_bleed_cinematic",
                            "callout_label": f"DETAIL // {beat.callout_label or chapter.year_badge}"[:28],
                            "start_sec": round(cursor, 3),
                            "end_sec": round(part_end, 3),
                        }
                    )
                )
            cursor = part_end
    chapter.beats = refined


def align_chapters_to_words(
    chapters: list[LongFormChapter],
    words: list[WordTiming],
    voice_offset_sec: float,
    total_duration_sec: float,
) -> list[LongFormChapter]:
    """Compute exact contiguous [start_sec, end_sec] per chapter AND sentence-snapped <=9s visual beats."""
    if not chapters:
        raise ValueError("Cannot align empty chapter list.")

    expected_counts = [max(1, len(ch.narration.split())) for ch in chapters]
    total_expected = sum(expected_counts) or 1
    total_actual = len(words)

    raw_starts: list[float] = [0.0]
    if total_actual >= len(chapters):
        cursor = 0
        for idx, exp in enumerate(expected_counts[:-1]):
            step = max(1, int(round((exp / total_expected) * total_actual)))
            cursor = min(total_actual - (len(chapters) - 1 - idx), cursor + step)
            st = max(raw_starts[-1] + 6.0, words[cursor].start_sec + voice_offset_sec - 0.15)
            raw_starts.append(round(st, 3))
    else:
        acc = 0.0
        for exp in expected_counts[:-1]:
            acc += (exp / total_expected) * total_duration_sec
            raw_starts.append(round(max(raw_starts[-1] + 6.0, acc), 3))

    n = len(chapters)
    for idx in range(n - 1, 0, -1):
        max_allowed = total_duration_sec - (n - idx) * 6.0
        if raw_starts[idx] > max_allowed:
            raw_starts[idx] = round(max(6.0 * idx, max_allowed), 3)

    for idx, ch in enumerate(chapters):
        ch.start_sec = 0.0 if idx == 0 else raw_starts[idx]
        ch.end_sec = round(total_duration_sec if idx == n - 1 else raw_starts[idx + 1], 3)

        if not ch.beats:
            ch.beats = [
                VisualBeat(
                    beat_style=ch.layout,
                    headline=ch.heading,
                    callout_label=ch.callout_label,
                    photo_query=ch.wikimedia_query,
                    image=ch.image,
                )
            ]

        ch_dur = max(4.0, ch.end_sec - ch.start_sec)
        nb = len(ch.beats)
        if idx == 0 and nb >= 3:
            # Cold-open beat 1 hits fast (~18% of Ch.1, typically 5-7s) for instant visual proof
            rem = (1.0 - 0.18) / (nb - 1)
            weights = [0.18] + [rem] * (nb - 1)
        else:
            weights = [1.0 / nb] * nb

        b_cursor = ch.start_sec
        cum_weight = 0.0
        for b_idx, beat in enumerate(ch.beats):
            beat.start_sec = round(b_cursor, 3)
            if b_idx == nb - 1:
                beat.end_sec = ch.end_sec
            else:
                cum_weight += weights[b_idx]
                ideal = ch.start_sec + ch_dur * cum_weight
                lo = max(b_cursor + MIN_BEAT_SEC, ideal - 2.0)
                hi = min(ch.end_sec - (nb - 1 - b_idx) * MIN_BEAT_SEC, ideal + 2.0)
                snapped = (
                    _snap_to_sentence_boundary(ideal, lo, hi, words, voice_offset_sec)
                    if lo < hi
                    else round(ideal, 3)
                )
                beat.end_sec = snapped
                b_cursor = snapped

        _auto_subdivide_long_beats(ch, words, voice_offset_sec)

    return chapters


def flatten_beats(chapters: list[LongFormChapter]) -> list[tuple[LongFormChapter, VisualBeat]]:
    items: list[tuple[LongFormChapter, VisualBeat]] = []
    for ch in chapters:
        if ch.beats:
            for b in ch.beats:
                items.append((ch, b))
        else:
            items.append(
                (
                    ch,
                    VisualBeat(
                        beat_style=ch.layout,
                        headline=ch.heading,
                        callout_label=ch.callout_label,
                        photo_query=ch.wikimedia_query,
                        image=ch.image,
                        start_sec=ch.start_sec,
                        end_sec=ch.end_sec,
                    ),
                )
            )
    return items


def format_timestamp_mmss(seconds: float) -> str:
    whole = max(0, int(round(seconds)))
    hrs, rem = divmod(whole, 3600)
    mins, secs = divmod(rem, 60)
    if hrs > 0:
        return f"{hrs}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def format_youtube_chapters(chapters: list[LongFormChapter]) -> str:
    lines: list[str] = []
    for idx, ch in enumerate(chapters):
        ts = "00:00" if idx == 0 else format_timestamp_mmss(ch.start_sec)
        lines.append(f"{ts} {ch.heading}")
    return "\n".join(lines)


def _ass_time(seconds: float) -> str:
    s = max(0.0, seconds)
    hrs = int(s // 3600)
    mins = int((s % 3600) // 60)
    secs = int(s % 60)
    cs = int(round((s - math.floor(s)) * 100))
    if cs >= 100:
        cs = 99
    return f"{hrs}:{mins:02d}:{secs:02d}.{cs:02d}"


def _ass_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("{", "\\{").replace("}", "\\}")


def build_ass_subtitles(
    words: list[WordTiming],
    output_ass: Path,
    voice_offset_sec: float = 0.40,
    max_words_per_line: int = 7,
    max_chars_per_line: int = 42,
) -> Path:
    """Generate Vox-style burned-in .ass subtitles (bold white, heavy black outline, <=42 chars/line, vermillion active highlight)."""
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: DocSub,Inter,56,&H00FFFFFF,&H00395DD9,&H00000000,&H96000000,-1,0,0,0,100,100,0.3,0,1,4,2,2,80,80,54,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    phrases: list[list[WordTiming]] = []
    buf: list[WordTiming] = []
    buf_chars = 0
    for w in words:
        w_len = len(w.word) + (1 if buf else 0)
        if buf and (len(buf) >= max_words_per_line or buf_chars + w_len > max_chars_per_line):
            phrases.append(buf)
            buf = []
            buf_chars = 0
        buf.append(w)
        buf_chars += len(w.word) + 1
        if w.word.endswith((".", "!", "?", ";", ":")) and len(buf) >= 3:
            phrases.append(buf)
            buf = []
            buf_chars = 0
    if buf:
        phrases.append(buf)

    events: list[str] = []
    for phrase in phrases:
        for active_idx, active_w in enumerate(phrase):
            t_start = active_w.start_sec + voice_offset_sec
            if active_idx + 1 < len(phrase):
                t_end = max(t_start + 0.05, phrase[active_idx + 1].start_sec + voice_offset_sec)
            else:
                t_end = max(t_start + 0.12, active_w.end_sec + voice_offset_sec + 0.08)

            styled_parts: list[str] = []
            for idx, w in enumerate(phrase):
                token = _ass_escape(w.word)
                if idx == active_idx:
                    styled_parts.append(f"{{\\c&H00395DD9&}}{token}{{\\c&H00FFFFFF&}}")
                else:
                    styled_parts.append(token)
            line_text = " ".join(styled_parts)
            events.append(f"Dialogue: 0,{_ass_time(t_start)},{_ass_time(t_end)},DocSub,,0,0,0,,{line_text}")

    output_ass.parent.mkdir(parents=True, exist_ok=True)
    output_ass.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return output_ass


def score_thumbnail_candidate(img_path: Path, headline: str) -> float:
    """Score a rendered 1280x720 thumbnail on visual contrast, edge clarity, and concise readability."""
    if not img_path.exists():
        return 0.0
    readability_bonus = 1.0 if 2 <= len(headline.split()) <= 5 else 0.72
    try:
        from PIL import Image, ImageFilter, ImageStat  # type: ignore

        with Image.open(img_path).convert("L") as gray:
            stat = ImageStat.Stat(gray)
            contrast = min(1.0, stat.stddev[0] / 72.0)
            edges = gray.filter(ImageFilter.FIND_EDGES)
            clarity = min(1.0, ImageStat.Stat(edges).mean[0] / 38.0)
            mean_lum = stat.mean[0]
            exposure_ok = 1.0 if 38.0 <= mean_lum <= 205.0 else 0.65
            return round((contrast * 0.45 + clarity * 0.35 + exposure_ok * 0.20) * readability_bonus, 4)
    except Exception:
        return round(0.5 * readability_bonus, 4)


def select_best_thumbnail(candidates: list[tuple[Path, str, str]]) -> tuple[Path, dict[str, Any]]:
    """Select the highest-scoring thumbnail candidate automatically (no manual approval)."""
    scored: list[dict[str, Any]] = []
    best_path = candidates[0][0]
    best_score = -1.0
    for path, vid, headline in candidates:
        s = score_thumbnail_candidate(path, headline)
        scored.append({"variant_id": vid, "path": str(path), "headline": headline, "score": s})
        if s > best_score:
            best_score = s
            best_path = path
    return best_path, {"selected": str(best_path), "best_score": best_score, "candidates": scored}


def render_plates_and_thumbnail(
    *,
    topic: LongFormTopic,
    script: LongFormScript,
    work_dir: Path,
    assets_dir: Path,
) -> tuple[list[Path], Path, Path]:
    """Render all multi-beat 1920x1080 darkroom plates + 1280x720 high-CTR YouTube thumbnail via Chromium."""
    plates_dir = work_dir / "plates"
    plates_dir.mkdir(parents=True, exist_ok=True)
    flat = flatten_beats(script.chapters)
    plate_paths: list[Path] = []
    resolved: list[tuple[str, str]] = [
        resolve_beat_image_uri(beat, ch, idx, assets_dir) for idx, (ch, beat) in enumerate(flat)
    ]

    from pipeline.media.depth_cutout import extract_depth_layers

    depth_dir = work_dir / "depth_layers"
    depth_dir.mkdir(parents=True, exist_ok=True)
    plate_depth_cache: dict[str, Any] = {}
    thumb_depth_cache: dict[str, Any] = {}

    def _get_depth(uri: str, key: str, size: tuple[int, int], cache: dict[str, Any]):
        if uri not in cache:
            cache[uri] = extract_depth_layers(uri, depth_dir, key, target_size=size, enable_cutout=True)
        return cache[uri]

    thumb_png = work_dir / "thumbnail.png"
    thumb_jpg = work_dir / "thumbnail.jpg"

    with sync_playwright() as pw:
        browser = _launch_browser(pw)

        ctx = browser.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        page = ctx.new_page()
        page.goto(PLATE_HTML_PATH.as_uri(), wait_until="load")

        for idx, (ch, beat) in enumerate(flat):
            img_uri, attribution = resolved[idx]
            dl = _get_depth(img_uri, f"plate_{idx + 1:02d}", (1920, 1080), plate_depth_cache)
            payload = {
                "doc_title": script.youtube_title,
                "era": topic.era,
                "timeline_years": script.timeline_years,
                "chapter_num": ch.chapter_num,
                "heading": ch.heading,
                "headline": beat.headline or ch.heading,
                "stat_value": beat.stat_value or ch.year_badge,
                "year_badge": ch.year_badge,
                "pull_quote": ch.pull_quote,
                "callout_label": beat.callout_label or ch.callout_label,
                "layout": beat.beat_style,
                "image_uri": dl.bg_uri or img_uri,
                "fg_image_uri": dl.fg_uri or "",
                "luminance_mode": dl.luminance_mode,
                "attribution": attribution,
            }
            page.evaluate("async (d) => await window.renderPlate(d)", payload)
            plate_path = plates_dir / f"beat_{idx + 1:02d}.png"
            page.screenshot(path=str(plate_path), type="png")
            plate_paths.append(plate_path)
        logger.info("Rendered %d multi-beat 1920x1080 documentary plates.", len(plate_paths))
        ctx.close()

        tctx = browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        tpage = tctx.new_page()
        tpage.goto(PLATE_HTML_PATH.as_uri(), wait_until="load")
        variants = script.thumbnail_variants or []
        thumb_candidates: list[tuple[Path, str, str]] = []
        if variants:
            for v in variants[:3]:
                img_idx = min(len(resolved) - 1, max(0, v.beat_index)) if resolved else 0
                hero_uri = resolved[img_idx][0] if resolved else ""
                tdl = _get_depth(hero_uri, f"thumb_{v.variant_id}", (1280, 720), thumb_depth_cache) if hero_uri else None
                v_png = work_dir / f"thumbnail_{v.variant_id}.png"
                tpage.evaluate(
                    "async (d) => await window.renderThumbnail(d)",
                    {
                        "headline": v.headline,
                        "kicker": v.kicker,
                        "variant_style": v.variant_style,
                        "image_uri": tdl.bg_uri if tdl else hero_uri,
                        "fg_image_uri": (tdl.fg_uri or "") if tdl else "",
                        "luminance_mode": tdl.luminance_mode if tdl else "dark",
                    },
                )
                tpage.screenshot(path=str(v_png), type="png")
                thumb_candidates.append((v_png, v.variant_id, v.headline))
            best_png, sel_info = select_best_thumbnail(thumb_candidates)
            shutil.copy2(best_png, thumb_png)
            logger.info("Auto-selected documentary thumbnail: %s (score=%.3f)", sel_info["selected"], sel_info["best_score"])
        else:
            hero_uri = resolved[0][0] if resolved else ""
            tdl = _get_depth(hero_uri, "thumb_main", (1280, 720), thumb_depth_cache) if hero_uri else None
            tpage.evaluate(
                "async (d) => await window.renderThumbnail(d)",
                {
                    "headline": script.thumbnail_headline,
                    "kicker": script.thumbnail_kicker,
                    "variant_style": "full_bleed_hero",
                    "image_uri": tdl.bg_uri if tdl else hero_uri,
                    "fg_image_uri": (tdl.fg_uri or "") if tdl else "",
                    "luminance_mode": tdl.luminance_mode if tdl else "dark",
                },
            )
            tpage.screenshot(path=str(thumb_png), type="png")
        tctx.close()
        browser.close()

    subprocess.run(
        ["ffmpeg", "-y", "-i", str(thumb_png), "-q:v", "2", str(thumb_jpg)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    return plate_paths, thumb_png, thumb_jpg


def _build_zoompan_expr(idx: int, total_frames: int, fps: int) -> str:
    """Build smooth sub-pixel Ken Burns zoompan filter (eliminates integer-pixel crop judder)."""
    d = max(1, total_frames)
    mode = idx % 4
    if mode == 0:
        # Smooth push-in centered
        z = f"1.00+0.065*(on/{d})"
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    elif mode == 1:
        # Smooth pull-out from slight zoom
        z = f"1.065-0.065*(on/{d})"
        x = "iw/2-(iw/zoom/2)"
        y = "ih/2-(ih/zoom/2)"
    elif mode == 2:
        # Subtle push-in + gentle left-to-right drift
        z = f"1.02+0.055*(on/{d})"
        x = f"(iw-iw/zoom)*(0.25+0.50*(on/{d}))"
        y = "ih/2-(ih/zoom/2)"
    else:
        # Subtle push-in + gentle right-to-left drift
        z = f"1.02+0.055*(on/{d})"
        x = f"(iw-iw/zoom)*(0.75-0.50*(on/{d}))"
        y = "ih/2-(ih/zoom/2)"
    return (
        f"scale=2880:1620:flags=lanczos,"
        f"zoompan=z='{z}':x='{x}':y='{y}':d={d}:s=1920x1080:fps={fps},"
        f"setsar=1,format=yuv420p"
    )


def _render_beat_clip(
    plate: Path,
    out_clip: Path,
    idx: int,
    clip_dur: float,
    fps: int,
) -> Path:
    """Render one smooth sub-pixel animated beat clip independently (low RAM, zero frame stutter)."""
    frames = max(int(round(clip_dur * fps)), fps)
    vf = _build_zoompan_expr(idx, frames, fps)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(plate.resolve()),
        "-vf",
        vf,
        "-t",
        f"{clip_dur:.3f}",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-crf",
        "16",
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(fps),
        "-an",
        str(out_clip.resolve()),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=180)
    if proc.returncode != 0:
        raise RuntimeError(f"Beat clip render failed on {plate.name}: {proc.stderr[-800:]}")
    return out_clip


def render_longform_video(
    *,
    plate_paths: list[Path],
    chapters: list[LongFormChapter],
    subtitles_ass: Path,
    mastered_audio_wav: Path,
    output_mp4: Path,
    fps: int = 30,
    fade_sec: float = 0.26,
) -> dict[str, Any]:
    """Assemble 1920x1080 multi-beat documentary from smooth sub-pixel zoompan beat clips + crisp transitions."""
    flat = flatten_beats(chapters)
    if len(plate_paths) != len(flat):
        raise ValueError(f"plate_paths ({len(plate_paths)}) and visual beats ({len(flat)}) count mismatch.")

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    work_dir = output_mp4.parent
    clips_dir = work_dir / "_beat_clips"
    clips_dir.mkdir(parents=True, exist_ok=True)
    n = len(flat)

    clip_paths: list[Path] = []
    spoken_durations: list[float] = []
    try:
        for idx, (plate, (_ch, beat)) in enumerate(zip(plate_paths, flat)):
            spoken_dur = max(2.0, beat.end_sec - beat.start_sec)
            spoken_durations.append(spoken_dur)
            clip_dur = round(spoken_dur + (fade_sec if idx < n - 1 else 0.0), 3)
            clip_out = clips_dir / f"clip_{idx + 1:02d}.mp4"
            _render_beat_clip(plate, clip_out, idx, clip_dur, fps)
            clip_paths.append(clip_out)

        cmd: list[str] = ["ffmpeg", "-y"]
        for cp in clip_paths:
            cmd.extend(["-i", str(cp.resolve())])
        audio_idx = n
        cmd.extend(["-i", str(mastered_audio_wav.resolve())])

        filter_parts: list[str] = []
        if n == 1:
            last_label = "0:v"
        else:
            acc_offset = 0.0
            prev_label = "0:v"
            for idx in range(1, n):
                acc_offset += spoken_durations[idx - 1]
                out_label = f"xf{idx}"
                tr = XFADE_TRANSITIONS[(idx - 1) % len(XFADE_TRANSITIONS)]
                filter_parts.append(
                    f"[{prev_label}][{idx}:v]xfade=transition={tr}:duration={fade_sec:.2f}:offset={acc_offset:.3f}[{out_label}]"
                )
                prev_label = out_label
            last_label = prev_label

        sub_rel = subtitles_ass.name if subtitles_ass.parent.resolve() == work_dir.resolve() else str(subtitles_ass.resolve())
        filter_parts.append(
            f"[{last_label}]ass={sub_rel},scale=in_range=full:out_range=tv,format=yuv420p[vout]"
        )

        cmd.extend(
            [
                "-filter_complex",
                ";".join(filter_parts),
                "-map",
                "[vout]",
                "-map",
                f"{audio_idx}:a",
                "-c:v",
                "libx264",
                "-profile:v",
                "high",
                "-level",
                "4.1",
                "-preset",
                "fast",
                "-crf",
                "20",
                "-maxrate",
                "8M",
                "-bufsize",
                "16M",
                "-pix_fmt",
                "yuv420p",
                "-r",
                str(fps),
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ar",
                str(VIDEO_SPEC.audio_sample_rate),
                "-movflags",
                "+faststart",
                "-shortest",
                str(output_mp4.resolve()),
            ]
        )

        total_dur = chapters[-1].end_sec
        logger.info("Stitching 16:9 documentary (%d chapters, %d visual beats, %.1fs) -> %s", len(chapters), n, total_dur, output_mp4)
        proc = subprocess.run(cmd, cwd=str(work_dir), stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, timeout=600)
        if proc.returncode != 0:
            raise RuntimeError(f"FFmpeg long-form stitch failed (code {proc.returncode}): {proc.stderr[-1400:]}")
    finally:
        shutil.rmtree(clips_dir, ignore_errors=True)

    return {
        "chapters": len(chapters),
        "visual_beats": n,
        "avg_beat_sec": round(total_dur / max(1, n), 2),
        "duration_sec": round(total_dur, 3),
        "fps": fps,
        "resolution": "1920x1080",
    }
