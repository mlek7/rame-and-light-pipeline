"""Backward-compatible, backup-first local state migrations for Frame & Light V8."""

from __future__ import annotations

import json
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

CURRENT_SCHEMA_VERSION = 2


def _read_json(path: Path) -> Any:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json_atomic(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    tmp.replace(path)


def migrate_local_state(data_dir: Path) -> dict[str, Any]:
    """Safely upgrade V5/V6/V7 JSON state files to V8 schema v2 without losing history or user config."""
    data_dir.mkdir(parents=True, exist_ok=True)
    meta_path = data_dir / "schema_version.json"
    meta = _read_json(meta_path) or {}
    from_version = int(meta.get("version", 1))

    if from_version >= CURRENT_SCHEMA_VERSION:
        for reg_name in ("asset_registry.json", "evidence_registry.json", "daily_ops_reports.json"):
            p = data_dir / reg_name
            if not p.exists():
                _write_json_atomic(p, {})
        return {"migrated": False, "version": from_version, "backup_dir": None, "updated_files": []}

    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_dir = data_dir / ".backups" / f"pre_v8_{ts}"
    existing_json = [p for p in data_dir.glob("*.json") if p.is_file()]
    if existing_json:
        backup_dir.mkdir(parents=True, exist_ok=True)
        for src in existing_json:
            shutil.copy2(src, backup_dir / src.name)

    updated_files: list[str] = []

    cfg_path = data_dir / "config_system.json"
    cfg = _read_json(cfg_path)
    if isinstance(cfg, dict):
        cfg.setdefault("longform_enabled", True)
        cfg.setdefault("shortform_enabled", True)
        cfg.setdefault("max_weekly_longform_publishes", 4)
        cfg["schema_version"] = CURRENT_SCHEMA_VERSION
        _write_json_atomic(cfg_path, cfg)
        updated_files.append(cfg_path.name)

    topics_path = data_dir / "topics.json"
    topics = _read_json(topics_path)
    if isinstance(topics, dict):
        changed = False
        for item in topics.values():
            if isinstance(item, dict) and "pipeline_type" not in item:
                item["pipeline_type"] = "SHORT_FORM"
                changed = True
        if changed:
            _write_json_atomic(topics_path, topics)
            updated_files.append(topics_path.name)

    videos_path = data_dir / "videos.json"
    videos = _read_json(videos_path)
    if isinstance(videos, dict):
        changed = False
        for item in videos.values():
            if isinstance(item, dict):
                if "pipeline_type" not in item:
                    item["pipeline_type"] = "SHORT_FORM"
                    changed = True
                if "config_version" not in item:
                    item["config_version"] = "v6"
                    changed = True
        if changed:
            _write_json_atomic(videos_path, videos)
            updated_files.append(videos_path.name)

    lf_videos_path = data_dir / "longform_videos.json"
    lf_videos = _read_json(lf_videos_path)
    if isinstance(lf_videos, dict):
        changed = False
        for item in lf_videos.values():
            if isinstance(item, dict):
                if "pipeline_type" not in item:
                    item["pipeline_type"] = "LONG_FORM"
                    changed = True
                if "stage" not in item:
                    item["stage"] = item.get("status", "PUBLISHED")
                    changed = True
        if changed:
            _write_json_atomic(lf_videos_path, lf_videos)
            updated_files.append(lf_videos_path.name)

    da_path = data_dir / "daily_analytics.json"
    da = _read_json(da_path)
    if isinstance(da, dict):
        changed = False
        for item in da.values():
            if isinstance(item, dict) and "pipeline_type" not in item:
                vid = str(item.get("video_id", ""))
                item["pipeline_type"] = "LONG_FORM" if vid.startswith("lf_") else "SHORT_FORM"
                changed = True
        if changed:
            _write_json_atomic(da_path, da)
            updated_files.append(da_path.name)

    for reg_name in ("asset_registry.json", "evidence_registry.json", "daily_ops_reports.json"):
        p = data_dir / reg_name
        if not p.exists():
            _write_json_atomic(p, {})
            updated_files.append(reg_name)

    _write_json_atomic(
        meta_path,
        {
            "version": CURRENT_SCHEMA_VERSION,
            "migrated_from": from_version,
            "migrated_at": ts,
            "backup_dir": str(backup_dir) if existing_json else None,
        },
    )
    updated_files.append(meta_path.name)
    logger.info("Migrated local state %s -> schema v%d (%d files updated).", data_dir, CURRENT_SCHEMA_VERSION, len(updated_files))
    return {
        "migrated": True,
        "from_version": from_version,
        "version": CURRENT_SCHEMA_VERSION,
        "backup_dir": str(backup_dir) if existing_json else None,
        "updated_files": updated_files,
    }
