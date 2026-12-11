"""End-to-end 16:9 long-form YouTube photography documentary orchestrator ($0.00/mo)."""

from __future__ import annotations

import json
import logging
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from pipeline.agents.qa import _check_moov_before_mdat, _parse_fps
from pipeline.config import VIDEO_SPEC, PipelineSettings
from pipeline.longform.models import LongFormScript, LongFormTopic
from pipeline.longform.render import (
    align_chapters_to_words,
    flatten_beats,
    build_ass_subtitles,
    format_youtube_chapters,
    render_longform_video,
    render_plates_and_thumbnail,
)
from pipeline.longform.research import LongFormResearcher, fetch_wikimedia_archival_image
from pipeline.longform.script import LongFormScriptAgent
from pipeline.ops.alerts import AlertManager
from pipeline.ops.guardrails import Guardrails
from pipeline.publishers.youtube import YouTubePublisher
from pipeline.render.audio_mix import measure_loudness, mix_and_master_audio
from pipeline.state.models import utc_now
from pipeline.state.store import StateStore, create_state_store
from pipeline.tts.base import synthesize_voiceover

logger = logging.getLogger(__name__)

LONGFORM_VOICE_OFFSET_SEC = 0.45
LONGFORM_OUTRO_TAIL_SEC = 2.0


def build_youtube_description(topic: LongFormTopic, script: LongFormScript, brand_name: str) -> str:
    """Build SEO-rich YouTube documentary description with exact 00:00 chapters & archival attributions."""
    chapters_block = format_youtube_chapters(script.chapters)

    attributions: list[str] = []
    seen_urls: set[str] = set()
    for ch in script.chapters:
        beat_imgs = [b.image for b in ch.beats if b.image] or ([ch.image] if ch.image else [])
        for img in beat_imgs:
            if img and img.source_url and img.source_url not in seen_urls:
                seen_urls.add(img.source_url)
                attributions.append(f"- Ch. {ch.chapter_num}: {img.title} ({img.attribution}) — {img.source_url}")

    sources: list[str] = []
    for s in script.source_urls:
        sources.append(f"- {s.title}: {s.url}")

    parts = [
        script.youtube_description_intro.strip(),
        "",
        "CHAPTERS",
        chapters_block,
        "",
        f"About {brand_name}: We explore the history of photography, iconic photographers, and the visual physics that shape how we see.",
    ]
    if sources:
        parts.extend(["", "FURTHER READING", *sources])
    if attributions:
        parts.extend(["", "ARCHIVAL PHOTOGRAPHY CREDITS (Public Domain / Wikimedia Commons)", *attributions])

    tags_line = " ".join(f"#{t.lower().replace(' ', '')}" for t in script.youtube_tags[:6])
    parts.extend(["", tags_line])
    return "\n".join(parts).strip()


def verify_longform_qa(mp4_path: Path, thumbnail_jpg: Path, *, avg_beat_sec: float | None = None) -> dict[str, Any]:
    """Run automated technical QA on 16:9 documentary MP4 & 1280x720 thumbnail."""
    checks: list[dict[str, Any]] = []
    if not mp4_path.exists():
        return {"passed": False, "checks": [{"name": "media_specs", "passed": False, "details": "MP4 missing"}]}

    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_streams",
        "-show_format",
        str(mp4_path),
    ]
    probe = json.loads(subprocess.check_output(cmd, text=True))
    v_stream = next((s for s in probe["streams"] if s["codec_type"] == "video"), None)
    a_stream = next((s for s in probe["streams"] if s["codec_type"] == "audio"), None)

    issues: list[str] = []
    metrics: dict[str, Any] = {}
    if not v_stream or not a_stream:
        issues.append("Missing video or audio stream")
    else:
        width = int(v_stream["width"])
        height = int(v_stream["height"])
        fps = _parse_fps(v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate", "0/1"))
        pix_fmt = str(v_stream.get("pix_fmt", ""))
        v_codec = str(v_stream.get("codec_name", ""))
        a_codec = str(a_stream.get("codec_name", ""))
        sample_rate = int(a_stream.get("sample_rate", 0))
        duration = float(probe["format"]["duration"])
        faststart = _check_moov_before_mdat(mp4_path)

        if (width, height) != (1920, 1080):
            issues.append(f"resolution {width}x{height} != 1920x1080")
        if abs(fps - 30.0) > 0.12:
            issues.append(f"fps {fps:.2f} != 30.0")
        if not (90.0 <= duration <= 720.0):
            issues.append(f"duration {duration:.1f}s outside 90–720s long-form window")
        if v_codec != "h264" or pix_fmt not in {"yuv420p", "yuvj420p"}:
            issues.append(f"codec/pix_fmt {v_codec}/{pix_fmt} != h264/yuv420p")
        if a_codec != "aac" or sample_rate != VIDEO_SPEC.audio_sample_rate:
            issues.append(f"audio {a_codec}@{sample_rate}Hz != aac@48000Hz")
        if not faststart:
            issues.append("faststart moov-before-mdat missing")
        metrics = {
            "width": width,
            "height": height,
            "fps": round(fps, 3),
            "duration_sec": round(duration, 2),
            "video_codec": v_codec,
            "pix_fmt": pix_fmt,
            "audio_codec": a_codec,
            "sample_rate": sample_rate,
            "faststart": faststart,
            "size_mb": round(mp4_path.stat().st_size / (1024 * 1024), 2),
        }

    checks.append({"name": "media_specs_16x9", "passed": not issues, "details": "OK" if not issues else "; ".join(issues), "metrics": metrics})

    # Loudness check (-16 to -12 LUFS)
    loud = measure_loudness(mp4_path)
    lufs = loud["input_i"]
    tp = loud["input_tp"]
    l_issues: list[str] = []
    if not (VIDEO_SPEC.lufs_min <= lufs <= VIDEO_SPEC.lufs_max):
        l_issues.append(f"loudness {lufs:.2f} LUFS outside [{VIDEO_SPEC.lufs_min}, {VIDEO_SPEC.lufs_max}]")
    if tp > VIDEO_SPEC.max_true_peak_dbtp:
        l_issues.append(f"true peak {tp:.2f} dBTP > {VIDEO_SPEC.max_true_peak_dbtp}")
    checks.append({
        "name": "audio_loudness",
        "passed": not l_issues,
        "details": "OK" if not l_issues else "; ".join(l_issues),
        "metrics": {"integrated_lufs": round(lufs, 2), "true_peak_dbtp": round(tp, 2)},
    })

    # Thumbnail check (< 2 MB JPEG for YouTube API)
    t_issues: list[str] = []
    t_size = thumbnail_jpg.stat().st_size if thumbnail_jpg.exists() else 0
    if not thumbnail_jpg.exists() or t_size < 10_000:
        t_issues.append("thumbnail.jpg missing or empty")
    elif t_size > 2 * 1024 * 1024:
        t_issues.append(f"thumbnail.jpg exceeds 2MB limit ({t_size} bytes)")
    checks.append({
        "name": "thumbnail_spec",
        "passed": not t_issues,
        "details": "OK" if not t_issues else "; ".join(t_issues),
        "metrics": {"size_kb": round(t_size / 1024, 1)},
    })

    if avg_beat_sec is not None:
        pacing_ok = avg_beat_sec <= 11.5
        checks.append({
            "name": "visual_pacing",
            "passed": pacing_ok,
            "details": "OK" if pacing_ok else f"Average visual beat {avg_beat_sec:.1f}s exceeds 11.5s retention target",
            "metrics": {"avg_beat_sec": round(avg_beat_sec, 2)},
        })

    passed = all(c["passed"] for c in checks)
    return {"passed": passed, "checks": checks}


class LongFormOrchestrator:
    def __init__(self, settings: PipelineSettings, store: StateStore | None = None) -> None:
        self.settings = settings
        self.store = store or create_state_store(settings)
        self.alerts = AlertManager(settings, self.store)
        self.guardrails = Guardrails(settings, self.store, self.alerts)
        self.data_dir = settings.local_data_dir
        self.researcher = LongFormResearcher(settings, self.guardrails, self.data_dir)
        self.script_agent = LongFormScriptAgent(settings, self.guardrails)
        self.youtube = YouTubePublisher(settings)
        self.videos_file = self.data_dir / "longform_videos.json"
        self._tz = ZoneInfo(settings.timezone)

    def _load_videos(self) -> dict[str, dict[str, Any]]:
        if not self.videos_file.exists():
            return {}
        return json.loads(self.videos_file.read_text(encoding="utf-8"))

    def _save_videos(self, records: dict[str, dict[str, Any]]) -> None:
        self.videos_file.parent.mkdir(parents=True, exist_ok=True)
        self.videos_file.write_text(json.dumps(records, indent=2, default=str), encoding="utf-8")

    def run(self) -> dict[str, Any]:
        self.guardrails.assert_system_enabled()

        topic = self.researcher.get_next_topic()
        date_prefix = datetime.now(self._tz).strftime("%Y%m%d")
        video_id = f"lf_{date_prefix}_{topic.topic_id[:10]}"

        records = self._load_videos()
        existing = records.get(video_id)
        if existing and existing.get("status") == "PUBLISHED":
            logger.info("Long-form documentary %s already PUBLISHED; exiting idempotently.", video_id)
            return existing

        work_dir = self.settings.output_dir / video_id
        work_dir.mkdir(parents=True, exist_ok=True)
        archival_dir = work_dir / "archival_images"

        # 1. Generate 5-chapter documentary script
        logger.info("Generating long-form documentary script for: %s", topic.title)
        script = self.script_agent.generate(topic)

        # 2. Generate bespoke script-matched AI visuals per beat via Cloudflare FLUX.1-schnell ($0.00), fallback to Wikimedia
        from pipeline.longform.models import ArchivalImage
        from pipeline.media.image_gen import generate_scene_image
        from pipeline.media.photo_fetcher import fetch_topic_photo

        used_urls: set[str] = set()
        gemini_key = self.settings.resolve_secret("gemini_api_key")
        cf_id = self.settings.resolve_secret("cloudflare_account_id")
        cf_tok = self.settings.resolve_secret("cloudflare_api_token")
        hf_tok = self.settings.resolve_secret("hf_token")
        beat_counter = 0
        for idx, ch in enumerate(script.chapters):
            beats = ch.beats or []
            for b_idx, beat in enumerate(beats):
                beat_counter += 1
                query = beat.photo_query or ch.wikimedia_query or topic.title
                scene_prompt = (
                    f"{query}, depicting {beat.headline or ch.heading} ({topic.era})"
                    if len(query.split()) < 8
                    else query
                )
                generated = generate_scene_image(
                    scene_prompt,
                    archival_dir,
                    f"beat_{beat_counter:02d}_gen",
                    cloudflare_account_id=cf_id,
                    cloudflare_api_token=cf_tok,
                    hf_token=hf_tok,
                    style_hint="historical" if topic.subject_type in {"history", "photographer"} else "editorial",
                )
                if generated is not None:
                    img_obj = ArchivalImage(
                        local_path=generated.local_path,
                        source_url="",
                        title=beat.headline or ch.heading,
                        attribution=generated.attribution,
                    )
                    beat.image = img_obj
                    if b_idx == 0:
                        ch.image = img_obj
                    logger.info(
                        "Beat %02d (Ch.%d %s) GENERATED via %s",
                        beat_counter,
                        ch.chapter_num,
                        beat.beat_style,
                        generated.provider,
                    )
                    continue

                fetched = fetch_topic_photo(
                    query,
                    archival_dir,
                    f"beat_{beat_counter:02d}",
                    used_urls=used_urls,
                    prefer=beat.prefer_source if beat.prefer_source == "wikimedia" else "wikimedia_qi",
                    orientation="wide",
                    allow_historical_engraving=(beat.prefer_source == "wikimedia"),
                    scene_context=f"{topic.title} — {beat.headline or ch.heading} ({query})",
                    gemini_api_key=gemini_key,
                )
                if fetched is not None:
                    img_obj = ArchivalImage(
                        local_path=fetched.local_path,
                        source_url=fetched.source_url,
                        title=fetched.title,
                        attribution=fetched.attribution,
                    )
                    beat.image = img_obj
                    if b_idx == 0:
                        ch.image = img_obj
                    logger.info(
                        "Beat %02d (Ch.%d %s) fetched via %s: %s",
                        beat_counter,
                        ch.chapter_num,
                        beat.beat_style,
                        fetched.provider,
                        fetched.title,
                    )
                else:
                    logger.info("Beat %02d fallback photo (%r)", beat_counter, query)

        # 3. Synthesize 48kHz neural narration + exact word-level timestamps.json
        tts_result = synthesize_voiceover(
            text=script.full_narration,
            output_dir=work_dir,
            settings=self.settings,
            guardrails=self.guardrails,
            video_id=video_id,
        )
        total_duration_sec = round(LONGFORM_VOICE_OFFSET_SEC + tts_result.duration_sec + LONGFORM_OUTRO_TAIL_SEC, 3)

        # 4. Align chapters to exact spoken word timestamps (for video cuts + YouTube 00:00 chapters)
        align_chapters_to_words(
            chapters=script.chapters,
            words=tts_result.words,
            voice_offset_sec=LONGFORM_VOICE_OFFSET_SEC,
            total_duration_sec=total_duration_sec,
        )

        # 5. Mix vocal-ducked ambient bed + subtle beat-cut SFX mastered to -14.0 LUFS
        beat_cuts = [b.start_sec for _ch, b in flatten_beats(script.chapters)[1:]]
        mastered_audio = work_dir / "audio_master.wav"
        _, music_origin = mix_and_master_audio(
            voice_wav=tts_result.audio_path,
            music_dir=self.settings.assets_dir / "music",
            output_wav=mastered_audio,
            total_duration_sec=total_duration_sec,
            voice_offset_sec=LONGFORM_VOICE_OFFSET_SEC,
            transition_times=beat_cuts,
        )

        # 6. Build word-synced .ass editorial subtitles
        subtitles_ass = work_dir / "subtitles.ass"
        build_ass_subtitles(
            words=tts_result.words,
            output_ass=subtitles_ass,
            voice_offset_sec=LONGFORM_VOICE_OFFSET_SEC,
        )

        # 7. Render 5x 1920x1080 Vox plates + 1280x720 YouTube thumbnail
        plate_paths, thumb_png, thumb_jpg = render_plates_and_thumbnail(
            topic=topic,
            script=script,
            work_dir=work_dir,
            assets_dir=self.settings.assets_dir,
        )

        # 8. Assemble 1920x1080 H.264 MP4 with slow gallery pan, xfade dissolves & burned captions
        output_mp4 = work_dir / "video.mp4"
        render_stats = render_longform_video(
            plate_paths=plate_paths,
            chapters=script.chapters,
            subtitles_ass=subtitles_ass,
            mastered_audio_wav=mastered_audio,
            output_mp4=output_mp4,
            fps=VIDEO_SPEC.fps,
        )

        # 9. Automated technical QA
        qa_report = verify_longform_qa(output_mp4, thumb_jpg, avg_beat_sec=render_stats.get('avg_beat_sec'))
        qa_path = work_dir / "qa_report.json"
        qa_path.write_text(json.dumps(qa_report, indent=2), encoding="utf-8")

        description = build_youtube_description(topic, script, self.settings.brand_name)
        metadata_payload = {
            "video_id": video_id,
            "topic_id": topic.topic_id,
            "youtube_title": script.youtube_title,
            "youtube_description": description,
            "youtube_tags": script.youtube_tags,
            "chapters": [
                {"chapter_num": ch.chapter_num, "heading": ch.heading, "start_sec": ch.start_sec, "end_sec": ch.end_sec}
                for ch in script.chapters
            ],
            "tts_provider": tts_result.provider,
            "music_origin": music_origin,
            "render_stats": render_stats,
        }
        metadata_path = work_dir / "metadata.json"
        metadata_path.write_text(json.dumps(metadata_payload, indent=2), encoding="utf-8")

        if not qa_report["passed"]:
            self.alerts.send(
                severity="CRITICAL",
                category="QA_EXHAUSTED",
                message=f"Long-form QA failed for {video_id}: {qa_report['checks']}",
                video_id=video_id,
            )
            record = {
                "video_id": video_id,
                "topic_id": topic.topic_id,
                "title": script.youtube_title,
                "status": "QA_FAILED",
                "qa_report": qa_report,
                "updated_at": utc_now().isoformat(),
            }
            records[video_id] = record
            self._save_videos(records)
            return record

        # 10. Publish live to YouTube (or save dry-run plan)
        publish_result: dict[str, Any]
        status: str
        if self.settings.dry_run:
            plan_path = work_dir / "publish_dry_run_plan.json"
            publish_result = {
                "mode": "dry_run",
                "platform": "youtube_longform",
                "title": script.youtube_title,
                "description": description,
                "tags": script.youtube_tags,
                "video_mp4": str(output_mp4),
                "thumbnail_jpg": str(thumb_jpg),
                "containsSyntheticMedia": self.settings.ai_disclosure_enabled,
            }
            plan_path.write_text(json.dumps(publish_result, indent=2), encoding="utf-8")
            status = "DRY_RUN_COMPLETE"
            logger.info("Long-form dry-run complete: %s (%.1fs)", output_mp4, render_stats["duration_sec"])
        else:
            has_yt = bool(
                self.settings.resolve_secret("youtube_client_id")
                and self.settings.resolve_secret("youtube_client_secret")
                and self.settings.resolve_secret("youtube_refresh_token")
            )
            if not has_yt:
                raise RuntimeError("Missing YouTube OAuth credentials for live long-form publishing.")
            publish_result = self.youtube.publish_longform(
                video_path=output_mp4,
                title=script.youtube_title,
                description=description,
                tags=script.youtube_tags,
                ai_disclosure_enabled=self.settings.ai_disclosure_enabled,
                thumbnail_path=thumb_jpg,
            )
            status = "PUBLISHED"
            self.researcher.mark_produced(topic.topic_id)
            self.alerts.send(
                severity="INFO",
                category="PUBLISH_FAILURE",  # Reuses alert channel cleanly for publish notification log
                message=(
                    f"Long-form documentary published to YouTube!\n"
                    f"Title: {script.youtube_title}\n"
                    f"URL: {publish_result['url']}\n"
                    f"Custom Thumbnail Applied: {publish_result['thumbnail_applied']}"
                ),
                video_id=video_id,
            )

        record = {
            "video_id": video_id,
            "topic_id": topic.topic_id,
            "title": script.youtube_title,
            "status": status,
            "duration_sec": render_stats["duration_sec"],
            "qa_passed": True,
            "publish_result": publish_result,
            "artifacts": {
                "mp4": str(output_mp4),
                "thumbnail_png": str(thumb_png),
                "thumbnail_jpg": str(thumb_jpg),
                "subtitles_ass": str(subtitles_ass),
                "qa_report": str(qa_path),
                "metadata": str(metadata_path),
            },
            "updated_at": utc_now().isoformat(),
        }
        records[video_id] = record
        self._save_videos(records)
        return record
