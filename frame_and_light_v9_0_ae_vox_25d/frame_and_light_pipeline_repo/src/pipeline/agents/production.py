"""Production Agent: neural TTS + exact word alignment + Playwright/FFmpeg render + audio master."""

from __future__ import annotations

import json
import logging
import math
import re
from pathlib import Path
from typing import Any

from pipeline.config import VIDEO_SPEC, PipelineSettings
from pipeline.ops.governance import AssetRegistry
from pipeline.ops.guardrails import Guardrails
from pipeline.render.audio_mix import mix_and_master_audio
from pipeline.render.engine import render_video_deterministic
from pipeline.render.templates import validate_template_params
from pipeline.state.models import CaptionSegment, ScriptDocument, WordTiming
from pipeline.tts.base import synthesize_voiceover

logger = logging.getLogger(__name__)

INTRO_DURATION_SEC = 1.15
OUTRO_TAIL_SEC = 0.12
VOICE_START_OFFSET_SEC = 0.04  # Voice starts immediately at 0.04s and ends 0.12s before loop cut!


def _norm_token(word: str) -> str:
    return re.sub(r"[^a-z0-9]", "", word.lower())


def build_caption_phrases(
    segments: list[CaptionSegment],
    words: list[WordTiming],
    voice_offset_sec: float,
    max_words_per_phrase: int = 3,
) -> tuple[list[dict[str, Any]], dict[str, tuple[float, float]]]:
    """Align word-level timestamps to segments and pack into punchy 3–5 word kinetic caption cards."""
    emphasis_lookup: set[str] = set()
    seg_word_counts: list[tuple[str, int]] = []
    for seg in segments:
        for ew in seg.emphasis_words:
            emphasis_lookup.add(_norm_token(ew))
        seg_tokens = [w for w in seg.en.split() if w.strip()]
        seg_word_counts.append((seg.segment_id, len(seg_tokens)))

    # Map words sequentially across segments (resilient to minor punctuation splits from TTS)
    total_expected = sum(c for _, c in seg_word_counts) or 1
    total_actual = len(words)
    segment_spans: dict[str, tuple[float, float]] = {}
    phrases: list[dict[str, Any]] = []

    cursor = 0
    for idx, (seg_id, expected_count) in enumerate(seg_word_counts):
        if idx == len(seg_word_counts) - 1:
            end_idx = total_actual
        else:
            scaled = max(1, int(round((expected_count / total_expected) * total_actual)))
            end_idx = min(total_actual, cursor + scaled)
        seg_words = words[cursor:end_idx]
        cursor = end_idx

        if not seg_words:
            continue

        seg_start = seg_words[0].start_sec + voice_offset_sec
        seg_end = seg_words[-1].end_sec + voice_offset_sec
        segment_spans[seg_id] = (round(seg_start, 3), round(seg_end, 3))

        # Split segment into crisp kinetic caption phrases (3-5 words max, respecting sentence breaks)
        chunk: list[WordTiming] = []
        for w in seg_words:
            chunk.append(w)
            hit_punct = w.word.endswith((".", "!", "?", ":", ";"))
            if len(chunk) >= max_words_per_phrase or (hit_punct and len(chunk) >= 2):
                phrases.append(_pack_phrase(seg_id, chunk, voice_offset_sec, emphasis_lookup))
                chunk = []
        if chunk:
            phrases.append(_pack_phrase(seg_id, chunk, voice_offset_sec, emphasis_lookup))

    return phrases, segment_spans


def _pack_phrase(
    seg_id: str,
    chunk: list[WordTiming],
    voice_offset_sec: float,
    emphasis_lookup: set[str],
) -> dict[str, Any]:
    return {
        "segment_id": seg_id,
        "start_sec": round(chunk[0].start_sec + voice_offset_sec, 4),
        "end_sec": round(chunk[-1].end_sec + voice_offset_sec, 4),
        "words": [
            {
                "word": w.word,
                "start_sec": round(w.start_sec + voice_offset_sec, 4),
                "end_sec": round(w.end_sec + voice_offset_sec, 4),
                "emphasis": _norm_token(w.word) in emphasis_lookup,
            }
            for w in chunk
        ],
    }


def build_scene_timeline(
    script: ScriptDocument,
    segment_spans: dict[str, tuple[float, float]],
    total_duration_sec: float,
) -> list[dict[str, Any]]:
    """Convert declarative script.scenes into exact contiguous [start_sec, end_sec] timeline blocks."""
    raw_scenes = script.scenes
    timeline: list[dict[str, Any]] = []

    if not raw_scenes:
        raise ValueError("ScriptDocument contains no scenes.")

    # Separate intro, body, and outro cleanly
    intro_scene = raw_scenes[0]
    outro_scene = raw_scenes[-1]
    body_scenes = raw_scenes[1:-1]

    intro_end = min(INTRO_DURATION_SEC, total_duration_sec * 0.12)
    # Snap intro end cleanly to the start of the first body scene's spoken segment if available
    if body_scenes and body_scenes[0].segment_ids:
        first_body_seg = body_scenes[0].segment_ids[0]
        if first_body_seg in segment_spans:
            intro_end = max(0.95, min(segment_spans[first_body_seg][0] - 0.06, 2.10))

    outro_start = max(intro_end + 1.0, total_duration_sec - OUTRO_TAIL_SEC)
    if outro_scene.segment_ids and outro_scene.segment_ids[0] in segment_spans:
        outro_seg_start = segment_spans[outro_scene.segment_ids[0]][0]
        if outro_seg_start > intro_end + 2.0:
            outro_start = max(intro_end + 1.0, outro_seg_start - 0.06)

    timeline.append(
        {
            "scene_id": intro_scene.scene_id,
            "template": intro_scene.template,
            "segment_ids": list(intro_scene.segment_ids),
            "params": validate_template_params(intro_scene.template, intro_scene.params),
            "start_sec": 0.0,
            "end_sec": round(intro_end, 4),
        }
    )

    if body_scenes:
        # Compute exact start timestamp for each body scene from its first spoken segment
        starts: list[float] = []
        cursor = intro_end
        fallback_step = max(1.0, (outro_start - intro_end) / len(body_scenes))
        for idx, sc in enumerate(body_scenes):
            seg_starts = [segment_spans[sid][0] for sid in sc.segment_ids if sid in segment_spans]
            if idx == 0:
                st = intro_end
            elif seg_starts:
                st = max(cursor + 0.8, min(outro_start - 0.8, min(seg_starts) - 0.08))
            else:
                st = min(outro_start - 0.8, cursor + fallback_step)
            starts.append(st)
            cursor = st

        for idx, sc in enumerate(body_scenes):
            sc_start = starts[idx]
            sc_end = outro_start if idx == len(body_scenes) - 1 else starts[idx + 1]
            timeline.append(
                {
                    "scene_id": sc.scene_id,
                    "template": sc.template,
                    "segment_ids": list(sc.segment_ids),
                    "params": validate_template_params(sc.template, sc.params),
                    "start_sec": round(sc_start, 4),
                    "end_sec": round(sc_end, 4),
                }
            )

    timeline.append(
        {
            "scene_id": outro_scene.scene_id,
            "template": outro_scene.template,
            "segment_ids": list(outro_scene.segment_ids),
            "params": validate_template_params(outro_scene.template, outro_scene.params),
            "start_sec": round(outro_start, 4),
            "end_sec": round(total_duration_sec, 4),
        }
    )
    return timeline


DEFAULT_TEMPLATE_PHOTOS: dict[str, dict[str, str]] = {
    "intro_sting": {"photo_a": "vintage_camera_dial.jpg"},
    "shutter_curtain": {
        "photo_a": "rain_frozen_glass.jpg",
        "photo_b": "feel_the_rush.jpg",
    },
    "light_prism": {"photo_a": "night_amber_trails.jpg"},
    "exposure_meter": {
        "photo_a": "freeze_heartbeat.jpg",
        "photo_b": "feel_the_rush.jpg",
    },
    "loop_outro": {"photo_a": "vintage_camera_dial.jpg"},
}


class ProductionAgent:
    def __init__(self, settings: PipelineSettings, guardrails: Guardrails) -> None:
        self.settings = settings
        self.guardrails = guardrails
        self.asset_registry = AssetRegistry(settings.local_data_dir)

    def _attach_editorial_photos(
        self,
        scene_timeline: list[dict[str, Any]],
        *,
        script: ScriptDocument,
        work_dir: Path,
        video_id: str = "",
    ) -> None:
        """Generate bespoke script-matched AI photographs per scene (Cloudflare FLUX.1-schnell, $0.00), with Quality Images fallback."""
        from pipeline.media.image_gen import generate_scene_image
        from pipeline.media.photo_fetcher import extract_search_keywords, fetch_topic_photo

        photos_cache_dir = work_dir / "scene_photos"
        photos_cache_dir.mkdir(parents=True, exist_ok=True)
        fallback_dir = (self.settings.assets_dir / "photos").resolve()
        used_urls: set[str] = self.asset_registry.get_used_urls()
        topic_keywords = extract_search_keywords(script.title, max_words=3) or re.sub(
            r"[^A-Za-z0-9\s]", " ", script.title
        ).strip()

        gemini_key = self.settings.resolve_secret("gemini_api_key")
        cf_id = self.settings.resolve_secret("cloudflare_account_id")
        cf_tok = self.settings.resolve_secret("cloudflare_api_token")
        hf_tok = self.settings.resolve_secret("hf_token")
        seg_lookup = {s.segment_id: s.en for s in script.caption_segments}

        if not (cf_id and cf_tok) and not hf_tok:
            logger.warning(
                "CLOUDFLARE_ACCOUNT_ID / CLOUDFLARE_API_TOKEN not configured — skipping AI image generation "
                "and using distilled Wikimedia Quality Images + Openverse topic photography instead."
            )

        for idx, sc in enumerate(scene_timeline):
            tmpl = sc["template"]
            params = sc.setdefault("params", {})
            needs_b = tmpl in {"shutter_curtain", "exposure_meter", "before_after"}
            keys_and_prompts: list[tuple[str, str]] = []

            # Match exact narration lines belonging to this scene for rich script-grounded generation
            spoken_ctx = " ".join(seg_lookup.get(sid, "") for sid in sc.get("segment_ids", []))
            q_a = str(params.get("photo_query") or "").strip()
            if not q_a:
                q_a = f"{script.title}: {spoken_ctx or params.get('headline') or params.get('label') or ''}".strip()
            keys_and_prompts.append(("photo_a", q_a))

            if needs_b:
                q_b = str(params.get("photo_query_b") or "").strip()
                if not q_b:
                    q_b = f"Visual contrast after-shot for {script.title}: {spoken_ctx or params.get('right_label') or ''}".strip()
                keys_and_prompts.append(("photo_b", q_b))

            defaults = DEFAULT_TEMPLATE_PHOTOS.get(tmpl, {})
            for key, prompt_text in keys_and_prompts:
                existing = params.get(key)
                if existing and (str(existing).startswith("file://") or str(existing).startswith("data:")):
                    continue

                # 1. Primary: Generate bespoke script-matched vertical 9:16 photograph via Cloudflare FLUX.1-schnell ($0.00)
                generated = generate_scene_image(
                    prompt_text,
                    photos_cache_dir,
                    f"sc_{idx + 1:02d}_{key}_gen",
                    cloudflare_account_id=cf_id,
                    cloudflare_api_token=cf_tok,
                    hf_token=hf_tok,
                    style_hint="editorial",
                    orientation="portrait",
                )
                if generated is not None:
                    gen_p = Path(generated.local_path).resolve()
                    rec = self.asset_registry.register_asset(
                        pipeline_type="SHORT_FORM",
                        video_id=video_id or script.topic_id,
                        scene_id=f"{sc['scene_id']}_{key}",
                        file_path=gen_p,
                        source=generated.provider,
                        attribution=f"{generated.attribution} (AI Illustration)",
                        ai_generated=True,
                    )
                    if rec.validation_status == "VALID":
                        params[key] = gen_p.as_uri()
                        logger.info("Scene %d (%s) %s GENERATED via %s", idx + 1, tmpl, key, generated.provider)
                        continue

                # 2. Fallback if Cloudflare FLUX unavailable: distilled Wikimedia Quality Images + Openverse + Gemini Vision
                fetched = fetch_topic_photo(
                    prompt_text,
                    photos_cache_dir,
                    f"sc_{idx + 1:02d}_{key}",
                    used_urls=used_urls,
                    prefer="wikimedia_qi",
                    orientation="tall",
                    scene_context=f"{script.title} — {spoken_ctx or prompt_text}",
                    gemini_api_key=gemini_key,
                )
                # Second-pass broadened topic + spoken keyword fallback so we never collapse to identical default JPEGs
                if fetched is None:
                    broader_q = extract_search_keywords(f"{spoken_ctx} {topic_keywords}", max_words=2) or topic_keywords
                    fetched = fetch_topic_photo(
                        broader_q,
                        photos_cache_dir,
                        f"sc_{idx + 1:02d}_{key}",
                        used_urls=used_urls,
                        prefer="wikimedia_qi",
                        orientation="wide",
                        scene_context=f"{script.title} — {spoken_ctx or prompt_text}",
                        gemini_api_key=gemini_key,
                    )
                if fetched is not None:
                    fetch_p = Path(fetched.local_path).resolve()
                    rec = self.asset_registry.register_asset(
                        pipeline_type="SHORT_FORM",
                        video_id=video_id or script.topic_id,
                        scene_id=f"{sc['scene_id']}_{key}",
                        file_path=fetch_p,
                        source_url=fetched.source_url,
                        source=fetched.provider,
                        attribution=fetched.attribution,
                        ai_generated=False,
                    )
                    if rec.validation_status == "VALID":
                        params[key] = fetch_p.as_uri()
                        logger.info("Scene %d (%s) %s fetched via %s: %s", idx + 1, tmpl, key, fetched.provider, fetched.title)
                        continue

                # 3. Never silently substitute an unrelated bundled JPEG in strict V8.1 mode
                logger.error(
                    "Scene %d (%s) %s failed script-matched generation and stock verification (prompt=%r).",
                    idx + 1,
                    tmpl,
                    key,
                    prompt_text[:80],
                )
                params["_asset_missing"] = True
                if not self.settings.strict_visual_matching:
                    fallback_name = str(existing or defaults.get(key) or "vintage_camera_dial.jpg")
                    photo_path = fallback_dir / fallback_name
                    if photo_path.exists():
                        params[key] = photo_path.as_uri()
                        params["_used_placeholder"] = True

            # 4. Extract 2.5D After Effects depth layers (pixel-aligned 9:16 bg + foreground cutout + luminance)
            from pipeline.media.depth_cutout import extract_depth_layers

            depth_dir = photos_cache_dir / "depth_layers"
            if params.get("photo_a"):
                layers_a = extract_depth_layers(
                    str(params["photo_a"]),
                    depth_dir,
                    f"sc_{idx + 1:02d}_a",
                    target_size=(VIDEO_SPEC.width, VIDEO_SPEC.height),
                    enable_cutout=(tmpl not in {"before_after", "shutter_curtain"}),
                )
                params["photo_a"] = layers_a.bg_uri
                params["luminance_mode"] = layers_a.luminance_mode
                if layers_a.has_cutout and layers_a.fg_uri:
                    params["photo_a_fg"] = layers_a.fg_uri
                    params["fg_top_pct"] = layers_a.fg_top_pct
            if params.get("photo_b"):
                layers_b = extract_depth_layers(
                    str(params["photo_b"]),
                    depth_dir,
                    f"sc_{idx + 1:02d}_b",
                    target_size=(VIDEO_SPEC.width, VIDEO_SPEC.height),
                    enable_cutout=False,
                )
                params["photo_b"] = layers_b.bg_uri

    def produce(
        self,
        *,
        video_id: str,
        script: ScriptDocument,
        work_dir: Path,
    ) -> dict[str, str]:
        self.guardrails.assert_system_enabled()
        work_dir.mkdir(parents=True, exist_ok=True)

        # 1. Synthesize natural neural TTS + exact word-level timestamps.json
        tts_result = synthesize_voiceover(
            text=script.full_narration_en,
            output_dir=work_dir,
            settings=self.settings,
            guardrails=self.guardrails,
            video_id=video_id,
        )

        # Anchor end strictly to the LAST SPOKEN WORD (+0.12s breath) to strip edge-tts trailing silence for a true seamless loop!
        spoken_end_sec = tts_result.words[-1].end_sec if tts_result.words else tts_result.duration_sec
        total_duration_sec = round(
            VOICE_START_OFFSET_SEC + spoken_end_sec + OUTRO_TAIL_SEC, 3
        )
        total_duration_sec = max(VIDEO_SPEC.min_duration_sec + 0.2, total_duration_sec)
        total_frames = int(math.ceil(total_duration_sec * VIDEO_SPEC.fps))
        exact_duration_sec = round(total_frames / VIDEO_SPEC.fps, 4)

        # 2. Build deterministic render manifest synced to exact timestamps
        phrases, segment_spans = build_caption_phrases(
            segments=script.caption_segments,
            words=tts_result.words,
            voice_offset_sec=VOICE_START_OFFSET_SEC,
        )
        scene_timeline = build_scene_timeline(script, segment_spans, exact_duration_sec)
        self._attach_editorial_photos(scene_timeline, script=script, work_dir=work_dir, video_id=video_id)
        transition_times = [float(sc["start_sec"]) for sc in scene_timeline[1:]]

        # 3. Mix narration + music + procedural cut SFX with vocal ducking & -14 LUFS master
        master_wav, music_origin = mix_and_master_audio(
            voice_wav=tts_result.audio_path,
            music_dir=self.settings.assets_dir / "music",
            output_wav=work_dir / "audio_master_48k.wav",
            total_duration_sec=exact_duration_sec,
            voice_offset_sec=VOICE_START_OFFSET_SEC,
            transition_times=transition_times,
        )

        manifest = {
            "video_id": video_id,
            "brand_name": self.settings.brand_name,
            "fps": VIDEO_SPEC.fps,
            "total_frames": total_frames,
            "duration_sec": exact_duration_sec,
            "tts_provider": tts_result.provider,
            "tts_voice": tts_result.voice_id,
            "music_origin": music_origin,
            "scenes": scene_timeline,
            "caption_phrases": phrases,
        }
        manifest_path = work_dir / "render_manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        # 4. Deterministic Playwright -> FFmpeg MP4 render + cover frame + caption bboxes
        output_mp4 = work_dir / "video.mp4"
        cover_png = work_dir / "cover.png"
        bboxes_json = work_dir / "caption_bboxes.json"
        render_stats = render_video_deterministic(
            manifest=manifest,
            mastered_audio_wav=master_wav,
            output_mp4=output_mp4,
            cover_png=cover_png,
            bboxes_json=bboxes_json,
        )

        # 5. Export clean i18n-ready metadata & subtitle bundle
        metadata_bundle = {
            "video_id": video_id,
            "topic_id": script.topic_id,
            "title": script.title,
            "language": script.language,
            "duration_sec": exact_duration_sec,
            "tts_provider": tts_result.provider,
            "tts_voice": tts_result.voice_id,
            "music_origin": music_origin,
            "render_stats": render_stats,
            "platform_metadata": script.metadata.model_dump(mode="json"),
            "caption_segments_i18n": [s.model_dump(mode="json") for s in script.caption_segments],
            "source_urls": [s.model_dump(mode="json") for s in script.source_urls],
        }
        metadata_path = work_dir / "metadata.json"
        metadata_path.write_text(json.dumps(metadata_bundle, indent=2), encoding="utf-8")

        return {
            "mp4": str(output_mp4),
            "cover": str(cover_png),
            "audio_raw": str(tts_result.audio_path),
            "audio_master": str(master_wav),
            "timestamps": str(tts_result.timestamps_path),
            "caption_bboxes": str(bboxes_json),
            "manifest": str(manifest_path),
            "metadata": str(metadata_path),
        }
