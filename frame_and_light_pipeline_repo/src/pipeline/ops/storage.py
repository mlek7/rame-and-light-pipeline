"""Media staging helpers for Instagram Reels HTTPS handoff: zero-cost Supabase Storage & optional GCS."""

from __future__ import annotations

import datetime
import logging
from pathlib import Path

import httpx

from pipeline.config import PipelineSettings

logger = logging.getLogger(__name__)


def upload_to_supabase_storage(
    *,
    video_id: str,
    mp4_path: Path,
    settings: PipelineSettings,
) -> tuple[str | None, str | None]:
    """Upload MP4 temporarily to free-tier Supabase Storage (no credit card) and return (object_path, signed_url)."""
    supa_url = settings.resolve_secret("supabase_url")
    supa_key = settings.resolve_secret("supabase_service_role_key")
    if settings.dry_run or not (supa_url and supa_key) or not mp4_path.exists():
        return None, None

    base = supa_url.rstrip("/")
    bucket = settings.supabase_bucket
    object_path = f"staging/{video_id}/{mp4_path.name}"
    headers = {
        "Authorization": f"Bearer {supa_key}",
        "apikey": supa_key,
    }

    upload_resp = httpx.post(
        f"{base}/storage/v1/object/{bucket}/{object_path}",
        headers={**headers, "Content-Type": "video/mp4", "x-upsert": "true"},
        content=mp4_path.read_bytes(),
        timeout=120.0,
    )
    upload_resp.raise_for_status()

    # Create a 2-hour signed URL so bucket can remain private
    sign_resp = httpx.post(
        f"{base}/storage/v1/object/sign/{bucket}/{object_path}",
        headers={**headers, "Content-Type": "application/json"},
        json={"expiresIn": 7200},
        timeout=20.0,
    )
    sign_resp.raise_for_status()
    signed_rel = sign_resp.json().get("signedURL") or sign_resp.json().get("signedUrl")
    if not signed_rel:
        raise RuntimeError(f"Supabase sign response missing signedURL: {sign_resp.json()}")

    signed_url = signed_rel if signed_rel.startswith("http") else f"{base}/storage/v1{signed_rel}"
    logger.info("Staged %s on Supabase Storage (%s/%s) with 2h signed URL.", mp4_path.name, bucket, object_path)
    return object_path, signed_url


def delete_from_supabase_storage(
    *,
    object_path: str | None,
    settings: PipelineSettings,
) -> None:
    """Clean up temporary staged MP4 immediately after publishing so free-tier storage stays at 0 MB."""
    if not object_path or settings.dry_run:
        return
    supa_url = settings.resolve_secret("supabase_url")
    supa_key = settings.resolve_secret("supabase_service_role_key")
    if not (supa_url and supa_key):
        return
    base = supa_url.rstrip("/")
    bucket = settings.supabase_bucket
    try:
        resp = httpx.delete(
            f"{base}/storage/v1/object/{bucket}/{object_path}",
            headers={"Authorization": f"Bearer {supa_key}", "apikey": supa_key},
            timeout=20.0,
        )
        resp.raise_for_status()
        logger.info("Deleted temporary staged file from Supabase Storage: %s/%s", bucket, object_path)
    except Exception as exc:
        logger.warning("Failed to delete temporary Supabase staged file %s: %s", object_path, exc)


def upload_artifacts_to_gcs(
    *,
    video_id: str,
    artifacts: dict[str, str],
    settings: PipelineSettings,
) -> tuple[dict[str, str], str | None]:
    """Upload rendered deliverables to GCS and generate a 2-hour v4 signed URL for Instagram Reels."""
    if settings.dry_run or not settings.gcs_bucket_name:
        return {}, None

    import google.auth  # type: ignore
    from google.auth.transport.requests import Request  # type: ignore
    from google.cloud import storage  # type: ignore

    credentials, project_id = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    client = storage.Client(project=settings.gcp_project_id or project_id, credentials=credentials)
    bucket = client.bucket(settings.gcs_bucket_name)

    upload_keys = ("mp4", "cover", "timestamps", "qa_report", "metadata")
    gcs_uris: dict[str, str] = {}
    mp4_blob = None

    for key in upload_keys:
        local_str = artifacts.get(key)
        if not local_str:
            continue
        local_path = Path(local_str)
        if not local_path.exists():
            continue
        blob_name = f"videos/{video_id}/{local_path.name}"
        blob = bucket.blob(blob_name)
        content_type = (
            "video/mp4"
            if local_path.suffix == ".mp4"
            else "image/png"
            if local_path.suffix == ".png"
            else "application/json"
        )
        blob.upload_from_filename(str(local_path), content_type=content_type)
        gcs_uris[f"gcs_{key}"] = f"gs://{settings.gcs_bucket_name}/{blob_name}"
        if key == "mp4":
            mp4_blob = blob

    signed_url: str | None = None
    if mp4_blob is not None:
        if not credentials.valid:
            credentials.refresh(Request())
        sa_email = getattr(credentials, "service_account_email", None)
        sign_kwargs = {
            "version": "v4",
            "expiration": datetime.timedelta(hours=2),
            "method": "GET",
        }
        if sa_email and hasattr(credentials, "token"):
            sign_kwargs["service_account_email"] = sa_email
            sign_kwargs["access_token"] = credentials.token
        signed_url = mp4_blob.generate_signed_url(**sign_kwargs)
        logger.info("Uploaded %d artifacts to gs://%s/videos/%s/", len(gcs_uris), settings.gcs_bucket_name, video_id)

    return gcs_uris, signed_url


def stage_media_for_publish(
    *,
    video_id: str,
    artifacts: dict[str, str],
    settings: PipelineSettings,
) -> tuple[dict[str, str], str | None, str | None]:
    """Stage media via zero-cost Supabase Storage (preferred for GitHub Actions) or optional GCS."""
    if settings.dry_run:
        return {}, None, None

    if settings.resolve_secret("supabase_url") and settings.resolve_secret("supabase_service_role_key"):
        obj_path, signed_url = upload_to_supabase_storage(
            video_id=video_id,
            mp4_path=Path(artifacts["mp4"]),
            settings=settings,
        )
        return {}, signed_url, obj_path

    if settings.pipeline_env == "cloud" and settings.gcs_bucket_name:
        gcs_uris, signed_url = upload_artifacts_to_gcs(
            video_id=video_id,
            artifacts=artifacts,
            settings=settings,
        )
        return gcs_uris, signed_url, None

    return {}, None, None
