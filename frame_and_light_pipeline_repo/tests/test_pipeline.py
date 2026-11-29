"""Unit tests for core state machine, zero-cost guardrails, dedup, timestamps, templates, and QA."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pipeline.agents.qa import QAAgent
from pipeline.agents.research import ResearchAgent
from pipeline.config import VIDEO_SPEC, PipelineSettings
from pipeline.ops.alerts import AlertManager
from pipeline.ops.guardrails import Guardrails, PipelineDisabledError, SpendCapExceededError
from pipeline.render.templates import TEMPLATE_SCHEMAS, validate_template_params
from pipeline.state.models import SystemConfig, VideoJob, VideoState
from pipeline.state.store import LocalJsonStore
from pipeline.tts.elevenlabs import aggregate_character_alignment_to_words


def _make_deps(tmp_path: Path, cap: float = 0.0):
    settings = PipelineSettings(
        dry_run=True,
        local_data_dir=tmp_path / "data",
        output_dir=tmp_path / "out",
        daily_spend_cap_usd=cap,
    )
    store = LocalJsonStore(
        tmp_path / "data",
        default_config=SystemConfig(daily_spend_cap_usd=cap),
    )
    alerts = AlertManager(settings, store)
    guardrails = Guardrails(settings, store, alerts)
    return settings, store, alerts, guardrails


def test_zero_cost_guardrail_allows_free_and_blocks_paid(tmp_path: Path) -> None:
    _, _, _, guardrails = _make_deps(tmp_path, cap=0.0)
    # $0.00 calls pass cleanly
    guardrails.check_and_record_spend("tts", 0.0)
    guardrails.check_and_record_spend("llm", 0.0)
    assert guardrails.can_spend(0.0) is True
    assert guardrails.can_spend(0.01) is False

    with pytest.raises(SpendCapExceededError):
        guardrails.check_and_record_spend("tts", 0.02, video_id="vid_1")


def test_global_kill_switch_aborts(tmp_path: Path) -> None:
    _, store, _, guardrails = _make_deps(tmp_path)
    cfg = store.get_system_config()
    cfg.enabled = False
    store.save_system_config(cfg)
    with pytest.raises(PipelineDisabledError):
        guardrails.assert_system_enabled()


def test_state_machine_idempotent_transitions(tmp_path: Path) -> None:
    _, store, _, _ = _make_deps(tmp_path)
    job = VideoJob(video_id="20261129_abc123", topic_id="topic_1", state=VideoState.QUEUED)
    store.save_video_job(job)

    updated = store.transition_video_state(
        job.video_id, {VideoState.QUEUED}, VideoState.SCRIPTING
    )
    assert updated.state == VideoState.SCRIPTING

    with pytest.raises(RuntimeError):
        store.transition_video_state(job.video_id, {VideoState.QUEUED}, VideoState.PRODUCING)


def test_research_deduplication(tmp_path: Path) -> None:
    settings, store, _, guardrails = _make_deps(tmp_path)
    agent = ResearchAgent(settings, store, guardrails)
    first = agent.run(max_new_topics=4)
    assert len(first) == 4
    # Second run against same bank must produce 0 duplicates
    second = agent.run(max_new_topics=4)
    assert len(second) == 0


def test_elevenlabs_character_to_word_alignment() -> None:
    alignment = {
        "characters": list("Light moves fast."),
        "character_start_times_seconds": [
            0.0, 0.05, 0.1, 0.15, 0.2, 0.25,
            0.3, 0.35, 0.4, 0.45, 0.5, 0.55,
            0.6, 0.65, 0.7, 0.75, 0.8,
        ],
        "character_end_times_seconds": [
            0.05, 0.1, 0.15, 0.2, 0.25, 0.3,
            0.35, 0.4, 0.45, 0.5, 0.55, 0.6,
            0.65, 0.7, 0.75, 0.8, 0.88,
        ],
    }
    words = aggregate_character_alignment_to_words(alignment)
    assert [w.word for w in words] == ["Light", "moves", "fast."]
    assert words[0].start_sec == 0.0
    assert words[0].end_sec == 0.25
    assert words[2].end_sec == 0.88


def test_all_8_templates_validate() -> None:
    assert len(TEMPLATE_SCHEMAS) == 8
    for name in TEMPLATE_SCHEMAS:
        normalized = validate_template_params(name, {})
        assert isinstance(normalized, dict)


def test_qa_safe_zone_detection(tmp_path: Path) -> None:
    settings, _, _, _ = _make_deps(tmp_path)
    qa = QAAgent(settings)

    good_file = tmp_path / "good_bboxes.json"
    good_file.write_text(
        json.dumps([{"frame": 10, "text": "Hello", "x": 120, "y": 1200, "right": 960, "bottom": 1460}]),
        encoding="utf-8",
    )
    res_good = qa._check_safe_zones(good_file)
    assert res_good.passed is True

    bad_file = tmp_path / "bad_bboxes.json"
    bad_file.write_text(
        json.dumps(
            [
                {
                    "frame": 42,
                    "text": "Overflow",
                    "x": 120,
                    "y": 1300,
                    "right": 960,
                    "bottom": VIDEO_SPEC.safe_max_y + 25,
                }
            ]
        ),
        encoding="utf-8",
    )
    res_bad = qa._check_safe_zones(bad_file)
    assert res_bad.passed is False


def test_packed_secret_bundle_resolution() -> None:
    bundle = json.dumps({"GEMINI_API_KEY": "test-gemini-key", "IG_USER_ID": "17841400000"})
    settings = PipelineSettings(
        dry_run=True,
        pipeline_secrets_json=bundle,
    )
    assert settings.resolve_secret("gemini_api_key") == "test-gemini-key"
    assert settings.resolve_secret("ig_user_id") == "17841400000"
    assert settings.resolve_secret("sendgrid_api_key") is None

