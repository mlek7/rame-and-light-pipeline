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


VOX_CINEMATIC_SUFFIX = (
    "Cinematic vintage 35mm film editorial photograph in moody After Effects Vox documentary style: "
    "sharp centered foreground subject with shallow depth of field and atmospheric softly blurred background, "
    "dramatic directional window light or warm golden-hour rim lighting, aged sepia and warm parchment highlights "
    "balanced with deep rich espresso shadows, fine authentic archival film grain and subtle vintage paper texture, "
    "generous atmospheric headroom in the upper third for editorial display typography behind the subject. "
    "Strictly no text, no letters, no words, no watermarks, no white borders, no Polaroid frames, no cartoon illustration."
)
VOX_COLLAGE_SUFFIX = VOX_CINEMATIC_SUFFIX


def _format_flux_prompt(scene_prompt: str, style_hint: str = "editorial", orientation: str = "landscape") -> str:
    """Turn a scene description into a cinematic 2.5D vintage film photograph matching the After Effects Vox style."""
    core = scene_prompt.strip().rstrip(".")
    aspect_note = (
        "Full-bleed vertical 9:16 portrait framing, centered hero subject rising from the lower two-thirds with open atmospheric background behind their head and shoulders."
        if orientation == "portrait"
        else "Full-bleed widescreen 16:9 cinematic documentary framing, dramatic foreground subject separated from an atmospheric depth-blurred background."
    )
    if style_hint == "historical":
        return (
            f"Authentic archival period cinema still depicting: {core}. "
            f"Historically faithful wardrobe, lighting, and atmosphere. {aspect_note} "
            f"{VOX_CINEMATIC_SUFFIX}"
        )
    return (
        f"Editorial documentary photography scene depicting: {core}. "
        f"{aspect_note} {VOX_CINEMATIC_SUFFIX}"
    )


def _normalize_to_aspect_jpeg(raw_path: Path, final_jpg: Path, orientation: str = "landscape") -> Path:
    """Convert any generated PNG/JPEG cleanly into crisp 9:16 portrait (Shorts) or 16:9 landscape (Long-Form)."""
    if orientation == "portrait":
        target_w, target_h = 1080, 1920
    else:
        target_w, target_h = 1600, 900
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
    orientation: str = "landscape",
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
                _normalize_to_aspect_jpeg(tmp_raw, dest_jpg, orientation=orientation)
                return GeneratedImage(
                    local_path=str(dest_jpg),
                    prompt=prompt,
                    provider="cloudflare_flux_schnell",
                    attribution="AI-Generated Visual (FLUX.1-schnell)",
                )
        except Exception as exc:
            logger.warning("Cloudflare Flux request error: %s", exc)
    return None


def _generate_huggingface_flux(
    prompt: str, dest_jpg: Path, *, hf_token: str, orientation: str = "landscape"
) -> GeneratedImage | None:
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
            _normalize_to_aspect_jpeg(tmp_raw, dest_jpg, orientation=orientation)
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
        gen = _generate_cloudflare_flux(
            full_prompt,
            dest_jpg,
            account_id=cf_id,
            api_token=cf_tok,
            orientation=orientation,
        )
        if gen is not None:
            return gen
    elif cf_id or cf_tok:
        logger.warning(
            "Incomplete Cloudflare AI credentials (both CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN are required)."
        )

    hf_tok = (hf_token or os.environ.get("HF_TOKEN") or "").strip()
    if hf_tok:
        gen = _generate_huggingface_flux(
            full_prompt,
            dest_jpg,
            hf_token=hf_tok,
            orientation=orientation,
        )
        if gen is not None:
            return gen

    return None
