"""Global kill switch, zero-cost / daily spend circuit breaker, and daily rate guards."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from pipeline.config import PipelineSettings
from pipeline.ops.alerts import AlertManager
from pipeline.state.models import PipelineType, PlatformStatus
from pipeline.state.store import StateStore


class PipelineDisabledError(RuntimeError):
    """Raised when config/system.enabled is False."""


class SpendCapExceededError(RuntimeError):
    """Raised when a billable operation would exceed daily_spend_cap_usd."""


class DailyRateLimitError(RuntimeError):
    """Raised when daily per-platform publish cap is reached."""


class Guardrails:
    def __init__(
        self,
        settings: PipelineSettings,
        store: StateStore,
        alerts: AlertManager,
    ) -> None:
        self.settings = settings
        self.store = store
        self.alerts = alerts
        self._tz = ZoneInfo(settings.timezone)

    def today_str(self) -> str:
        return datetime.now(self._tz).strftime("%Y-%m-%d")

    def assert_system_enabled(self) -> None:
        cfg = self.store.get_system_config()
        if not cfg.enabled:
            raise PipelineDisabledError(
                "Global kill switch config/system.enabled is False; aborting run."
            )

    def can_spend(self, estimated_usd: float) -> bool:
        """Check whether estimated_usd fits within today's spend cap (0.0 allows $0 ops)."""
        cfg = self.store.get_system_config()
        ledger = self.store.get_spend_ledger(self.today_str())
        return (ledger.total_usd + estimated_usd) <= (cfg.daily_spend_cap_usd + 1e-9)

    def check_and_record_spend(
        self,
        category: Literal["llm", "tts", "search", "gcp"],
        estimated_usd: float,
        video_id: str | None = None,
    ) -> None:
        cfg = self.store.get_system_config()
        date_str = self.today_str()
        ledger = self.store.get_spend_ledger(date_str)
        projected = ledger.total_usd + estimated_usd

        if projected > (cfg.daily_spend_cap_usd + 1e-9):
            msg = (
                f"Blocked {category} call (${estimated_usd:.4f}): projected daily spend "
                f"${projected:.4f} exceeds cap ${cfg.daily_spend_cap_usd:.4f}."
            )
            self.alerts.send(
                severity="WARNING",
                category="SPEND_CAP",
                message=msg,
                video_id=video_id,
            )
            raise SpendCapExceededError(msg)

        if category == "llm":
            ledger.llm_usd = round(ledger.llm_usd + estimated_usd, 6)
        elif category == "tts":
            ledger.tts_usd = round(ledger.tts_usd + estimated_usd, 6)
        elif category == "search":
            ledger.search_usd = round(ledger.search_usd + estimated_usd, 6)
        elif category == "gcp":
            ledger.gcp_est_usd = round(ledger.gcp_est_usd + estimated_usd, 6)
        ledger.calls_count += 1
        self.store.save_spend_ledger(ledger)

    def assert_platform_daily_quota(self, platform: str) -> None:
        cfg = self.store.get_system_config()
        today = self.today_str()
        published_today = 0
        for job in self.store.list_video_jobs():
            pstate = job.platforms.get(platform)
            if (
                pstate
                and pstate.status in {PlatformStatus.PUBLISHED, PlatformStatus.DRAFT_UPLOADED}
                and pstate.published_at is not None
                and pstate.published_at.astimezone(self._tz).strftime("%Y-%m-%d") == today
            ):
                published_today += 1
        if published_today >= cfg.max_daily_publishes_per_platform:
            msg = (
                f"Daily publish cap reached for {platform}: "
                f"{published_today}/{cfg.max_daily_publishes_per_platform} on {today}."
            )
            self.alerts.send(severity="WARNING", category="QUOTA", message=msg)
            raise DailyRateLimitError(msg)

    def assert_pipeline_enabled(self, pipeline_type: PipelineType) -> None:
        """Check global kill switch AND per-pipeline independent toggle so one can pause without affecting the other."""
        self.assert_system_enabled()
        cfg = self.store.get_system_config()
        if pipeline_type == "LONG_FORM" and (not cfg.longform_enabled or not self.settings.longform_enabled):
            raise PipelineDisabledError("LONG_FORM pipeline is disabled; SHORT_FORM remains unaffected.")
        if pipeline_type == "SHORT_FORM" and (not cfg.shortform_enabled or not self.settings.shortform_enabled):
            raise PipelineDisabledError("SHORT_FORM pipeline is disabled; LONG_FORM remains unaffected.")
