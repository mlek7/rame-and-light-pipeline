"""Zero-cost script-matched AI image generator: Cloudflare Workers AI (FLUX.1-schnell, ~170 free/day) + HF/Gemini fallbacks."""

from __future__ import annotations

import base64
import logging
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)

CF_FLUX_MODEL = "@cf/black-forest-labs/flux-1-schnell"


@dataclass
class GeneratedImage:
    local_path: str
    prompt: str
    provider: str
    attribution: str = "AI-Generated Visual (Frame & Light)"


def _is_valid_image_bytes(data: bytes) -> bool:
    if len(data) < 6_000:
        return False
    return (
        data.startswith(b"\xff\xd8\xff")
        or data.startswith(b"\x89PNG\r\n\x1a\n")
        or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")
    )


def _format_flux_prompt(scene_prompt: str, style_hint: str = "editorial", orientation: str = "landscape") -> str:
    """Turn a scene description into a vivid, clean FLUX.1-schnell photographic prompt with zero baked text."""
    core = scene_prompt.strip().rstrip(".")
    if style_hint == "historical":
        return (
            f"Museum-grade historical editorial photograph reconstructing: {core}. "
            "Rich authentic period lighting, natural 35mm film grain, dramatic chiaroscuro shadows, "
            "wide horizontal composition, subject fully framed inside edges, strictly no text, no captions, no watermark."
        )
    return (
        f"Award-winning 35mm editorial photograph: {core}. "
        "Shot on Leica M6 with natural optics, rich contrast, authentic color grading, "
        + ("vertical portrait 4:5 editorial composition with centered visual hero and clean headroom, strictly no text, no letters, no watermark." if orientation == "portrait" else "wide 3:2 horizontal composition with generous breathing room around subject, strictly no text, no letters, no watermark.")
    )


def _normalize_to_3x2_jpeg(raw_path: Path, final_jpg: Path, target_w: int = 1200, target_h: int = 800) -> Path:
    """Convert any generated PNG/JPEG cleanly into a crisp 3:2 landscape JPEG matching our frames with zero edge crop."""
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(raw_path),
            "-vf",
            f"scale={target_w}:{target_h}:force_original_aspect_ratio=increase,crop={target_w}:{target_h}",
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(final_jpg),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    if raw_path != final_jpg:
        raw_path.unlink(missing_ok=True)
    return final_jpg


def _generate_cloudflare_flux(
    prompt: str,
    dest_jpg: Path,
    *,
    account_id: str,
    api_token: str,
    steps: int = 6,
) -> GeneratedImage | None:
    """Generate a watermark-free photorealistic image via Cloudflare Workers AI FLUX.1-schnell ($0.00, 10k free neurons/day)."""
    url = f"https://api.cloudflare.com/client/v4/accounts/{account_id.strip()}/ai/run/{CF_FLUX_MODEL}"
    headers = {
        "Authorization": f"Bearer {api_token.strip()}",
        "Content-Type": "application/json",
    }

    # Official Cloudflare Workers AI @cf/black-forest-labs/flux-1-schnell schema accepts {"prompt", "steps"} (1..8)
    payloads = [
        {"prompt": prompt[:1900], "steps": max(1, min(8, steps))},
        {"prompt": prompt[:1900]},
    ]

    for payload in payloads:
        try:
            resp = httpx.post(url, headers=headers, json=payload, timeout=60.0)
            if not resp.is_success:
                logger.warning("Cloudflare Workers AI Flux (%d): %s", resp.status_code, resp.text[:300])
                if resp.status_code in {401, 403, 429}:
                    return None
                continue

            ctype = resp.headers.get("content-type", "")
            raw_bytes: bytes | None = None
            if "application/json" in ctype:
                body = resp.json()
                b64 = (body.get("result") or {}).get("image")
                if b64:
                    raw_bytes = base64.b64decode(b64)
            elif "image/" in ctype or _is_valid_image_bytes(resp.content):
                raw_bytes = resp.content

            if raw_bytes and _is_valid_image_bytes(raw_bytes):
                dest_jpg.parent.mkdir(parents=True, exist_ok=True)
                tmp_raw = dest_jpg.with_suffix(".raw.img")
                tmp_raw.write_bytes(raw_bytes)
                _normalize_to_3x2_jpeg(tmp_raw, dest_jpg)
                return GeneratedImage(
                    local_path=str(dest_jpg),
                    prompt=prompt,
                    provider="cloudflare_flux_schnell",
                    attribution="AI-Generated Visual (FLUX.1-schnell)",
                )
        except Exception as exc:
            logger.warning("Cloudflare Flux request error: %s", exc)
    return None


def _generate_huggingface_flux(prompt: str, dest_jpg: Path, *, hf_token: str) -> GeneratedImage | None:
    """Optional free fallback via Hugging Face Inference Providers (FLUX.1-schnell)."""
    url = "https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell"
    try:
        resp = httpx.post(
            url,
            headers={"Authorization": f"Bearer {hf_token.strip()}"},
            json={"inputs": prompt[:1600]},
            timeout=65.0,
        )
        if resp.is_success and _is_valid_image_bytes(resp.content):
            dest_jpg.parent.mkdir(parents=True, exist_ok=True)
            tmp_raw = dest_jpg.with_suffix(".raw.img")
            tmp_raw.write_bytes(resp.content)
            _normalize_to_3x2_jpeg(tmp_raw, dest_jpg)
            return GeneratedImage(
                local_path=str(dest_jpg),
                prompt=prompt,
                provider="huggingface_flux",
                attribution="AI-Generated Visual (FLUX.1-schnell)",
            )
        logger.warning("Hugging Face Flux failed (%d): %s", resp.status_code, resp.text[:200])
    except Exception as exc:
        logger.warning("Hugging Face Flux error: %s", exc)
    return None


def generate_scene_image(
    scene_prompt: str,
    dest_dir: Path,
    filename: str,
    *,
    cloudflare_account_id: str | None = None,
    cloudflare_api_token: str | None = None,
    hf_token: str | None = None,
    style_hint: str = "editorial",
    orientation: str = "landscape",
) -> GeneratedImage | None:
    """Generate a bespoke 3:2 editorial photograph matching the exact script scene ($0.00/day)."""
    if not scene_prompt.strip():
        return None
    full_prompt = _format_flux_prompt(scene_prompt, style_hint=style_hint, orientation=orientation)
    dest_jpg = dest_dir / f"{filename}.jpg"

    cf_id = (cloudflare_account_id or os.environ.get("CLOUDFLARE_ACCOUNT_ID") or "").strip()
    cf_tok = (cloudflare_api_token or os.environ.get("CLOUDFLARE_API_TOKEN") or "").strip()
    if cf_id and cf_tok:
        gen = _generate_cloudflare_flux(full_prompt, dest_jpg, account_id=cf_id, api_token=cf_tok)
        if gen is not None:
            return gen
    elif cf_id or cf_tok:
        logger.warning(
            "Incomplete Cloudflare AI credentials (both CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN are required)."
        )

    hf_tok = (hf_token or os.environ.get("HF_TOKEN") or "").strip()
    if hf_tok:
        gen = _generate_huggingface_flux(full_prompt, dest_jpg, hf_token=hf_tok)
        if gen is not None:
            return gen

    return None
