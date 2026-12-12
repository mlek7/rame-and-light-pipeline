"""Analytics Agent: daily cross-platform metric pull, weekly Markdown report, and ranking feedback loop."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

from pipeline.config import PipelineSettings
from pipeline.ops.alerts import AlertManager
from pipeline.ops.guardrails import Guardrails
from pipeline.state.models import (
    DailyAnalytics,
    DailyOperationsReport,
    PlatformMetricSnapshot,
    PlatformStatus,
    VideoJob,
    WeeklyReport,
)
from pipeline.state.store import StateStore

logger = logging.getLogger(__name__)


class AnalyticsAgent:
    def __init__(
        self,
        settings: PipelineSettings,
        store: StateStore,
        guardrails: Guardrails,
        alerts: AlertManager,
    ) -> None:
        self.settings = settings
        self.store = store
        self.guardrails = guardrails
        self.alerts = alerts
        self._tz = ZoneInfo(settings.timezone)

    def _pull_youtube_metrics(self, video_ext_id: str) -> PlatformMetricSnapshot:
        """Pull stats via YouTube Data API v3 (1 quota unit per call)."""
        if self.settings.dry_run or not video_ext_id:
            return PlatformMetricSnapshot()
        from pipeline.publishers.youtube import YouTubePublisher

        token = YouTubePublisher(self.settings)._get_access_token()
        resp = httpx.get(
            "https://www.googleapis.com/youtube/v3/videos",
            params={"part": "statistics", "id": video_ext_id},
            headers={"Authorization": f"Bearer {token}"},
            timeout=20.0,
        )
        resp.raise_for_status()
        items = resp.json().get("items", [])
        if not items:
            return PlatformMetricSnapshot()
        stats = items[0].get("statistics", {})
        return PlatformMetricSnapshot(
            views=int(stats.get("viewCount", 0)),
            likes=int(stats.get("likeCount", 0)),
            comments=int(stats.get("commentCount", 0)),
        )

    def _pull_instagram_metrics(self, media_id: str, duration_sec: float) -> PlatformMetricSnapshot:
        """Pull Reels insights via Meta Graph API (estimated completion labeled honestly)."""
        token = self.settings.resolve_secret("ig_long_lived_token")
        if self.settings.dry_run or not (token and media_id):
            return PlatformMetricSnapshot()
        resp = httpx.get(
            f"https://graph.facebook.com/v23.0/{media_id}/insights",
            params={
                "metric": "views,likes,comments,shares,ig_reels_avg_watch_time",
                "access_token": token,
            },
            timeout=20.0,
        )
        resp.raise_for_status()
        metrics = {
            item["name"]: item.get("values", [{}])[0].get("value", 0)
            for item in resp.json().get("data", [])
        }
        avg_watch_ms = float(metrics.get("ig_reels_avg_watch_time", 0) or 0)
        avg_watch_sec = round(avg_watch_ms / 1000.0, 2) if avg_watch_ms > 0 else None
        est_ret = (
            round(min(100.0, (avg_watch_sec / duration_sec) * 100.0), 1)
            if avg_watch_sec and duration_sec > 0
            else None
        )
        return PlatformMetricSnapshot(
            views=int(metrics.get("views", 0)),
            likes=int(metrics.get("likes", 0)),
            comments=int(metrics.get("comments", 0)),
            shares=int(metrics.get("shares", 0)),
            avg_view_duration_sec=avg_watch_sec,
            retention_pct=est_ret,
            retention_is_estimate=True,
        )

    def _pull_tiktok_metrics(self, video_ext_id: str) -> PlatformMetricSnapshot:
        """Pull Display API /v2/video/query/ counts (note: TikTok Display API omits watch duration)."""
        if self.settings.dry_run or not video_ext_id:
            return PlatformMetricSnapshot()
        from pipeline.publishers.tiktok import TikTokInboxPublisher

        token, _ = TikTokInboxPublisher(self.settings)._refresh_access_token()
        resp = httpx.post(
            "https://open.tiktokapis.com/v2/video/query/",
            params={"fields": "id,view_count,like_count,comment_count,share_count"},
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={"filters": {"video_ids": [video_ext_id]}},
            timeout=20.0,
        )
        resp.raise_for_status()
        vids = resp.json().get("data", {}).get("videos", [])
        if not vids:
            return PlatformMetricSnapshot()
        v = vids[0]
        return PlatformMetricSnapshot(
            views=int(v.get("view_count", 0)),
            likes=int(v.get("like_count", 0)),
            comments=int(v.get("comment_count", 0)),
            shares=int(v.get("share_count", 0)),
        )

    def run_daily(self, report_dir: Path | None = None) -> WeeklyReport:
        self.guardrails.assert_system_enabled()
        now = datetime.now(self._tz)
        date_str = now.strftime("%Y-%m-%d")
        week_str = now.strftime("%Y-W%W")

        jobs = self.store.list_video_jobs()
        for job in jobs:
            if not job.script:
                continue
            templates = [
                sc.template
                for sc in job.script.scenes
                if sc.template not in {"intro_sting", "loop_outro"}
            ]
            yt_state = job.platforms.get("youtube")
            ig_state = job.platforms.get("instagram")
            tt_state = job.platforms.get("tiktok")

            yt_snap = (
                self._pull_youtube_metrics(yt_state.external_id)
                if yt_state and yt_state.status == PlatformStatus.PUBLISHED and yt_state.external_id
                else PlatformMetricSnapshot()
            )
            ig_snap = (
                self._pull_instagram_metrics(ig_state.external_id, 30.0)
                if ig_state and ig_state.status == PlatformStatus.PUBLISHED and ig_state.external_id
                else PlatformMetricSnapshot()
            )
            tt_snap = (
                self._pull_tiktok_metrics(tt_state.external_id)
                if tt_state and tt_state.status == PlatformStatus.PUBLISHED and tt_state.external_id
                else PlatformMetricSnapshot()
            )

            snap = DailyAnalytics(
                date=date_str,
                video_id=job.video_id,
                pipeline_type=job.pipeline_type,
                templates_used=templates,
                hook_style=job.script.hook_style,
                youtube=yt_snap,
                instagram=ig_snap,
                tiktok=tt_snap,
            )
            self.store.save_daily_analytics(snap)

        return self.generate_weekly_report_and_update_weights(week_str, report_dir=report_dir)

    def generate_weekly_report_and_update_weights(
        self,
        week_str: str,
        report_dir: Path | None = None,
    ) -> WeeklyReport:
        snapshots = self.store.list_daily_analytics()
        weights = self.store.get_ranking_weights()

        template_perf: dict[str, list[float]] = {}
        hook_perf: dict[str, list[float]] = {}
        total_views = 0
        total_shares = 0

        for s in snapshots:
            views = s.youtube.views + s.instagram.views + s.tiktok.views
            shares = s.youtube.shares + s.instagram.shares + s.tiktok.shares
            total_views += views
            total_shares += shares
            engagement_signal = (shares * 15 + views) / max(1, views + 50)
            for t in s.templates_used:
                template_perf.setdefault(t, []).append(engagement_signal)
            hook_perf.setdefault(s.hook_style, []).append(engagement_signal)

        deltas: dict[str, float] = {}
        if snapshots and total_views > 0:
            global_avg = sum(
                sum(vals) for vals in template_perf.values()
            ) / max(1, sum(len(vals) for vals in template_perf.values()))
            for tpl, vals in template_perf.items():
                avg = sum(vals) / len(vals)
                old_w = weights.template_scores.get(tpl, 1.0)
                new_w = round(max(0.7, min(1.5, old_w * 0.8 + (avg / max(0.01, global_avg)) * 0.2)), 3)
                weights.template_scores[tpl] = new_w
                deltas[f"template:{tpl}"] = round(new_w - old_w, 3)

            for hook, vals in hook_perf.items():
                avg = sum(vals) / len(vals)
                old_w = weights.hook_style_scores.get(hook, 1.0)
                new_w = round(max(0.7, min(1.5, old_w * 0.8 + (avg / max(0.01, global_avg)) * 0.2)), 3)
                weights.hook_style_scores[hook] = new_w
                deltas[f"hook:{hook}"] = round(new_w - old_w, 3)

            self.store.save_ranking_weights(weights)

        top_templates = sorted(
            weights.template_scores,
            key=lambda k: weights.template_scores[k],
            reverse=True,
        )[:3]
        top_hooks = sorted(
            weights.hook_style_scores,
            key=lambda k: weights.hook_style_scores[k],
            reverse=True,
        )[:3]

        md = "\n".join(
            [
                f"# {self.settings.brand_name} — Weekly Performance Report ({week_str})",
                "",
                f"- **Videos Tracked:** {len(snapshots)}",
                f"- **Combined Views:** {total_views}",
                f"- **Combined Shares:** {total_shares}",
                f"- **Top Visual Templates:** {', '.join(top_templates)}",
                f"- **Top Hook Styles:** {', '.join(top_hooks)}",
                "",
                "## Ranking Weight Updates",
                *(
                    [f"- `{k}`: `{v:+.3f}`" for k, v in deltas.items()]
                    if deltas
                    else ["- No live impression deltas yet (dry-run / cold start baseline preserved)."]
                ),
            ]
        )

        report = WeeklyReport(
            week=week_str,
            markdown_body=md,
            top_hooks=top_hooks,
            top_templates=top_templates,
            weight_deltas=deltas,
        )
        self.store.save_weekly_report(report)
        if report_dir is not None:
            report_dir.mkdir(parents=True, exist_ok=True)
            (report_dir / f"weekly_report_{week_str}.md").write_text(md, encoding="utf-8")
        return report

    def sync_longform_analytics(self, date_str: str) -> list[DailyAnalytics]:
        """Track Engine A (LONG_FORM) YouTube performance completely separately from Engine B (SHORT_FORM)."""
        lf_file = self.settings.local_data_dir / "longform_videos.json"
        if not lf_file.exists():
            return []
        import json as _json
        records = _json.loads(lf_file.read_text(encoding="utf-8"))
        saved: list[DailyAnalytics] = []
        for vid, rec in records.items():
            if not isinstance(rec, dict):
                continue
            ext_id = rec.get("remote_video_id") or (rec.get("publish_result") or {}).get("video_id")
            yt_snap = self._pull_youtube_metrics(str(ext_id)) if ext_id else PlatformMetricSnapshot()
            snap = DailyAnalytics(
                date=date_str,
                video_id=vid,
                pipeline_type="LONG_FORM",
                templates_used=["longform_documentary"],
                hook_style="cold_open_documentary",
                youtube=yt_snap,
            )
            self.store.save_daily_analytics(snap)
            saved.append(snap)
        return saved

    def generate_daily_ops_report(self, report_dir: Path | None = None) -> DailyOperationsReport:
        """Generate automated daily report covering BOTH independent engines."""
        import json as _json

        now = datetime.now(self._tz)
        date_str = now.strftime("%Y-%m-%d")
        self.sync_longform_analytics(date_str)

        sf_jobs = self.store.list_video_jobs()
        sf_completed = sum(1 for j in sf_jobs if j.state.value in {"PUBLISHED", "READY_TO_PUBLISH", "PARTIAL_PUBLISHED"})
        sf_published = sum(1 for j in sf_jobs if j.state.value == "PUBLISHED")
        sf_failed = sum(1 for j in sf_jobs if j.state.value in {"FAILED", "FAILED_ALERTED", "SKIPPED_ALERTED", "QA_FAILED"})
        sf_qa_pass = sum(1 for j in sf_jobs if j.qa_history and j.qa_history[-1].passed)
        sf_qa_fail = sum(1 for j in sf_jobs if j.qa_history and not j.qa_history[-1].passed)

        lf_file = self.settings.local_data_dir / "longform_videos.json"
        lf_records = _json.loads(lf_file.read_text(encoding="utf-8")) if lf_file.exists() else {}
        lf_vals = [v for v in lf_records.values() if isinstance(v, dict)]
        lf_completed = sum(1 for v in lf_vals if v.get("status") in {"PUBLISHED", "DRY_RUN_COMPLETE", "QA_PASSED"})
        lf_published = sum(1 for v in lf_vals if v.get("status") == "PUBLISHED")
        lf_failed = sum(1 for v in lf_vals if v.get("status") in {"FAILED", "QA_FAILED"})
        lf_qa_pass = sum(1 for v in lf_vals if v.get("qa_passed") is True)
        lf_qa_fail = sum(1 for v in lf_vals if v.get("qa_passed") is False)

        api_errors: list[str] = []
        for j in sf_jobs:
            if j.error_details:
                api_errors.append(f"SHORT_FORM/{j.video_id}: {j.error_details}")
            for pname, pstate in j.platforms.items():
                if pstate.last_error:
                    api_errors.append(f"SHORT_FORM/{j.video_id}/{pname}: {pstate.last_error}")
        for v in lf_vals:
            if v.get("error_details"):
                api_errors.append(f"LONG_FORM/{v.get('video_id')}: {v.get('error_details')}")

        ledger = self.store.get_spend_ledger(date_str)
        snaps = self.store.list_daily_analytics()
        lf_views = sum(s.youtube.views for s in snaps if s.pipeline_type == "LONG_FORM")
        sf_views = sum(s.youtube.views + s.instagram.views + s.tiktok.views for s in snaps if s.pipeline_type == "SHORT_FORM")
        highlights = [
            f"Engine A (LONG_FORM) total tracked YouTube views: {lf_views}",
            f"Engine B (SHORT_FORM) total tracked cross-platform views: {sf_views}",
        ]

        md = (
            f"# Frame & Light V8 — Daily Autonomous Operations Report ({date_str})\n\n"
            f"## Engine A — Long-Form Documentaries\n"
            f"- Completed: {lf_completed} | Published: {lf_published} | Failed: {lf_failed}\n"
            f"- QA Passed: {lf_qa_pass} | QA Failed: {lf_qa_fail}\n\n"
            f"## Engine B — Independent Vertical Shorts\n"
            f"- Completed: {sf_completed} | Published: {sf_published} | Failed: {sf_failed}\n"
            f"- QA Passed: {sf_qa_pass} | QA Failed: {sf_qa_fail}\n\n"
            f"## Costs & Errors\n"
            f"- Daily Spend: ${ledger.total_usd:.4f} (API calls: {ledger.calls_count})\n"
            f"- Active Error Entries: {len(api_errors)}\n\n"
            f"## Performance Highlights\n"
            + "\n".join(f"- {h}" for h in highlights)
            + "\n"
        )
        rep = DailyOperationsReport(
            date=date_str,
            short_form_topics_selected=len(self.store.list_topics()),
            short_form_completed=sf_completed,
            short_form_published=sf_published,
            short_form_failed=sf_failed,
            long_form_topics_selected=len(lf_vals),
            long_form_completed=lf_completed,
            long_form_published=lf_published,
            long_form_failed=lf_failed,
            qa_pass_count=sf_qa_pass + lf_qa_pass,
            qa_fail_count=sf_qa_fail + lf_qa_fail,
            api_errors=api_errors[:20],
            daily_spend_usd=ledger.total_usd,
            performance_highlights=highlights,
            markdown_body=md,
        )
        ops_file = self.settings.local_data_dir / "daily_ops_reports.json"
        existing_ops = _json.loads(ops_file.read_text(encoding="utf-8")) if ops_file.exists() else {}
        existing_ops[date_str] = rep.model_dump(mode="json")
        ops_file.write_text(_json.dumps(existing_ops, indent=2, default=str), encoding="utf-8")
        if report_dir is not None:
            report_dir.mkdir(parents=True, exist_ok=True)
            (report_dir / f"daily_ops_report_{date_str}.md").write_text(md, encoding="utf-8")
        return rep
