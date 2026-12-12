# AGENTS.md — FRAME & LIGHT V8: Fully Autonomous Dual Content Engine

This repository implements a 100% Python 3.11+ **fully autonomous, fault-isolated dual content production and publishing system** for **Frame & Light**:

1. **Engine A (`LONG_FORM`)**: Cinematic 16:9 (`1920x1080`, `30fps`, ~4–6 min) photography documentaries (`src/pipeline/longform/`).
2. **Engine B (`SHORT_FORM`)**: Independently researched, written, rendered, and published 9:16 (`1080x1920`, `30fps`, `20–45s`) vertical photography Shorts (`src/pipeline/agents/` + `src/pipeline/render/`).

## Non-Negotiable V8 Operating Principles
1. **Strict Engine Independence:** Shorts NEVER clip, shorten, summarize, or reuse scripts, topics, narration, metadata, or visual assets from Long-Form documentaries. Enforced programmatically by `ResearchAgent`, `AssetRegistry.check_cross_pipeline_collision()`, and `QAAgent._check_short_independence()`.
2. **Zero Routine Human Approval:** Once all automated technical, editorial, provenance, and monetization QA gates pass, videos publish automatically as `PUBLIC` (or scheduled via `publishAt` when configured) with remote YouTube verification and duplicate reconciliation.
3. **Fault Isolation & Bounded Recovery:** Engine A and Engine B have independent switches (`longform_enabled`, `shortform_enabled`), independent queues, and isolated failure handling.
4. **Strict Zero-Cost Default & Compliance:** `daily_spend_cap_usd` defaults to `$0.00`; `ai_disclosure_enabled` defaults to `True`; every asset is tracked in `asset_registry.json`; every factual claim is logged in `evidence_registry.json`.

## CLI Commands (Preserved + V8 Additions)
- `photo-pipeline migrate` — Backup-first, idempotent local JSON state migration to schema v2.
- `photo-pipeline longform` — Run Engine A (`LONG_FORM`) documentary end-to-end.
- `photo-pipeline produce` / `photo-pipeline run` — Run Engine B (`SHORT_FORM`) independent vertical Shorts.
- `photo-pipeline research` — Run independent Engine B Shorts topic discovery.
- `photo-pipeline analytics` — Pull cross-platform & YouTube stats and update ranking weights.
- `photo-pipeline daily-report` — Generate daily dual-engine operational report (`daily_ops_reports.json` + Markdown).
- `photo-pipeline autonomous-cycle` — Run Engine B, Engine A, and Daily Ops Report sequentially with full fault isolation.
