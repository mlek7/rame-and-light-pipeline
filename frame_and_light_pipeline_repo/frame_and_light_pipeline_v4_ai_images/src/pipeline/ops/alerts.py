"""Email alert dispatcher supporting Gmail SMTP (zero-cost) and SendGrid."""

from __future__ import annotations

import logging
import smtplib
import uuid
from email.message import EmailMessage
from typing import Literal

from pipeline.config import PipelineSettings
from pipeline.state.models import AlertRecord
from pipeline.state.store import StateStore

logger = logging.getLogger(__name__)


class AlertManager:
    def __init__(self, settings: PipelineSettings, store: StateStore) -> None:
        self.settings = settings
        self.store = store

    def send(
        self,
        *,
        severity: Literal["INFO", "WARNING", "CRITICAL"],
        category: Literal[
            "QA_EXHAUSTED", "QUOTA", "TOKEN_EXPIRY", "SPEND_CAP", "PUBLISH_FAILURE"
        ],
        message: str,
        video_id: str | None = None,
    ) -> AlertRecord:
        record = AlertRecord(
            alert_id=f"{category.lower()}_{uuid.uuid4().hex[:10]}",
            severity=severity,
            category=category,
            message=message,
            video_id=video_id,
        )
        self.store.record_alert(record)
        logger.warning("[%s] %s (video=%s): %s", severity, category, video_id, message)

        if self.settings.dry_run or self.settings.alert_backend == "log_only":
            return record

        recipient = self.settings.resolve_secret("alert_email_to")
        if not recipient:
            logger.info("No ALERT_EMAIL_TO configured; alert persisted to state store only.")
            return record

        subject = f"[{self.settings.brand_name}][{severity}] {category}"
        body = (
            f"Pipeline Alert\n"
            f"Severity: {severity}\n"
            f"Category: {category}\n"
            f"Video ID: {video_id or 'N/A'}\n"
            f"Timestamp: {record.sent_at.isoformat()}\n\n"
            f"{message}\n"
        )

        if self.settings.alert_backend == "gmail_smtp":
            self._send_gmail_smtp(recipient, subject, body)
        elif self.settings.alert_backend == "sendgrid":
            self._send_sendgrid(recipient, subject, body)

        return record

    def _send_gmail_smtp(self, recipient: str, subject: str, body: str) -> None:
        user = self.settings.resolve_secret("gmail_smtp_user")
        app_password = self.settings.resolve_secret("gmail_app_password")
        if not user or not app_password:
            logger.warning("Gmail SMTP credentials missing; skipping outbound email.")
            return

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = user
        msg["To"] = recipient
        msg.set_content(body)

        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=15) as smtp:
            smtp.login(user, app_password)
            smtp.send_message(msg)

    def _send_sendgrid(self, recipient: str, subject: str, body: str) -> None:
        api_key = self.settings.resolve_secret("sendgrid_api_key")
        if not api_key:
            logger.warning("SendGrid API key missing; skipping outbound email.")
            return

        import httpx

        resp = httpx.post(
            "https://api.sendgrid.com/v3/mail/send",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "personalizations": [{"to": [{"email": recipient}]}],
                "from": {"email": self.settings.gmail_smtp_user or recipient},
                "subject": subject,
                "content": [{"type": "text/plain", "value": body}],
            },
            timeout=15.0,
        )
        resp.raise_for_status()
