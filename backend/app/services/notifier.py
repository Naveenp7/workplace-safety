"""Supervisor alerts over free channels: in-app (live dashboard), Telegram bot, e-mail (SMTP),
WhatsApp (CallMeBot) and a generic webhook. Every delivery attempt is logged."""
from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Optional

import httpx
from sqlalchemy import select

from app.config import settings
from app.db.session import SessionLocal
from app.models import Notification, SafetyEvent, Supervisor, Worker
from app.services.settings_service import settings_service
from app.streaming.hub import hub

logger = logging.getLogger(__name__)

SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2, "critical": 3}
TYPE_LABEL = {
    "ppe_violation": "PPE VIOLATION",
    "restricted_area": "RESTRICTED AREA ENTRY",
    "fall_detected": "FALL DETECTED",
    "unsafe_posture": "UNSAFE POSTURE",
    "obstacle_detected": "WALKWAY OBSTRUCTION",
    "test": "TEST ALERT",
}
ICON = {"critical": "\U0001F6A8", "high": "⚠️", "medium": "\U0001F7E0", "low": "ℹ️"}


def build_message(event: SafetyEvent, worker: Optional[Worker]) -> str:
    when = event.timestamp.astimezone().strftime("%d %b %Y, %I:%M:%S %p") if event.timestamp else ""
    lines = [
        f"{ICON.get(event.severity, '')} {TYPE_LABEL.get(event.event_type, event.event_type.upper())} - {event.severity.upper()}",
        "",
        event.description or event.title,
    ]
    lines.append(f"Worker: {event.worker_name or 'Unidentified'}")
    if worker and worker.phone:
        lines.append(f"Worker phone: {worker.phone}")
    if worker and worker.department:
        lines.append(f"Department: {worker.department}")
    if event.zone_name:
        lines.append(f"Zone: {event.zone_name}")
    lines.append(f"Camera: {event.camera_name or '-'}")
    lines.append(f"Site: {settings_service.get('site_name')}")
    lines.append(f"Time: {when}")
    base = (settings_service.get("public_base_url") or "").rstrip("/")
    if base:
        lines.append(f"Details: {base}/events?id={event.id}")
    if event.event_type in ("ppe_violation", "restricted_area"):
        lines.append("")
        lines.append("Please contact the worker and make sure the issue is fixed.")
    elif event.event_type == "fall_detected":
        lines.append("")
        lines.append("Check on the worker immediately and call first aid if needed.")
    return "\n".join(lines)


def _snapshot_file(event: SafetyEvent) -> Optional[Path]:
    rel = event.crop_path if event.event_type in ("ppe_violation",) and event.crop_path else event.snapshot_path
    if not rel:
        return None
    p = settings.SNAPSHOT_DIR / rel.replace("/snapshots/", "", 1)
    return p if p.exists() else None


class Notifier:
    def __init__(self) -> None:
        self._client: Optional[httpx.AsyncClient] = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=15)
        return self._client

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()

    @staticmethod
    def recipients(supervisors: list[Supervisor], event: SafetyEvent) -> list[Supervisor]:
        out = []
        for s in supervisors:
            if not s.is_active:
                continue
            if SEVERITY_RANK.get(event.severity, 0) < SEVERITY_RANK.get(s.min_severity or "low", 0):
                continue
            if s.event_types and event.event_type not in s.event_types:
                continue
            if s.receive_all or (event.zone_id and event.zone_id in (s.zone_ids or [])) or \
                    (event.camera_id and event.camera_id in (s.camera_ids or [])):
                out.append(s)
            elif not s.zone_ids and not s.camera_ids:
                out.append(s)  # supervisor without assignment covers the whole site
        return out

    async def dispatch(self, event_id: int) -> None:
        try:
            async with SessionLocal() as db:
                event = await db.get(SafetyEvent, event_id)
                if event is None:
                    return
                worker = await db.get(Worker, event.worker_id) if event.worker_id else None
                sups = (await db.execute(select(Supervisor))).scalars().all()
                targets = self.recipients(list(sups), event)
                message = build_message(event, worker)
                image = _snapshot_file(event)
                logs: list[Notification] = []

                if settings_service.get("notify_in_app"):
                    hub.broadcast({
                        "type": "notification",
                        "event_id": event.id,
                        "event_type": event.event_type,
                        "severity": event.severity,
                        "title": event.title,
                        "message": event.description,
                        "camera_name": event.camera_name,
                        "zone_name": event.zone_name,
                        "worker_name": event.worker_name,
                        "snapshot": event.crop_path or event.snapshot_path,
                        "supervisors": [s.name for s in targets],
                        "timestamp": event.timestamp.isoformat() if event.timestamp else None,
                    })
                    logs.append(Notification(event_id=event.id, recipient="Live dashboard", channel="in_app",
                                             status="sent", message=event.title))

                jobs = []
                for s in targets:
                    for ch in s.channels or []:
                        if ch != "in_app":
                            jobs.append((s, ch, self._send(ch, s, message, image)))
                if settings_service.get("webhook_url"):
                    jobs.append((None, "webhook", self._webhook(event, message)))
                results = await asyncio.gather(*(j[2] for j in jobs), return_exceptions=True)
                for (s, ch, _), res in zip(jobs, results):
                    ok, info = (False, str(res)) if isinstance(res, Exception) else res
                    logs.append(Notification(event_id=event.id, supervisor_id=s.id if s else None,
                                             recipient=(s.name if s else settings_service.get("webhook_url")),
                                             channel=ch, status="sent" if ok else "failed",
                                             message=message[:2000], error="" if ok else info[:500]))
                    if not ok:
                        logger.warning("Notification via %s to %s failed: %s", ch, s.name if s else "webhook", info)
                db.add_all(logs)
                await db.commit()
                if targets:
                    hub.broadcast({"type": "notification_log", "event_id": event.id,
                                   "sent": sum(1 for l in logs if l.status == "sent"),
                                   "failed": sum(1 for l in logs if l.status == "failed")})
        except Exception:
            logger.exception("Notification dispatch failed for event %s", event_id)

    async def _send(self, channel: str, s: Supervisor, message: str, image: Optional[Path]) -> tuple[bool, str]:
        if channel == "telegram":
            return await self.telegram(s.telegram_chat_id, message, image)
        if channel == "email":
            return await self.email(s.email, message, image)
        if channel == "whatsapp":
            return await self.whatsapp(s.phone, s.whatsapp_apikey, message)
        return False, f"Unknown channel {channel}"

    async def telegram(self, chat_id: str, message: str, image: Optional[Path]) -> tuple[bool, str]:
        token = settings_service.get("telegram_bot_token")
        if not token:
            return False, "Telegram bot token not configured (Settings > Notifications)"
        if not chat_id:
            return False, "Supervisor has no Telegram chat ID"
        base = f"https://api.telegram.org/bot{token}"
        if image is not None:
            with open(image, "rb") as fh:
                r = await self.client.post(f"{base}/sendPhoto", data={"chat_id": chat_id, "caption": message[:1024]},
                                           files={"photo": (image.name, fh.read(), "image/jpeg")})
        else:
            r = await self.client.post(f"{base}/sendMessage", data={"chat_id": chat_id, "text": message})
        return (r.status_code == 200, r.text[:300])

    async def email(self, to: str, message: str, image: Optional[Path]) -> tuple[bool, str]:
        host, user, pwd = settings_service.get("smtp_host"), settings_service.get("smtp_user"), settings_service.get("smtp_password")
        if not (host and user and pwd):
            return False, "SMTP not configured (Settings > Notifications)"
        if not to:
            return False, "Supervisor has no e-mail address"
        msg = EmailMessage()
        msg["Subject"] = message.splitlines()[0]
        msg["From"] = settings_service.get("smtp_from") or user
        msg["To"] = to
        msg.set_content(message)
        if image is not None:
            msg.add_attachment(image.read_bytes(), maintype="image", subtype="jpeg", filename=image.name)
        port = int(settings_service.get("smtp_port") or 587)

        def _send() -> None:
            ctx = ssl.create_default_context()
            if port == 465:
                with smtplib.SMTP_SSL(host, port, context=ctx, timeout=20) as srv:
                    srv.login(user, pwd)
                    srv.send_message(msg)
            else:
                with smtplib.SMTP(host, port, timeout=20) as srv:
                    srv.starttls(context=ctx)
                    srv.login(user, pwd)
                    srv.send_message(msg)

        await asyncio.to_thread(_send)
        return True, ""

    async def whatsapp(self, phone: str, apikey: str, message: str) -> tuple[bool, str]:
        if not phone or not apikey:
            return False, "WhatsApp needs the supervisor's phone and CallMeBot API key"
        r = await self.client.get("https://api.callmebot.com/whatsapp.php",
                                  params={"phone": phone.replace(" ", ""), "text": message, "apikey": apikey})
        ok = r.status_code == 200 and "error" not in r.text.lower()[:200]
        return ok, r.text[:300]

    async def _webhook(self, event: SafetyEvent, message: str) -> tuple[bool, str]:
        payload = {
            "id": event.id, "type": event.event_type, "severity": event.severity, "title": event.title,
            "description": event.description, "camera": event.camera_name, "zone": event.zone_name,
            "worker": event.worker_name, "timestamp": event.timestamp.isoformat() if event.timestamp else None,
            "snapshot": event.snapshot_path, "text": message,
        }
        r = await self.client.post(settings_service.get("webhook_url"), json=payload)
        return (200 <= r.status_code < 300, r.text[:300])

    async def send_test(self, s: Supervisor) -> list[dict]:
        message = (f"{ICON['low']} TEST ALERT from SafetyAI ({settings_service.get('site_name')})\n\n"
                   f"Hello {s.name}, this is a test. You will receive safety alerts here.\n"
                   f"Time: {datetime.now().strftime('%d %b %Y, %I:%M %p')}")
        out = []
        for ch in s.channels or []:
            if ch == "in_app":
                hub.broadcast({"type": "notification", "event_type": "test", "severity": "low",
                               "title": f"Test alert for {s.name}", "message": "In-app alerts are working.",
                               "timestamp": datetime.now().isoformat()})
                out.append({"channel": ch, "ok": True, "info": "Shown on the dashboard"})
                continue
            try:
                ok, info = await self._send(ch, s, message, None)
            except Exception as exc:
                ok, info = False, str(exc)
            out.append({"channel": ch, "ok": ok, "info": "" if ok else info})
        return out


notifier = Notifier()
