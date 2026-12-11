"""Deterministic Playwright headless Chromium -> FFmpeg motion graphics render engine."""

from __future__ import annotations

import json
import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

from pipeline.config import VIDEO_SPEC

logger = logging.getLogger(__name__)

STAGE_HTML_PATH = Path(__file__).resolve().parent / "stage.html"


def _detect_chrome_executable() -> str | None:
    """Use system Chrome if Playwright's bundled browser is absent (fast zero-download fallback)."""
    for candidate in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        found = shutil.which(candidate)
        if found:
            return found
    return None


def _launch_browser(pw):
    launch_args = [
        "--no-sandbox",
        "--disable-dev-shm-usage",
        "--disable-gpu-sandbox",
        "--font-render-hinting=none",
    ]
    try:
        return pw.chromium.launch(headless=True, args=launch_args)
    except Exception as exc:
        exe = _detect_chrome_executable()
        if not exe:
            raise
        logger.info("Playwright bundled chromium unavailable (%s); using %s", exc, exe)
        return pw.chromium.launch(headless=True, executable_path=exe, args=launch_args)


def render_video_deterministic(
    *,
    manifest: dict[str, Any],
    mastered_audio_wav: Path,
    output_mp4: Path,
    cover_png: Path,
    bboxes_json: Path,
) -> dict[str, Any]:
    """Step stage.html frame-by-frame at 30fps and pipe lossless PNGs directly into FFmpeg."""
    fps = int(manifest.get("fps", VIDEO_SPEC.fps))
    total_frames = int(manifest["total_frames"])
    cover_frame_idx = min(total_frames - 1, max(1, int(round(0.65 * fps))))

    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg_cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "image2pipe",
        "-vcodec",
        "mjpeg",
        "-framerate",
        str(fps),
        "-i",
        "pipe:0",
        "-i",
        str(mastered_audio_wav),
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
        "6M",
        "-bufsize",
        "12M",
        "-vf",
        "scale=in_range=full:out_range=tv,format=yuv420p",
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
        str(output_mp4),
    ]

    logger.info("Starting deterministic render: %d frames @ %dfps -> %s", total_frames, fps, output_mp4)
    ffmpeg_proc = subprocess.Popen(
        ffmpeg_cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    assert ffmpeg_proc.stdin is not None

    caption_bboxes: list[dict[str, Any]] = []
    try:
        with sync_playwright() as pw:
            browser = _launch_browser(pw)
            context = browser.new_context(
                viewport={"width": VIDEO_SPEC.width, "height": VIDEO_SPEC.height},
                device_scale_factor=1,
            )
            page = context.new_page()
            page.goto(STAGE_HTML_PATH.as_uri(), wait_until="load")
            page.evaluate("async (m) => await window.initStage(m)", manifest)

            cdp = context.new_cdp_session(page)
            import base64

            for frame_idx in range(total_frames):
                bbox = page.evaluate("(idx) => window.renderFrame(idx)", frame_idx)
                if bbox.get("active"):
                    caption_bboxes.append(bbox)

                shot = cdp.send(
                    "Page.captureScreenshot",
                    {
                        "format": "jpeg",
                        "quality": 96,
                        "fromSurface": True,
                        "optimizeForSpeed": True,
                    },
                )
                ffmpeg_proc.stdin.write(base64.b64decode(shot["data"]))

                if frame_idx == cover_frame_idx:
                    cover_shot = cdp.send(
                        "Page.captureScreenshot",
                        {"format": "png", "fromSurface": True},
                    )
                    cover_png.write_bytes(base64.b64decode(cover_shot["data"]))

                if frame_idx > 0 and frame_idx % 200 == 0:
                    logger.info("Rendered %d/%d frames (%.0f%%)", frame_idx, total_frames, (frame_idx / total_frames) * 100)

            try:
                context.close()
            finally:
                browser.close()
    finally:
        try:
            ffmpeg_proc.stdin.close()
        except Exception:
            pass

    stderr_bytes = ffmpeg_proc.stderr.read() if ffmpeg_proc.stderr else b""
    try:
        ret = ffmpeg_proc.wait(timeout=300)
    except subprocess.TimeoutExpired:
        ffmpeg_proc.kill()
        raise RuntimeError("FFmpeg short-form render timed out after 300s.")
    if ret != 0:
        raise RuntimeError(f"FFmpeg render failed (code {ret}): {stderr_bytes.decode('utf-8', 'ignore')[-1200:]}")

    bboxes_json.write_text(json.dumps(caption_bboxes, indent=2), encoding="utf-8")
    logger.info("Render complete: %s (%d active caption frames audited)", output_mp4, len(caption_bboxes))
    return {
        "total_frames": total_frames,
        "fps": fps,
        "active_caption_frames": len(caption_bboxes),
        "cover_frame_idx": cover_frame_idx,
    }
