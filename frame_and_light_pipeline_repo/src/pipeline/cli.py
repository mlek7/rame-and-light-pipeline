"""CLI entrypoint for local --dry-run and Cloud Run Jobs execution."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from pipeline.config import load_settings
from pipeline.ops.guardrails import PipelineDisabledError
from pipeline.orchestrator import PipelineOrchestrator


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="photo-pipeline",
        description="Autonomous photography-explainer motion graphics pipeline.",
    )
    parser.add_argument(
        "job",
        choices=["run", "research", "produce", "analytics", "longform"],
        default="run",
        nargs="?",
        help="Job to execute: 'run' (end-to-end Shorts), 'research', 'produce', 'analytics', or 'longform' (16:9 YouTube documentary).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run locally with local JSON state, edge-tts neural fallback, procedural audio, and zero live uploads.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Override output artifact directory.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Override local state directory.",
    )
    parser.add_argument(
        "--voice",
        type=str,
        default=None,
        help="Override edge-tts voice (e.g. en-US-AndrewNeural or en-GB-SoniaNeural).",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    )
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

    try:
        if args.job == "longform":
            from pipeline.longform.pipeline import LongFormOrchestrator

            lf_orch = LongFormOrchestrator(settings)
            result = lf_orch.run()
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
        else:  # "run" end-to-end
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
        logging.getLogger(__name__).warning("%s", exc)
        return 0


if __name__ == "__main__":
    sys.exit(main())
