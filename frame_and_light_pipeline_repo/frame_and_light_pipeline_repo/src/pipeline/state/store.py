"""State store abstraction with LocalJsonStore (dry-run/dev) and FirestoreStore (cloud)."""

from __future__ import annotations

import json
import threading
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Callable

from pipeline.config import PipelineSettings
from pipeline.state.models import (
    AlertRecord,
    DailyAnalytics,
    PlatformPublishState,
    RankingWeights,
    SpendLedger,
    SystemConfig,
    Topic,
    VideoJob,
    VideoState,
    WeeklyReport,
    utc_now,
)


class StateStore(ABC):
    """Abstract idempotent state repository matching the Firestore schema."""

    @abstractmethod
    def get_system_config(self) -> SystemConfig: ...

    @abstractmethod
    def save_system_config(self, cfg: SystemConfig) -> None: ...

    @abstractmethod
    def get_ranking_weights(self) -> RankingWeights: ...

    @abstractmethod
    def save_ranking_weights(self, weights: RankingWeights) -> None: ...

    @abstractmethod
    def list_topics(self) -> list[Topic]: ...

    @abstractmethod
    def save_topic(self, topic: Topic) -> None: ...

    @abstractmethod
    def get_next_new_topic(self) -> Topic | None: ...

    @abstractmethod
    def get_video_job(self, video_id: str) -> VideoJob | None: ...

    @abstractmethod
    def list_video_jobs(self) -> list[VideoJob]: ...

    @abstractmethod
    def save_video_job(self, job: VideoJob) -> None: ...

    @abstractmethod
    def transition_video_state(
        self,
        video_id: str,
        expected_states: set[VideoState],
        new_state: VideoState,
        mutate: Callable[[VideoJob], None] | None = None,
    ) -> VideoJob: ...

    @abstractmethod
    def update_platform_state(
        self, video_id: str, platform: str, state: PlatformPublishState
    ) -> VideoJob: ...

    @abstractmethod
    def get_spend_ledger(self, date_str: str) -> SpendLedger: ...

    @abstractmethod
    def save_spend_ledger(self, ledger: SpendLedger) -> None: ...

    @abstractmethod
    def save_daily_analytics(self, snapshot: DailyAnalytics) -> None: ...

    @abstractmethod
    def list_daily_analytics(self) -> list[DailyAnalytics]: ...

    @abstractmethod
    def save_weekly_report(self, report: WeeklyReport) -> None: ...

    @abstractmethod
    def record_alert(self, alert: AlertRecord) -> None: ...


class LocalJsonStore(StateStore):
    """Thread-safe atomic JSON state store for local execution and --dry-run."""

    def __init__(self, data_dir: Path, default_config: SystemConfig | None = None) -> None:
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._default_config = default_config or SystemConfig()

    def _path(self, name: str) -> Path:
        return self.data_dir / f"{name}.json"

    def _read_dict(self, name: str) -> dict:
        p = self._path(name)
        if not p.exists():
            return {}
        return json.loads(p.read_text(encoding="utf-8"))

    def _write_dict(self, name: str, payload: dict) -> None:
        p = self._path(name)
        tmp = p.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        tmp.replace(p)

    def get_system_config(self) -> SystemConfig:
        with self._lock:
            raw = self._read_dict("config_system")
            return SystemConfig.model_validate(raw) if raw else self._default_config.model_copy()

    def save_system_config(self, cfg: SystemConfig) -> None:
        with self._lock:
            cfg.updated_at = utc_now()
            self._write_dict("config_system", cfg.model_dump(mode="json"))

    def get_ranking_weights(self) -> RankingWeights:
        with self._lock:
            raw = self._read_dict("config_ranking_weights")
            return RankingWeights.model_validate(raw) if raw else RankingWeights()

    def save_ranking_weights(self, weights: RankingWeights) -> None:
        with self._lock:
            weights.updated_at = utc_now()
            self._write_dict("config_ranking_weights", weights.model_dump(mode="json"))

    def list_topics(self) -> list[Topic]:
        with self._lock:
            raw = self._read_dict("topics")
            return [Topic.model_validate(v) for v in raw.values()]

    def save_topic(self, topic: Topic) -> None:
        with self._lock:
            raw = self._read_dict("topics")
            raw[topic.topic_id] = topic.model_dump(mode="json")
            self._write_dict("topics", raw)

    def get_next_new_topic(self) -> Topic | None:
        topics = [t for t in self.list_topics() if t.status == "NEW"]
        if not topics:
            return None
        topics.sort(key=lambda t: t.composite_score, reverse=True)
        return topics[0]

    def get_video_job(self, video_id: str) -> VideoJob | None:
        with self._lock:
            raw = self._read_dict("videos")
            item = raw.get(video_id)
            return VideoJob.model_validate(item) if item else None

    def list_video_jobs(self) -> list[VideoJob]:
        with self._lock:
            raw = self._read_dict("videos")
            return [VideoJob.model_validate(v) for v in raw.values()]

    def save_video_job(self, job: VideoJob) -> None:
        with self._lock:
            job.updated_at = utc_now()
            raw = self._read_dict("videos")
            raw[job.video_id] = job.model_dump(mode="json")
            self._write_dict("videos", raw)

    def transition_video_state(
        self,
        video_id: str,
        expected_states: set[VideoState],
        new_state: VideoState,
        mutate: Callable[[VideoJob], None] | None = None,
    ) -> VideoJob:
        with self._lock:
            job = self.get_video_job(video_id)
            if job is None:
                raise KeyError(f"VideoJob not found: {video_id}")
            if job.state not in expected_states:
                raise RuntimeError(
                    f"Illegal transition for {video_id}: {job.state} -> {new_state} "
                    f"(expected one of {[s.value for s in expected_states]})"
                )
            job.state = new_state
            if mutate:
                mutate(job)
            self.save_video_job(job)
            return job

    def update_platform_state(
        self, video_id: str, platform: str, state: PlatformPublishState
    ) -> VideoJob:
        with self._lock:
            job = self.get_video_job(video_id)
            if job is None:
                raise KeyError(f"VideoJob not found: {video_id}")
            job.platforms[platform] = state
            self.save_video_job(job)
            return job

    def get_spend_ledger(self, date_str: str) -> SpendLedger:
        with self._lock:
            raw = self._read_dict("spend_ledger")
            item = raw.get(date_str)
            return SpendLedger.model_validate(item) if item else SpendLedger(date=date_str)

    def save_spend_ledger(self, ledger: SpendLedger) -> None:
        with self._lock:
            raw = self._read_dict("spend_ledger")
            raw[ledger.date] = ledger.model_dump(mode="json")
            self._write_dict("spend_ledger", raw)

    def save_daily_analytics(self, snapshot: DailyAnalytics) -> None:
        with self._lock:
            raw = self._read_dict("analytics_daily")
            key = f"{snapshot.date}_{snapshot.video_id}"
            raw[key] = snapshot.model_dump(mode="json")
            self._write_dict("analytics_daily", raw)

    def list_daily_analytics(self) -> list[DailyAnalytics]:
        with self._lock:
            raw = self._read_dict("analytics_daily")
            return [DailyAnalytics.model_validate(v) for v in raw.values()]

    def save_weekly_report(self, report: WeeklyReport) -> None:
        with self._lock:
            raw = self._read_dict("weekly_reports")
            raw[report.week] = report.model_dump(mode="json")
            self._write_dict("weekly_reports", raw)

    def record_alert(self, alert: AlertRecord) -> None:
        with self._lock:
            raw = self._read_dict("alerts")
            raw[alert.alert_id] = alert.model_dump(mode="json")
            self._write_dict("alerts", raw)


class FirestoreStore(StateStore):
    """Production Google Cloud Firestore store with transactional state transitions."""

    def __init__(self, project_id: str | None = None, default_config: SystemConfig | None = None) -> None:
        from google.cloud import firestore  # type: ignore

        self._firestore = firestore
        self._db = firestore.Client(project=project_id) if project_id else firestore.Client()
        self._default_config = default_config or SystemConfig()

    def get_system_config(self) -> SystemConfig:
        doc = self._db.collection("config").document("system").get()
        if not doc.exists:
            return self._default_config.model_copy()
        return SystemConfig.model_validate(doc.to_dict())

    def save_system_config(self, cfg: SystemConfig) -> None:
        cfg.updated_at = utc_now()
        self._db.collection("config").document("system").set(cfg.model_dump(mode="json"))

    def get_ranking_weights(self) -> RankingWeights:
        doc = self._db.collection("config").document("ranking_weights").get()
        if not doc.exists:
            return RankingWeights()
        return RankingWeights.model_validate(doc.to_dict())

    def save_ranking_weights(self, weights: RankingWeights) -> None:
        weights.updated_at = utc_now()
        self._db.collection("config").document("ranking_weights").set(
            weights.model_dump(mode="json")
        )

    def list_topics(self) -> list[Topic]:
        return [Topic.model_validate(d.to_dict()) for d in self._db.collection("topics").stream()]

    def save_topic(self, topic: Topic) -> None:
        self._db.collection("topics").document(topic.topic_id).set(topic.model_dump(mode="json"))

    def get_next_new_topic(self) -> Topic | None:
        query = (
            self._db.collection("topics")
            .where("status", "==", "NEW")
            .order_by("composite_score", direction=self._firestore.Query.DESCENDING)
            .limit(1)
        )
        docs = list(query.stream())
        return Topic.model_validate(docs[0].to_dict()) if docs else None

    def get_video_job(self, video_id: str) -> VideoJob | None:
        doc = self._db.collection("videos").document(video_id).get()
        return VideoJob.model_validate(doc.to_dict()) if doc.exists else None

    def list_video_jobs(self) -> list[VideoJob]:
        return [VideoJob.model_validate(d.to_dict()) for d in self._db.collection("videos").stream()]

    def save_video_job(self, job: VideoJob) -> None:
        job.updated_at = utc_now()
        self._db.collection("videos").document(job.video_id).set(job.model_dump(mode="json"))

    def transition_video_state(
        self,
        video_id: str,
        expected_states: set[VideoState],
        new_state: VideoState,
        mutate: Callable[[VideoJob], None] | None = None,
    ) -> VideoJob:
        doc_ref = self._db.collection("videos").document(video_id)
        transaction = self._db.transaction()

        @self._firestore.transactional
        def _txn(txn) -> VideoJob:
            snap = doc_ref.get(transaction=txn)
            if not snap.exists:
                raise KeyError(f"VideoJob not found: {video_id}")
            job = VideoJob.model_validate(snap.to_dict())
            if job.state not in expected_states:
                raise RuntimeError(
                    f"Illegal transition for {video_id}: {job.state} -> {new_state}"
                )
            job.state = new_state
            if mutate:
                mutate(job)
            job.updated_at = utc_now()
            txn.set(doc_ref, job.model_dump(mode="json"))
            return job

        return _txn(transaction)

    def update_platform_state(
        self, video_id: str, platform: str, state: PlatformPublishState
    ) -> VideoJob:
        doc_ref = self._db.collection("videos").document(video_id)
        transaction = self._db.transaction()

        @self._firestore.transactional
        def _txn(txn) -> VideoJob:
            snap = doc_ref.get(transaction=txn)
            if not snap.exists:
                raise KeyError(f"VideoJob not found: {video_id}")
            job = VideoJob.model_validate(snap.to_dict())
            job.platforms[platform] = state
            job.updated_at = utc_now()
            txn.set(doc_ref, job.model_dump(mode="json"))
            return job

        return _txn(transaction)

    def get_spend_ledger(self, date_str: str) -> SpendLedger:
        doc = self._db.collection("spend_ledger").document(date_str).get()
        return SpendLedger.model_validate(doc.to_dict()) if doc.exists else SpendLedger(date=date_str)

    def save_spend_ledger(self, ledger: SpendLedger) -> None:
        self._db.collection("spend_ledger").document(ledger.date).set(
            ledger.model_dump(mode="json")
        )

    def save_daily_analytics(self, snapshot: DailyAnalytics) -> None:
        key = f"{snapshot.date}_{snapshot.video_id}"
        self._db.collection("analytics_daily").document(key).set(snapshot.model_dump(mode="json"))

    def list_daily_analytics(self) -> list[DailyAnalytics]:
        return [
            DailyAnalytics.model_validate(d.to_dict())
            for d in self._db.collection("analytics_daily").stream()
        ]

    def save_weekly_report(self, report: WeeklyReport) -> None:
        self._db.collection("weekly_reports").document(report.week).set(
            report.model_dump(mode="json")
        )

    def record_alert(self, alert: AlertRecord) -> None:
        self._db.collection("alerts").document(alert.alert_id).set(alert.model_dump(mode="json"))


def create_state_store(settings: PipelineSettings) -> StateStore:
    default_cfg = SystemConfig(
        enabled=settings.system_enabled,
        daily_spend_cap_usd=settings.daily_spend_cap_usd,
        max_daily_publishes_per_platform=settings.max_daily_publishes_per_platform,
        ai_disclosure_enabled=settings.ai_disclosure_enabled,
        active_tts_provider=settings.tts_provider,
        tiktok_mode=settings.tiktok_mode,
    )
    if settings.state_backend == "firestore" and not settings.dry_run:
        return FirestoreStore(project_id=settings.gcp_project_id, default_config=default_cfg)
    return LocalJsonStore(data_dir=settings.local_data_dir, default_config=default_cfg)
