---
name: analytics
description: Pulls daily cross-platform metrics, monitors OAuth token health, generates weekly Markdown performance reports, and feeds winning template/hook weights back into topic ranking.
---

# Analytics Skill

## Daily Pull (05:00 Europe/Athens)
- **YouTube:** YouTube Data API v3 (`videos.list`) + YouTube Analytics API (`views`, `averageViewDuration`, `averageViewPercentage`, `shares`, `subscribersGained`).
- **Instagram:** Meta Graph API Media Insights (`views`, `reach`, `likes`, `comments`, `shares`, `saved`, `ig_reels_avg_watch_time`). Computes `est_completion_pct = avg_watch_time / duration` and labels it explicitly as an estimate (Meta does not expose true completion rate for Reels).
- **TikTok:** Display API `/v2/video/query/` (`view_count`, `like_count`, `comment_count`, `share_count`; handles absent watch-time gracefully).
- **Token Health:** Checks expiration timestamps for Meta (60-day) and TikTok (365-day refresh / 24h access) tokens and dispatches alerts 10 days before expiry.

## Weekly Feedback Loop (Sundays)
- Generates `weekly_reports/{YYYY-Www}.md` summarizing views, retention, shares, and follower conversions.
- Updates `config/ranking_weights` (`template_scores`, `hook_style_scores`) using bounded exponential moving average (`0.7 <= weight <= 1.5`) so high-retention visual metaphors surface more often without collapsing diversity.
