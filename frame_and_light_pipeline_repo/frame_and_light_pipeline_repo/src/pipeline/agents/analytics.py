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
