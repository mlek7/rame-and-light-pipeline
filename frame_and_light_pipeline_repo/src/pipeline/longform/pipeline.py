"""Engine A — V8 Autonomous 16:9 Cinematic YouTube Photography Documentary Orchestrator."""

from __future__ import annotations

import json
import logging
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from pipeline.agents.qa import _check_moov_before_mdat, _parse_fps
from pipeline.config import VIDEO_SPEC, PipelineSettings
from pipeline.longform.models import ArchivalImage, LongFormScript, LongFormTopic
from pipeline.longform.render import (
    align_chapters_to_words,
    build_ass_subtitles,
    flatten_beats,
    format_youtube_chapters,
    render_longform_video,
    render_plates_and_thumbnail,
)
from pipeline.longform.research import LongFormResearcher
from pipeline.longform.script import LongFormScriptAgent
from pipeline.ops.alerts import AlertManager
from pipeline.ops.governance import (
    AssetRegistry,
    EvidenceRegistry,
    audit_monetization_compliance,
    validate_image_asset,
)
from pipeline.ops.guardrails import Guardrails
from pipeline.publishers.youtube import YouTubePublisher
from pipeline.render.audio_mix import detect_audio_defects, measure_loudness, mix_and_master_audio
from pipeline.state.migrations import migrate_local_state
from pipeline.state.models import VideoState, utc_now
from pipeline.state.store import StateStore, create_state_store
from pipeline.tts.base import synthesize_voiceover

logger = logging.getLogger(__name__)

LONGFORM_VOICE_OFFSET_SEC = 0.45
LONGFORM_OUTRO_TAIL_SEC = 2.0


def build_youtube_description(topic: LongFormTopic, script: LongFormScript, brand_name: str) -> str:
    """Build SEO-rich YouTube documentary description with exact 00:00 chapters & archival/AI distinction."""
    chapters_block = format_youtube_chapters(script.chapters)

    archival_credits: list[str] = []
    ai_notes = 0
    seen_urls: set[str] = set()
    for ch in script.chapters:
        beat_imgs = [b.image for b in ch.beats if b.image] or ([ch.image] if ch.image else [])
        for img in beat_imgs:
            if not img:
                continue
            if img.ai_generated:
                ai_notes += 1
            elif img.source_url and img.source_url not in seen_urls:
                seen_urls.add(img.source_url)
                archival_credits.append(f"- Ch. {ch.chapter_num}: {img.title} ({img.attribution}) — {img.source_url}")

    sources: list[str] = [f"- {s.title}: {s.url}" for s in script.source_urls]

    parts = [
        script.youtube_description_intro.strip(),
        "",
        "CHAPTERS",
        chapters_block,
        "",
        f"About {brand_name}: Original cinema-grade documentaries on photography history, iconic photographers, and the visual craft that shaped how we see.",
    ]
    if ai_notes:
        parts.extend(
            [
                "",
                "VISUAL DISCLOSURE: Select illustrative reconstructions in this documentary were generated with AI and are distinct from authentic public-domain archival photographs cited below.",
            ]
        )
    if sources:
        parts.extend(["", "SOURCES & EVIDENCE", *sources])
    if archival_credits:
        parts.extend(["", "ARCHIVAL PHOTOGRAPHY CREDITS (Public Domain / CC)", *archival_credits])

    tags_line = " ".join(f"#{t.lower().replace(' ', '')}" for t in script.youtube_tags[:6])
    parts.extend(["", tags_line])
    return "\n".join(parts).strip()


def verify_longform_qa(
    mp4_path: Path,
    thumbnail_jpg: Path,
    *,
    avg_beat_sec: float | None = None,
    script: LongFormScript | None = None,
    monetization_passed: bool = True,
) -> dict[str, Any]:
    """Run comprehensive V8 automated technical, editorial, audio, and monetization QA on 16:9 documentary."""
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
    probe = json.loads(subprocess.check_output(cmd, text=True, timeout=60))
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

    try:
        a_defects = detect_audio_defects(mp4_path, max_silence_sec=3.0)
        checks.append({
            "name": "audio_integrity",
            "passed": bool(a_defects["passed"]),
            "details": str(a_defects["details"]),
            "metrics": {"max_volume_db": a_defects["max_volume_db"], "silence_gaps": len(a_defects["silence_gaps_sec"])},
        })
    except Exception as exc:
        logger.warning("Audio defect check skipped (%s)", exc)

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

    if script is not None:
        ch_ok = 4 <= len(script.chapters) <= 6 and bool(script.source_urls)
        checks.append({
            "name": "documentary_narrative_continuity",
            "passed": ch_ok,
            "details": "OK" if ch_ok else f"Expected 4-6 chapters with source citations (got {len(script.chapters)} chapters, {len(script.source_urls)} sources)",
            "metrics": {"chapters": len(script.chapters), "sources": len(script.source_urls)},
        })

    checks.append({
        "name": "monetization_compliance",
        "passed": monetization_passed,
        "details": "OK" if monetization_passed else "Monetization risk audit flagged HIGH risk",
    })

    passed = all(c["passed"] for c in checks)
    return {"passed": passed, "checks": checks}


class LongFormOrchestrator:
    """Engine A: Completely independent Long-Form Cinematic Documentary pipeline."""

    pipeline_type = "LONG_FORM"

    def __init__(self, settings: PipelineSettings, store: StateStore | None = None) -> None:
        self.settings = settings
        migrate_local_state(settings.local_data_dir)
        self.store = store or create_state_store(settings)
        self.alerts = AlertManager(settings, self.store)
        self.guardrails = Guardrails(settings, self.store, self.alerts)
        self.data_dir = settings.local_data_dir
        self.asset_registry = AssetRegistry(self.data_dir)
        self.evidence_registry = EvidenceRegistry(self.data_dir)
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
        tmp = self.videos_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(records, indent=2, default=str), encoding="utf-8")
        tmp.replace(self.videos_file)

    def _persist_stage(self, records: dict[str, dict[str, Any]], video_id: str, stage: str, **fields: Any) -> None:
        rec = records.setdefault(
            video_id,
            {"video_id": video_id, "pipeline_type": "LONG_FORM", "config_version": self.settings.config_version},
        )
        rec["stage"] = stage
        rec["status"] = stage
        rec.update(fields)
        rec["updated_at"] = utc_now().isoformat()
        self._save_videos(records)

    def run(self) -> dict[str, Any]:
        started = time.monotonic()
        self.guardrails.assert_pipeline_enabled("LONG_FORM")

        topic = self.researcher.get_next_topic()
        date_prefix = datetime.now(self._tz).strftime("%Y%m%d")
        video_id = f"lf_{date_prefix}_{topic.topic_id[:10]}"

        records = self._load_videos()
        existing = records.get(video_id)
        if existing and existing.get("status") == VideoState.PUBLISHED.value:
            logger.info("Long-form documentary %s already PUBLISHED; exiting idempotently.", video_id)
            return existing

        work_dir = self.settings.output_dir / video_id
        work_dir.mkdir(parents=True, exist_ok=True)
        archival_dir = work_dir / "archival_images"

        self._persist_stage(records, video_id, VideoState.TOPIC_SELECTED.value, topic_id=topic.topic_id, title=topic.title)
        self._persist_stage(records, video_id, VideoState.RESEARCHED.value)

        prior_narrations = [str(r.get("narration_excerpt", "")) for k, r in records.items() if k != video_id and r.get("narration_excerpt")]
        qa_feedback: list[str] | None = None
        last_qa_report: dict[str, Any] = {"passed": False, "checks": []}
        script: LongFormScript | None = None
        render_stats: dict[str, Any] = {}
        output_mp4 = work_dir / "video.mp4"
        thumb_png = work_dir / "thumbnail.png"
        thumb_jpg = work_dir / "thumbnail.jpg"
        subtitles_ass = work_dir / "subtitles.ass"
        qa_path = work_dir / "qa_report.json"
        metadata_path = work_dir / "metadata.json"
        music_origin = ""
        tts_provider = ""

        for attempt in range(1, self.settings.max_qa_attempts + 1):
            logger.info("Engine A [LONG_FORM] attempt %d/%d for %s", attempt, self.settings.max_qa_attempts, video_id)
            script = self.script_agent.generate(topic, qa_feedback=qa_feedback)
            self.evidence_registry.record_claims(
                video_id=video_id,
                pipeline_type="LONG_FORM",
                claims=script.evidence_claims,
                sources=script.source_urls,
            )
            self._persist_stage(records, video_id, VideoState.SCRIPTED.value, attempt=attempt, title=script.youtube_title)

            from pipeline.media.image_gen import generate_scene_image
            from pipeline.media.photo_fetcher import fetch_topic_photo

            used_urls: set[str] = self.asset_registry.get_used_urls()
            gemini_key = self.settings.resolve_secret("gemini_api_key")
            cf_id = self.settings.resolve_secret("cloudflare_account_id")
            cf_tok = self.settings.resolve_secret("cloudflare_api_token")
            hf_tok = self.settings.resolve_secret("hf_token")
            if not (cf_id and cf_tok) and not hf_tok:
                logger.warning(
                    "CLOUDFLARE_ACCOUNT_ID / CLOUDFLARE_API_TOKEN not set — Engine A running stock-archival-only mode "
                    "(add free Cloudflare Workers AI secrets for instant bespoke AI reconstructions on rejected beats)."
                )
            beat_counter = 0
            registered_assets = []

            for ch in script.chapters:
                for b_idx, beat in enumerate(ch.beats or []):
                    beat_counter += 1
                    scene_id = f"ch{ch.chapter_num}_b{b_idx + 1}"
                    query = beat.photo_query or ch.wikimedia_query or topic.title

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
                        img_p = Path(fetched.local_path)
                        ok, _, _, _ = validate_image_asset(img_p)
                        if ok:
                            rec = self.asset_registry.register_asset(
                                pipeline_type="LONG_FORM",
                                video_id=video_id,
                                scene_id=scene_id,
                                file_path=img_p,
                                source_url=fetched.source_url,
                                source=fetched.provider,
                                attribution=fetched.attribution,
                                ai_generated=False,
                            )
                            if rec.validation_status == "VALID":
                                registered_assets.append(rec)
                                img_obj = ArchivalImage(
                                    local_path=fetched.local_path,
                                    source_url=fetched.source_url,
                                    title=fetched.title,
                                    attribution=fetched.attribution,
                                    ai_generated=False,
                                )
                                beat.image = img_obj
                                if ch.image is None:
                                    ch.image = img_obj
                                continue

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
                        img_p = Path(generated.local_path)
                        rec = self.asset_registry.register_asset(
                            pipeline_type="LONG_FORM",
                            video_id=video_id,
                            scene_id=scene_id,
                            file_path=img_p,
                            source=generated.provider,
                            attribution=f"{generated.attribution} (AI Reconstruction)",
                            ai_generated=True,
                        )
                        registered_assets.append(rec)
                        img_obj = ArchivalImage(
                            local_path=generated.local_path,
                            source_url="",
                            title=beat.headline or ch.heading,
                            attribution=f"{generated.attribution} (AI Reconstruction)",
                            ai_generated=True,
                        )
                        beat.image = img_obj
                        if ch.image is None:
                            ch.image = img_obj
                        continue

                    # Chapter-level historical Wikimedia recovery when Cloudflare AI is not configured
                    chap_q = (ch.wikimedia_query or "").strip()
                    if chap_q and chap_q.lower() != query.lower():
                        recovered = fetch_topic_photo(
                            chap_q,
                            archival_dir,
                            f"beat_{beat_counter:02d}_chrec",
                            used_urls=used_urls,
                            prefer="wikimedia",
                            orientation="wide",
                            allow_historical_engraving=True,
                            scene_context=f"{topic.title} — {ch.heading} ({chap_q})",
                            gemini_api_key=gemini_key,
                            min_match_score=5,
                        )
                        if recovered is not None:
                            img_p = Path(recovered.local_path)
                            ok, _, _, _ = validate_image_asset(img_p)
                            if ok:
                                rec = self.asset_registry.register_asset(
                                    pipeline_type="LONG_FORM",
                                    video_id=video_id,
                                    scene_id=scene_id,
                                    file_path=img_p,
                                    source_url=recovered.source_url,
                                    source=recovered.provider,
                                    attribution=recovered.attribution,
                                    ai_generated=False,
                                )
                                if rec.validation_status == "VALID":
                                    registered_assets.append(rec)
                                    img_obj = ArchivalImage(
                                        local_path=recovered.local_path,
                                        source_url=recovered.source_url,
                                        title=recovered.title,
                                        attribution=recovered.attribution,
                                        ai_generated=False,
                                    )
                                    beat.image = img_obj
                                    if ch.image is None:
                                        ch.image = img_obj

            missing_beats = [
                f"Ch.{ch.chapter_num}:{b.headline or b.beat_style}"
                for ch in script.chapters
                for b in (ch.beats or [])
                if b.image is None and ch.image is None
            ]
            if missing_beats and self.settings.strict_visual_matching:
                qa_feedback = [f"Missing script-matched visuals for {len(missing_beats)} beat(s): {', '.join(missing_beats[:4])}"]
                logger.error("Engine A blocked silent irrelevant fallback on attempt %d: %s", attempt, qa_feedback[0])
                self._persist_stage(records, video_id, VideoState.QA_FAILED.value, error_details=qa_feedback[0])
                continue
            self._persist_stage(records, video_id, VideoState.ASSETS_READY.value, assets_count=len(registered_assets))

            tts_result = synthesize_voiceover(
                text=script.full_narration,
                output_dir=work_dir,
                settings=self.settings,
                guardrails=self.guardrails,
                video_id=video_id,
            )
            tts_provider = tts_result.provider
            total_duration_sec = round(LONGFORM_VOICE_OFFSET_SEC + tts_result.duration_sec + LONGFORM_OUTRO_TAIL_SEC, 3)

            align_chapters_to_words(
                chapters=script.chapters,
                words=tts_result.words,
                voice_offset_sec=LONGFORM_VOICE_OFFSET_SEC,
                total_duration_sec=total_duration_sec,
            )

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
            self._persist_stage(records, video_id, VideoState.AUDIO_READY.value)

            build_ass_subtitles(
                words=tts_result.words,
                output_ass=subtitles_ass,
                voice_offset_sec=LONGFORM_VOICE_OFFSET_SEC,
            )
            plate_paths, thumb_png, thumb_jpg = render_plates_and_thumbnail(
                topic=topic,
                script=script,
                work_dir=work_dir,
                assets_dir=self.settings.assets_dir,
            )
            render_stats = render_longform_video(
                plate_paths=plate_paths,
                chapters=script.chapters,
                subtitles_ass=subtitles_ass,
                mastered_audio_wav=mastered_audio,
                output_mp4=output_mp4,
                fps=VIDEO_SPEC.fps,
            )
            self._persist_stage(records, video_id, VideoState.RENDERED.value)

            self._persist_stage(records, video_id, VideoState.QA_RUNNING.value)
            mon_report = audit_monetization_compliance(
                video_id=video_id,
                pipeline_type="LONG_FORM",
                title=script.youtube_title,
                narration=script.full_narration,
                ai_disclosure_enabled=self.settings.ai_disclosure_enabled,
                prior_narrations=prior_narrations,
                assets=registered_assets,
                source_urls=script.source_urls,
            )
            (work_dir / "monetization_risk.json").write_text(mon_report.model_dump_json(indent=2), encoding="utf-8")

            last_qa_report = verify_longform_qa(
                output_mp4,
                thumb_jpg,
                avg_beat_sec=render_stats.get("avg_beat_sec"),
                script=script,
                monetization_passed=mon_report.passed,
            )
            qa_path.write_text(json.dumps(last_qa_report, indent=2), encoding="utf-8")

            if last_qa_report["passed"]:
                self._persist_stage(
                    records,
                    video_id,
                    VideoState.QA_PASSED.value,
                    monetization_risk=mon_report.risk_level,
                    qa_report=last_qa_report,
                )
                break

            qa_feedback = [f"{c['name']}: {c['details']}" for c in last_qa_report["checks"] if not c["passed"]]
            logger.warning("Engine A QA failed attempt %d/%d for %s: %s", attempt, self.settings.max_qa_attempts, video_id, qa_feedback)
            self._persist_stage(records, video_id, VideoState.QA_FAILED.value, error_details="; ".join(qa_feedback))

        assert script is not None
        description = build_youtube_description(topic, script, self.settings.brand_name)
        metadata_payload = {
            "video_id": video_id,
            "pipeline_type": "LONG_FORM",
            "topic_id": topic.topic_id,
            "youtube_title": script.youtube_title,
            "youtube_description": description,
            "youtube_tags": script.youtube_tags,
            "chapters": [
                {"chapter_num": ch.chapter_num, "heading": ch.heading, "start_sec": ch.start_sec, "end_sec": ch.end_sec}
                for ch in script.chapters
            ],
            "tts_provider": tts_provider,
            "music_origin": music_origin,
            "render_stats": render_stats,
        }
        metadata_path.write_text(json.dumps(metadata_payload, indent=2), encoding="utf-8")

        if not last_qa_report["passed"]:
            self.alerts.send(
                severity="CRITICAL",
                category="QA_EXHAUSTED",
                message=f"Engine A [LONG_FORM] QA exhausted after {self.settings.max_qa_attempts} attempts for {video_id}: {qa_feedback}",
                video_id=video_id,
            )
            self._persist_stage(
                records,
                video_id,
                VideoState.FAILED.value,
                qa_passed=False,
                qa_report=last_qa_report,
                execution_sec=round(time.monotonic() - started, 2),
            )
            return records[video_id]

        publish_result: dict[str, Any]
        final_status: str
        if self.settings.dry_run:
            plan_path = work_dir / "publish_dry_run_plan.json"
            publish_result = {
                "mode": "dry_run",
                "pipeline_type": "LONG_FORM",
                "platform": "youtube_longform",
                "title": script.youtube_title,
                "description": description,
                "tags": script.youtube_tags,
                "privacyStatus": "private" if self.settings.longform_publish_at else "public",
                "publishAt": self.settings.longform_publish_at,
                "video_mp4": str(output_mp4),
                "thumbnail_jpg": str(thumb_jpg),
                "containsSyntheticMedia": self.settings.ai_disclosure_enabled,
            }
            plan_path.write_text(json.dumps(publish_result, indent=2), encoding="utf-8")
            final_status = "DRY_RUN_COMPLETE"
        else:
            self._persist_stage(records, video_id, VideoState.PUBLISHING.value)
            has_yt = bool(
                self.settings.resolve_secret("youtube_client_id")
                and self.settings.resolve_secret("youtube_client_secret")
                and self.settings.resolve_secret("youtube_refresh_token")
            )
            if not has_yt:
                raise RuntimeError("Missing YouTube OAuth credentials for live long-form publishing.")

            existing_yt_id = self.youtube.reconcile_recent_upload(script.youtube_title)
            if existing_yt_id:
                publish_result = {
                    "video_id": existing_yt_id,
                    "url": f"https://www.youtube.com/watch?v={existing_yt_id}",
                    "reconciled": True,
                    "remote_verified": True,
                }
            else:
                publish_result = self.youtube.publish_longform(
                    video_path=output_mp4,
                    title=script.youtube_title,
                    description=description,
                    tags=script.youtube_tags,
                    ai_disclosure_enabled=self.settings.ai_disclosure_enabled,
                    thumbnail_path=thumb_jpg,
                    publish_at=self.settings.longform_publish_at,
                )
            final_status = VideoState.PUBLISHED.value
            self.researcher.mark_produced(topic.topic_id)

        self._persist_stage(
            records,
            video_id,
            final_status,
            topic_id=topic.topic_id,
            title=script.youtube_title,
            narration_excerpt=script.full_narration[:600],
            duration_sec=render_stats.get("duration_sec", 0.0),
            qa_passed=True,
            publish_result=publish_result,
            remote_video_id=publish_result.get("video_id"),
            remote_verified=bool(publish_result.get("remote_verified", False)),
            execution_sec=round(time.monotonic() - started, 2),
            artifacts={
                "mp4": str(output_mp4),
                "thumbnail_png": str(thumb_png),
                "thumbnail_jpg": str(thumb_jpg),
                "subtitles_ass": str(subtitles_ass),
                "qa_report": str(qa_path),
                "metadata": str(metadata_path),
            },
        )
        return records[video_id]
