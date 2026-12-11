"""End-to-end idempotent pipeline orchestrator connecting all 6 agents with QA retry loop."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from pipeline.agents.analytics import AnalyticsAgent
from pipeline.agents.production import ProductionAgent
from pipeline.agents.publishing import PublishingAgent
from pipeline.agents.qa import QAAgent
from pipeline.agents.research import ResearchAgent
from pipeline.agents.script import ScriptAgent
from pipeline.config import PipelineSettings
from pipeline.ops.alerts import AlertManager
from pipeline.ops.governance import EvidenceRegistry
from pipeline.ops.guardrails import Guardrails
from pipeline.state.migrations import migrate_local_state
from pipeline.state.models import Topic, VideoJob, VideoState
from pipeline.state.store import StateStore, create_state_store

logger = logging.getLogger(__name__)


class PipelineOrchestrator:
    def __init__(self, settings: PipelineSettings, store: StateStore | None = None) -> None:
        self.settings = settings
        migrate_local_state(settings.local_data_dir)
        self.store = store or create_state_store(settings)
        self.evidence_registry = EvidenceRegistry(settings.local_data_dir)
        self.alerts = AlertManager(settings, self.store)
        self.guardrails = Guardrails(settings, self.store, self.alerts)

        self.research_agent = ResearchAgent(settings, self.store, self.guardrails)
        self.script_agent = ScriptAgent(settings, self.guardrails)
        self.production_agent = ProductionAgent(settings, self.guardrails)
        self.qa_agent = QAAgent(settings)
        self.publishing_agent = PublishingAgent(settings, self.store, self.guardrails, self.alerts)
        self.analytics_agent = AnalyticsAgent(settings, self.store, self.guardrails, self.alerts)
        self._tz = ZoneInfo(settings.timezone)

    def run_research(self, max_new_topics: int = 4) -> list[Topic]:
        return self.research_agent.run(max_new_topics=max_new_topics)

    def run_produce_and_publish(self, topic_id: str | None = None) -> VideoJob:
        self.guardrails.assert_pipeline_enabled("SHORT_FORM")

        topic: Topic | None = None
        if topic_id:
            topic = next((t for t in self.store.list_topics() if t.topic_id == topic_id), None)
        else:
            topic = self.store.get_next_new_topic()

        if topic is None:
            logger.info("No NEW topics in backlog; running Research Agent automatically.")
            new_topics = self.run_research(max_new_topics=4)
            if not new_topics:
                raise RuntimeError("No topics available even after running Research Agent.")
            topic = new_topics[0]

        date_prefix = datetime.now(self._tz).strftime("%Y%m%d")
        video_id = f"{date_prefix}_{topic.topic_id[:10]}"

        existing_job = self.store.get_video_job(video_id)
        if existing_job is not None and existing_job.state == VideoState.PUBLISHED:
            logger.info("VideoJob %s already PUBLISHED; exiting idempotently.", video_id)
            return existing_job

        # Mark topic reserved
        topic.status = "RESERVED"
        self.store.save_topic(topic)

        job = existing_job or VideoJob(
            video_id=video_id,
            topic_id=topic.topic_id,
            pipeline_type="SHORT_FORM",
            config_version=self.settings.config_version,
            state=VideoState.QUEUED,
        )
        if job.state in {VideoState.SCRIPTING, VideoState.PRODUCING, VideoState.QA_PENDING, VideoState.QA_RUNNING}:
            logger.warning("Recovering interrupted SHORT_FORM job %s from state %s -> QUEUED", video_id, job.state)
            job.state = VideoState.QUEUED
        self.store.save_video_job(job)

        work_dir = self.settings.output_dir / video_id
        work_dir.mkdir(parents=True, exist_ok=True)
        qa_feedback: list[str] | None = None

        for attempt in range(1, self.settings.max_qa_attempts + 1):
            logger.info("Starting production attempt %d/%d for %s", attempt, self.settings.max_qa_attempts, video_id)
            self.store.transition_video_state(
                video_id,
                expected_states={VideoState.QUEUED, VideoState.QA_FAILED},
                new_state=VideoState.SCRIPTING,
                mutate=lambda j, a=attempt: setattr(j, "attempt", a),
            )

            script = self.script_agent.generate(topic, qa_feedback=qa_feedback)
            self.evidence_registry.record_claims(
                video_id=video_id,
                pipeline_type="SHORT_FORM",
                claims=topic.factual_anchors or [script.hook_text],
                sources=script.source_urls,
            )

            self.store.transition_video_state(
                video_id,
                expected_states={VideoState.SCRIPTING},
                new_state=VideoState.PRODUCING,
                mutate=lambda j, sc=script: setattr(j, "script", sc),
            )

            artifacts = self.production_agent.produce(
                video_id=video_id,
                script=script,
                work_dir=work_dir,
            )

            self.store.transition_video_state(
                video_id,
                expected_states={VideoState.PRODUCING},
                new_state=VideoState.QA_PENDING,
                mutate=lambda j, art=artifacts: j.artifacts.update(art),
            )

            qa_report_path = work_dir / "qa_report.json"
            qa_report = self.qa_agent.verify(
                video_id=video_id,
                attempt=attempt,
                script=script,
                topic=topic,
                artifacts=artifacts,
                report_path=qa_report_path,
            )
            artifacts["qa_report"] = str(qa_report_path)

            if qa_report.passed:
                from pipeline.ops.storage import (
                    delete_from_supabase_storage,
                    stage_media_for_publish,
                )

                extra_uris, signed_url, supa_obj = stage_media_for_publish(
                    video_id=video_id,
                    artifacts=artifacts,
                    settings=self.settings,
                )
                artifacts.update(extra_uris)

                self.store.transition_video_state(
                    video_id,
                    expected_states={VideoState.QA_PENDING},
                    new_state=VideoState.READY_TO_PUBLISH,
                    mutate=lambda j, qr=qa_report, art=artifacts: (
                        j.qa_history.append(qr),
                        j.artifacts.update(art),
                    ),
                )
                topic.status = "PRODUCED"
                self.store.save_topic(topic)
                try:
                    return self.publishing_agent.publish_job(video_id, public_video_url=signed_url)
                finally:
                    delete_from_supabase_storage(object_path=supa_obj, settings=self.settings)

            # QA failed
            qa_feedback = qa_report.failure_reasons
            logger.warning("QA failed on attempt %d for %s: %s", attempt, video_id, qa_feedback)
            self.store.transition_video_state(
                video_id,
                expected_states={VideoState.QA_PENDING},
                new_state=VideoState.QA_FAILED,
                mutate=lambda j, qr=qa_report: j.qa_history.append(qr),
            )

            if attempt >= self.settings.max_qa_attempts:
                job = self.store.transition_video_state(
                    video_id,
                    expected_states={VideoState.QA_FAILED},
                    new_state=VideoState.FAILED,
                    mutate=lambda j, fb=qa_feedback: setattr(j, 'error_details', '; '.join(fb or [])),
                )
                self.alerts.send(
                    severity="CRITICAL",
                    category="QA_EXHAUSTED",
                    message=f"QA failed {attempt} times for {video_id}: {qa_feedback}",
                    video_id=video_id,
                )
                return job

        raise RuntimeError(f"Unreachable state for {video_id}")

    def run_analytics(self):
        return self.analytics_agent.run_daily(report_dir=self.settings.output_dir)
