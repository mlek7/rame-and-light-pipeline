"""V8 Regression & Dual-Engine Integration Tests (migrations, independence, governance, recovery, ops)."""

from __future__ import annotations

import json
import wave
from pathlib import Path

from pipeline.agents.analytics import AnalyticsAgent
from pipeline.agents.qa import QAAgent
from pipeline.agents.research import ResearchAgent
from pipeline.config import PipelineSettings
from pipeline.longform.render import (
    _build_zoompan_expr,
    align_chapters_to_words,
    flatten_beats,
    select_best_thumbnail,
)
from pipeline.longform.research import LongFormResearcher, is_near_duplicate_longform, score_longform_topic
from pipeline.longform.script import LongFormScriptAgent
from pipeline.ops.alerts import AlertManager
from pipeline.ops.governance import (
    AssetRegistry,
    EvidenceRegistry,
    audit_monetization_compliance,
    validate_image_asset,
)
from pipeline.ops.guardrails import Guardrails, PipelineDisabledError
from pipeline.render.audio_mix import synthesize_sfx_track
from pipeline.state.migrations import CURRENT_SCHEMA_VERSION, migrate_local_state
from pipeline.state.models import (
    CaptionSegment,
    PlatformMetadata,
    ScriptDocument,
    SourceRef,
    SystemConfig,
    VideoJob,
    VideoState,
    WordTiming,
)
from pipeline.state.store import LocalJsonStore


def _deps(tmp_path: Path, **cfg_kw):
    settings = PipelineSettings(
        dry_run=True,
        local_data_dir=tmp_path / "data",
        output_dir=tmp_path / "out",
        **cfg_kw,
    )
    store = LocalJsonStore(tmp_path / "data", default_config=SystemConfig())
    alerts = AlertManager(settings, store)
    guardrails = Guardrails(settings, store, alerts)
    return settings, store, alerts, guardrails


def test_backward_compatible_v8_migration_preserves_history(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True)
    (data_dir / "config_system.json").write_text(json.dumps({"enabled": True, "daily_spend_cap_usd": 1.25}), encoding="utf-8")
    (data_dir / "videos.json").write_text(json.dumps({"20261101_old": {"video_id": "20261101_old", "topic_id": "t0", "state": "PUBLISHED"}}), encoding="utf-8")
    (data_dir / "longform_videos.json").write_text(json.dumps({"lf_20261102_x": {"video_id": "lf_20261102_x", "status": "PUBLISHED"}}), encoding="utf-8")

    res = migrate_local_state(data_dir)
    assert res["migrated"] is True
    assert res["version"] == CURRENT_SCHEMA_VERSION
    assert res["backup_dir"] is not None and Path(res["backup_dir"]).exists()

    cfg = json.loads((data_dir / "config_system.json").read_text(encoding="utf-8"))
    assert cfg["daily_spend_cap_usd"] == 1.25
    assert cfg["longform_enabled"] is True and cfg["shortform_enabled"] is True

    vids = json.loads((data_dir / "videos.json").read_text(encoding="utf-8"))
    assert vids["20261101_old"]["pipeline_type"] == "SHORT_FORM"
    lf = json.loads((data_dir / "longform_videos.json").read_text(encoding="utf-8"))
    assert lf["lf_20261102_x"]["pipeline_type"] == "LONG_FORM"

    res2 = migrate_local_state(data_dir)
    assert res2["migrated"] is False


def test_independent_pipeline_kill_switches(tmp_path: Path) -> None:
    settings, store, _, guardrails = _deps(tmp_path)
    cfg = store.get_system_config()
    cfg.longform_enabled = False
    cfg.shortform_enabled = True
    store.save_system_config(cfg)

    guardrails.assert_pipeline_enabled("SHORT_FORM")
    try:
        guardrails.assert_pipeline_enabled("LONG_FORM")
        raise AssertionError("Expected LONG_FORM to be blocked")
    except PipelineDisabledError:
        pass


def test_strict_cross_pipeline_asset_and_topic_isolation(tmp_path: Path) -> None:
    settings, store, _, guardrails = _deps(tmp_path)
    lf_topics_file = settings.local_data_dir / "longform_topics.json"
    lf_topics_file.parent.mkdir(parents=True, exist_ok=True)
    lf_topics_file.write_text(
        json.dumps({"lf1": {"title": "Your Shutter Speed Is a Time Machine"}}),
        encoding="utf-8",
    )
    shorts = ResearchAgent(settings, store, guardrails).run(max_new_topics=4)
    assert len(shorts) >= 3
    for t in shorts:
        assert t.pipeline_type == "SHORT_FORM"
        assert "shutter speed" not in t.title.lower()

    from PIL import Image

    img_path = tmp_path / "shared_archival.jpg"
    Image.new("RGB", (800, 600), color=(40, 80, 120)).save(img_path, format="JPEG", quality=95)
    ok, w, h, _ = validate_image_asset(img_path)
    assert ok and (w, h) == (800, 600)

    reg = AssetRegistry(settings.local_data_dir)
    rec_lf = reg.register_asset(
        pipeline_type="LONG_FORM",
        video_id="lf_20261211_abc",
        scene_id="ch1_b1",
        file_path=img_path,
        source="wikimedia",
        ai_generated=False,
    )
    assert rec_lf.validation_status == "VALID"

    rec_sf = reg.register_asset(
        pipeline_type="SHORT_FORM",
        video_id="20261211_xyz",
        scene_id="sc_1_photo_a",
        file_path=img_path,
        source="wikimedia",
        ai_generated=False,
    )
    assert rec_sf.validation_status == "CROSS_PIPELINE_BLOCKED"

    qa = QAAgent(settings)
    dummy_script = ScriptDocument(
        topic_id="t1",
        title="Test",
        hook_text="Stop shooting portraits at noon.",
        loop_connector="And that is why...",
        full_narration_en=" ".join(["word"] * 55),
        caption_segments=[CaptionSegment(segment_id="seg_1", en="Stop shooting portraits at noon.", role="hook")],
        scenes=[],
        metadata=PlatformMetadata(
            youtube_title="Stop Shooting at Noon",
            youtube_description="desc",
            youtube_tags=["photo"],
            instagram_caption="cap",
            instagram_hashtags=["#photo"],
            tiktok_caption="cap",
            tiktok_hashtags=["#photo"],
        ),
        source_urls=[SourceRef(url="https://example.com/ref", title="Ref")],
    )
    ind_check = qa._check_short_independence("20261211_xyz", dummy_script)
    assert ind_check.passed is False


def test_evidence_registry_and_monetization_risk_audit(tmp_path: Path) -> None:
    settings, _, _, _ = _deps(tmp_path)
    ev = EvidenceRegistry(settings.local_data_dir)
    srcs = [SourceRef(url="https://en.wikipedia.org/wiki/View_from_the_Window_at_Le_Gras", title="Le Gras 1826")]
    saved = ev.record_claims(
        video_id="lf_20261211_01",
        pipeline_type="LONG_FORM",
        claims=["1826: Niepce exposed bitumen pewter plate for roughly 8 hours."],
        sources=srcs,
    )
    assert len(saved) == 1 and saved[0].verified is True

    rep_low = audit_monetization_compliance(
        video_id="lf_20261211_01",
        pipeline_type="LONG_FORM",
        title="The Impossible 8-Hour Photo",
        narration=" ".join(f"unique_word_{i}" for i in range(420)),
        ai_disclosure_enabled=True,
        prior_narrations=["completely different photography documentary about Ansel Adams Yosemite darkroom"],
        assets=[],
        source_urls=srcs,
    )
    assert rep_low.risk_level == "LOW" and rep_low.passed is True

    dup_text = " ".join(f"repeat_{i}" for i in range(60))
    rep_high = audit_monetization_compliance(
        video_id="20261211_dup",
        pipeline_type="SHORT_FORM",
        title="Duplicate",
        narration=dup_text,
        ai_disclosure_enabled=False,
        prior_narrations=[dup_text],
        assets=[],
        source_urls=[],
    )
    assert rep_high.risk_level == "HIGH" and rep_high.passed is False


def test_longform_multi_thumbnail_auto_selection_and_25_beat_pacing(tmp_path: Path) -> None:
    from PIL import Image, ImageDraw

    settings, _, _, guardrails = _deps(tmp_path)
    topic = LongFormResearcher(settings, guardrails, settings.local_data_dir).get_next_topic()
    orig, src_s, vis_s, comp = score_longform_topic(topic.model_dump())
    assert comp > 7.0
    assert is_near_duplicate_longform(topic.title, [topic]) is True

    script = LongFormScriptAgent(settings, guardrails).generate(topic)
    assert len(script.chapters) == 5
    assert len(script.thumbnail_variants) == 3
    assert len(script.evidence_claims) >= 3

    flat_p = tmp_path / "flat.png"
    crisp_p = tmp_path / "crisp.png"
    Image.new("RGB", (1280, 720), color=(25, 25, 25)).save(flat_p)
    im = Image.new("RGB", (1280, 720), color=(18, 18, 18))
    dr = ImageDraw.Draw(im)
    dr.rectangle([60, 120, 620, 600], fill=(246, 200, 46))
    dr.rectangle([680, 80, 1220, 640], fill=(230, 225, 210))
    im.save(crisp_p)

    best, info = select_best_thumbnail([(flat_p, "v1", "FLAT TEST"), (crisp_p, "v2", "8 HOUR PHOTO")])
    assert best == crisp_p and info["best_score"] > 0.3

    tokens = script.full_narration.split()
    words = [WordTiming(word=w, start_sec=round(i * 0.35, 3), end_sec=round(i * 0.35 + 0.3, 3)) for i, w in enumerate(tokens)]
    align_chapters_to_words(script.chapters, words, 0.45, words[-1].end_sec + 2.5)
    beats = flatten_beats(script.chapters)
    assert len(beats) >= 20
    assert "zoompan=" in _build_zoompan_expr(0, 210, 30)

    sfx = synthesize_sfx_track(tmp_path / "sfx.wav", 10.0, [1.5, 5.2])
    with wave.open(str(sfx), "rb") as wf:
        assert wf.getframerate() == 48000 and wf.getnchannels() == 2


def test_daily_operations_report_separates_both_engines(tmp_path: Path) -> None:
    settings, store, alerts, guardrails = _deps(tmp_path)
    store.save_video_job(VideoJob(video_id="20261211_sf1", topic_id="t1", pipeline_type="SHORT_FORM", state=VideoState.PUBLISHED))
    lf_file = settings.local_data_dir / "longform_videos.json"
    lf_file.write_text(
        json.dumps({"lf_20261211_lf1": {"video_id": "lf_20261211_lf1", "pipeline_type": "LONG_FORM", "status": "PUBLISHED", "qa_passed": True}}),
        encoding="utf-8",
    )
    an = AnalyticsAgent(settings, store, guardrails, alerts)
    rep = an.generate_daily_ops_report(report_dir=settings.output_dir)
    assert rep.short_form_published == 1
    assert rep.long_form_published == 1
    assert (settings.output_dir / f"daily_ops_report_{rep.date}.md").exists()


def test_v81_blocks_same_pipeline_duplicate_and_silent_placeholders(tmp_path: Path) -> None:
    from PIL import Image
    from pipeline.longform.models import LongFormChapter, VisualBeat
    from pipeline.longform.render import resolve_beat_image_uri

    settings, _, _, _ = _deps(tmp_path)
    assert settings.gemini_model == "gemini-3.5-flash-lite"

    # 1. Cross-video duplicate in SAME pipeline is now DUPLICATE_BLOCKED
    img_p = tmp_path / "sunset_street.jpg"
    Image.new("RGB", (800, 600), color=(210, 120, 40)).save(img_p, format="JPEG", quality=95)
    reg = AssetRegistry(settings.local_data_dir)
    a1 = reg.register_asset(
        pipeline_type="SHORT_FORM",
        video_id="20261211_vid1",
        scene_id="sc_1",
        file_path=img_p,
        source_url="https://commons.wikimedia.org/wiki/File:Sunset1.jpg",
        source="wikimedia_qi",
    )
    assert a1.validation_status == "VALID"
    assert "https://commons.wikimedia.org/wiki/File:Sunset1.jpg" in reg.get_used_urls()

    a2 = reg.register_asset(
        pipeline_type="SHORT_FORM",
        video_id="20261212_vid2",
        scene_id="sc_1",
        file_path=img_p,
        source_url="https://commons.wikimedia.org/wiki/File:Sunset1.jpg",
        source="wikimedia_qi",
    )
    assert a2.validation_status == "DUPLICATE_BLOCKED"

    # 2. Long-Form renderer refuses silent fallback to unrelated bundled JPEGs by default
    ch = LongFormChapter(
        chapter_num=1, heading="1826 Heliograph", year_badge="1826",
        narration="Test", pull_quote="Test", callout_label="1826",
    )
    beat = VisualBeat(beat_style="cold_open_hook", headline="1826")
    try:
        resolve_beat_image_uri(beat, ch, 0, tmp_path)
        raise AssertionError("Expected RuntimeError when beat visual is missing in strict mode")
    except RuntimeError as exc:
        assert "Silent fallback" in str(exc)

    # 3. Shorts QA hard-blocks any video with _used_placeholder or _asset_missing
    manifest_p = tmp_path / "render_manifest.json"
    manifest_p.write_text(
        json.dumps({"scenes": [{"scene_id": "sc_1", "params": {"_used_placeholder": True}}]}),
        encoding="utf-8",
    )
    qa = QAAgent(settings)
    res = qa._check_visual_asset_matching("20261212_vid2", {"manifest": str(manifest_p)})
    assert res.passed is False
    assert "placeholder" in res.details.lower()


def test_v81_photo_keywords_keep_core_photography_terms() -> None:
    from pipeline.media.photo_fetcher import extract_search_keywords

    kw = extract_search_keywords("Close-up of a vintage camera aperture lens blades with soft bokeh background", max_words=3)
    words = kw.split()
    assert len(words) == 3
    assert any(w in words for w in ("vintage", "camera", "aperture", "lens", "bokeh"))
