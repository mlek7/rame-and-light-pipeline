"""Zero-cost CPU 2.5D depth-layer & foreground subject cutout generator (u2netp ONNX, ~4.4 MB).

Separates a full-bleed photograph into:
  - bg_uri: exact-aspect full-bleed background plate (subtly softened when a foreground subject exists)
  - fg_uri: pixel-aligned RGBA transparent foreground cutout so giant editorial typography can sit
            BEHIND the subject with genuine After Effects 2.5D parallax depth.
  - luminance_mode: 'light' (bright/backlit upper zone -> deep crimson multiply ink) or
                    'dark'  (moody dark upper zone -> luminous crimson/parchment display type).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import httpx

logger = logging.getLogger(__name__)

U2NETP_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx"
_SESSION_CACHE: dict[str, Any] = {}


@dataclass
class DepthLayers:
    bg_uri: str
    fg_uri: str | None = None
    has_cutout: bool = False
    fg_ratio: float = 0.0
    fg_top_pct: float = 0.5
    luminance_mode: str = "dark"  # "light" | "dark"


def _uri_to_local_path(uri_or_path: str) -> Path | None:
    if not uri_or_path:
        return None
    if uri_or_path.startswith("file://"):
        parsed = urlparse(uri_or_path)
        p = Path(unquote(parsed.path))
        return p if p.exists() else None
    p = Path(uri_or_path)
    return p if p.exists() else None


def _ensure_u2netp_model() -> Path | None:
    """Locate or lazily download the 4.36 MB MIT/Apache u2netp.onnx model to local cache."""
    candidates = [
        Path.home() / ".cache" / "frame_and_light" / "u2netp.onnx",
        Path(__file__).resolve().parents[3] / "assets" / "models" / "u2netp.onnx",
    ]
    for cand in candidates:
        if cand.exists() and cand.stat().st_size > 1_000_000:
            return cand

    dest = candidates[0]
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        logger.info("Downloading 4.4 MB u2netp.onnx for 2.5D foreground depth cutouts...")
        with httpx.Client(follow_redirects=True, timeout=45.0) as client:
            resp = client.get(U2NETP_URL)
            resp.raise_for_status()
            if len(resp.content) > 1_000_000:
                tmp = dest.with_suffix(".tmp")
                tmp.write_bytes(resp.content)
                tmp.replace(dest)
                return dest
    except Exception as exc:
        logger.warning("Could not fetch u2netp.onnx (%s); proceeding without 2.5D foreground cutout.", exc)
    return None


def _get_onnx_session():
    if "session" in _SESSION_CACHE:
        return _SESSION_CACHE["session"]
    try:
        import onnxruntime as ort  # type: ignore
    except ImportError:
        _SESSION_CACHE["session"] = None
        return None

    model_path = _ensure_u2netp_model()
    if model_path is None:
        _SESSION_CACHE["session"] = None
        return None

    try:
        sess_opts = ort.SessionOptions()
        sess_opts.intra_op_num_threads = 2
        sess_opts.inter_op_num_threads = 1
        sess = ort.InferenceSession(
            str(model_path),
            sess_options=sess_opts,
            providers=["CPUExecutionProvider"],
        )
        _SESSION_CACHE["session"] = sess
        return sess
    except Exception as exc:
        logger.warning("ONNX Runtime initialization failed (%s); disabling foreground cutout.", exc)
        _SESSION_CACHE["session"] = None
        return None


def _cover_crop_resize(img, target_w: int, target_h: int):
    """Exact CSS object-fit: cover crop/resize centered horizontally and slightly upper-weighted vertically."""
    from PIL import Image

    src_w, src_h = img.size
    target_ratio = target_w / target_h
    src_ratio = src_w / src_h

    if src_ratio > target_ratio:
        new_w = int(round(src_h * target_ratio))
        left = max(0, (src_w - new_w) // 2)
        box = (left, 0, left + new_w, src_h)
    else:
        new_h = int(round(src_w / target_ratio))
        # Slight upward bias (42%) keeps heads/faces/upper focal subjects well framed
        top = max(0, int(round((src_h - new_h) * 0.42)))
        box = (0, top, src_w, top + new_h)

    return img.crop(box).resize((target_w, target_h), Image.Resampling.LANCZOS)


def _apply_vintage_film_grade(img, np_mod):
    """Apply subtle warm 35mm vintage sepia-amber film color grade once in Python (25x faster than per-frame SVG filters)."""
    from PIL import Image

    arr = np_mod.asarray(img, dtype=np_mod.float32) / 255.0
    # Warm parchment highlights, gentle desaturation, rich espresso contrast
    r = arr[:, :, 0]
    g = arr[:, :, 1]
    b = arr[:, :, 2]
    nr = np_mod.clip(1.05 * r + 0.06 * g + 0.01 * b - 0.015, 0.0, 1.0)
    ng = np_mod.clip(0.03 * r + 1.00 * g + 0.02 * b - 0.015, 0.0, 1.0)
    nb = np_mod.clip(0.01 * r + 0.03 * g + 0.87 * b - 0.010, 0.0, 1.0)
    graded = np_mod.stack([nr, ng, nb], axis=-1)
    # Mild S-curve contrast boost
    graded = np_mod.clip((graded - 0.5) * 1.07 + 0.5, 0.0, 1.0)
    return Image.fromarray((graded * 255.0).astype(np_mod.uint8), mode="RGB")


def extract_depth_layers(
    image_uri_or_path: str | Path,
    out_dir: Path,
    prefix: str,
    *,
    target_size: tuple[int, int] = (1080, 1920),
    enable_cutout: bool = True,
) -> DepthLayers:
    """Create pixel-aligned full-bleed background + optional 2.5D transparent foreground subject PNG."""
    src_path = (
        image_uri_or_path
        if isinstance(image_uri_or_path, Path)
        else _uri_to_local_path(str(image_uri_or_path))
    )
    if src_path is None or not src_path.exists():
        return DepthLayers(bg_uri=str(image_uri_or_path))

    try:
        import numpy as np
        from PIL import Image, ImageFilter
    except ImportError:
        return DepthLayers(bg_uri=src_path.resolve().as_uri())

    out_dir.mkdir(parents=True, exist_ok=True)
    target_w, target_h = target_size
    bg_out = (out_dir / f"{prefix}_bg.jpg").resolve()
    fg_out = (out_dir / f"{prefix}_fg.png").resolve()

    try:
        raw_img = Image.open(src_path).convert("RGB")
        framed_raw = _cover_crop_resize(raw_img, target_w, target_h)
        framed = _apply_vintage_film_grade(framed_raw, np)
    except Exception as exc:
        logger.warning("Failed to open image %s for depth layers: %s", src_path, exc)
        return DepthLayers(bg_uri=src_path.resolve().as_uri())

    # Analyze upper-middle title band luminance (y: 16%..54%) to adapt giant typography contrast
    gray = framed.convert("L")
    gray_arr = np.asarray(gray, dtype=np.float32)
    y0, y1 = int(target_h * 0.16), int(target_h * 0.54)
    x0, x1 = int(target_w * 0.12), int(target_w * 0.88)
    title_band_luma = float(gray_arr[y0:y1, x0:x1].mean())
    luminance_mode = "light" if title_band_luma >= 118.0 else "dark"

    # Save crisp exact-aspect full-bleed background first
    framed.save(bg_out, format="JPEG", quality=92, optimize=True)

    if not enable_cutout:
        return DepthLayers(bg_uri=bg_out.as_uri(), luminance_mode=luminance_mode)

    sess = _get_onnx_session()
    if sess is None:
        return DepthLayers(bg_uri=bg_out.as_uri(), luminance_mode=luminance_mode)

    try:
        inp_name = sess.get_inputs()[0].name
        small = framed.resize((320, 320), Image.Resampling.BILINEAR)
        arr = np.asarray(small, dtype=np.float32) / 255.0
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        arr = (arr - mean) / std
        inp = np.transpose(arr, (2, 0, 1))[None, ...]

        pred = sess.run(None, {inp_name: inp})[0][0, 0]
        pmin, pmax = float(pred.min()), float(pred.max())
        if pmax - pmin < 1e-4:
            return DepthLayers(bg_uri=bg_out.as_uri(), luminance_mode=luminance_mode)
        norm = (pred - pmin) / (pmax - pmin)

        # High-confidence ramp drops soft background landmarks while keeping sharp foreground subject crisp
        soft_matte = np.clip((norm - 0.44) / (0.78 - 0.44), 0.0, 1.0)
        fg_ratio = float((soft_matte > 0.5).mean())

        # Compute vertical bounding position of foreground subject (to verify it overlaps the typography zone nicely)
        ys = np.where((soft_matte > 0.5).any(axis=1))[0]
        fg_top_pct = float(ys[0] / 320.0) if len(ys) > 0 else 1.0
        fg_bot_pct = float(ys[-1] / 320.0) if len(ys) > 0 else 0.0

        # Quality gate: only apply 2.5D cutout when a distinct foreground subject exists (not empty sky, not solid wall)
        has_good_subject = (
            0.055 <= fg_ratio <= 0.72
            and fg_bot_pct >= 0.42
            and (fg_bot_pct - fg_top_pct) >= 0.18
        )
        if not has_good_subject:
            return DepthLayers(
                bg_uri=bg_out.as_uri(),
                fg_uri=None,
                has_cutout=False,
                fg_ratio=round(fg_ratio, 3),
                fg_top_pct=round(fg_top_pct, 3),
                luminance_mode=luminance_mode,
            )

        mask_img = Image.fromarray((soft_matte * 255).astype(np.uint8), mode="L")
        mask_img = mask_img.resize((target_w, target_h), Image.Resampling.BICUBIC)
        mask_img = mask_img.filter(ImageFilter.GaussianBlur(radius=1.1))

        # Write pixel-aligned RGBA foreground cutout
        rgba = framed.convert("RGBA")
        rgba.putalpha(mask_img)
        rgba.save(fg_out, format="PNG", optimize=True)

        # Subtly depth-blur background behind the cutout for true 2.5D After Effects shallow DOF
        bg_soft = framed.filter(ImageFilter.GaussianBlur(radius=2.2))
        bg_soft.save(bg_out, format="JPEG", quality=92, optimize=True)

        logger.info(
            "2.5D depth cutout extracted for %s (fg_ratio=%.2f, fg_top=%.2f, luma=%s)",
            prefix,
            fg_ratio,
            fg_top_pct,
            luminance_mode,
        )
        return DepthLayers(
            bg_uri=bg_out.as_uri(),
            fg_uri=fg_out.as_uri(),
            has_cutout=True,
            fg_ratio=round(fg_ratio, 3),
            fg_top_pct=round(fg_top_pct, 3),
            luminance_mode=luminance_mode,
        )
    except Exception as exc:
        logger.warning("2.5D depth cutout inference failed for %s (%s); using full-bleed plate.", prefix, exc)
        return DepthLayers(bg_uri=bg_out.as_uri(), luminance_mode=luminance_mode)
