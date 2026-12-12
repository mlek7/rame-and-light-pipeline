"""CLI entrypoint for Frame & Light V8 — Dual Autonomous Content Engine."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from pipeline.config import load_settings
from pipeline.ops.guardrails import PipelineDisabledError
from pipeline.orchestrator import PipelineOrchestrator
from pipeline.state.migrations import migrate_local_state


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="photo-pipeline",
        description="Frame & Light V8 — Fully Autonomous Long-Form Documentary & Independent Shorts System.",
    )
    parser.add_argument(
        "job",
        choices=["run", "research", "produce", "analytics", "longform", "migrate", "daily-report", "autonomous-cycle"],
        default="run",
        nargs="?",
        help="Job to execute.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Zero live uploads, local JSON state.")
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--data-dir", type=Path, default=None)
    parser.add_argument("--voice", type=str, default=None)
    parser.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    )

    overrides: dict[str, object] = {}
    if args.dry_run:
        overrides["dry_run"] = True
        overrides["state_backend"] = "local"
    if args.output_dir is not None:
        overrides["output_dir"] = args.output_dir
    if args.data_dir is not None:
        overrides["local_data_dir"] = args.data_dir
    if args.voice is not None:
        overrides["edge_tts_voice"] = args.voice

    settings = load_settings(**overrides)
    log = logging.getLogger(__name__)

    try:
        if args.job == "migrate":
            res = migrate_local_state(settings.local_data_dir)
            print(json.dumps(res, indent=2))
            return 0

        if args.job == "longform":
            from pipeline.longform.pipeline import LongFormOrchestrator

            result = LongFormOrchestrator(settings).run()
            print(json.dumps(result, indent=2, default=str))
            return 0

        orch = PipelineOrchestrator(settings)
        if args.job == "research":
            topics = orch.run_research()
            print(json.dumps([t.model_dump(mode="json") for t in topics], indent=2))
        elif args.job == "produce":
            job = orch.run_produce_and_publish()
            print(job.model_dump_json(indent=2))
        elif args.job == "analytics":
            report = orch.run_analytics()
            print(report.markdown_body)
        elif args.job == "daily-report":
            ops = orch.analytics_agent.generate_daily_ops_report(report_dir=settings.output_dir)
            print(ops.markdown_body)
        elif args.job == "autonomous-cycle":
            from pipeline.longform.pipeline import LongFormOrchestrator

            cycle_summary: dict[str, object] = {"dry_run": settings.dry_run, "config_version": settings.config_version}
            try:
                sf_job = orch.run_produce_and_publish()
                cycle_summary["short_form"] = {"status": sf_job.state.value, "video_id": sf_job.video_id}
            except Exception as exc:
                log.exception("Engine B [SHORT_FORM] isolated failure; Engine A continues.")
                cycle_summary["short_form"] = {"status": "ERROR_ISOLATED", "error": str(exc)}

            try:
                lf_res = LongFormOrchestrator(settings).run()
                cycle_summary["long_form"] = {"status": lf_res.get("status"), "video_id": lf_res.get("video_id")}
            except Exception as exc:
                log.exception("Engine A [LONG_FORM] isolated failure; daily report continues.")
                cycle_summary["long_form"] = {"status": "ERROR_ISOLATED", "error": str(exc)}

            ops = orch.analytics_agent.generate_daily_ops_report(report_dir=settings.output_dir)
            cycle_summary["daily_report_date"] = ops.date
            print(json.dumps(cycle_summary, indent=2, default=str))
        else:
            topics = orch.run_research()
            job = orch.run_produce_and_publish()
            report = orch.run_analytics()
            summary = {
                "dry_run": settings.dry_run,
                "daily_spend_cap_usd": settings.daily_spend_cap_usd,
                "topics_researched": len(topics),
                "video_id": job.video_id,
                "state": job.state.value,
                "qa_passed": bool(job.qa_history and job.qa_history[-1].passed),
                "artifacts": job.artifacts,
                "weekly_report": report.week,
            }
            print(json.dumps(summary, indent=2))
        return 0
    except PipelineDisabledError as exc:
        log.warning("%s", exc)
        return 0


if __name__ == "__main__":
    sys.exit(main())
