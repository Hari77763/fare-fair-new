"""Notifications. Messages are always recorded; SMTP delivery is attempted only when SMTP_HOST is set.
SMS and WhatsApp need a provider and the customer's consent, so they are recorded as queued until one is wired in."""
import logging
import smtplib
from email.message import EmailMessage

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import AuditLog, Notification

log = logging.getLogger("farefair.notify")


def notify(db: Session, *, user_id: int | None, to: str | None, kind: str, subject: str, body: str,
           channel: str = "email", template: str | None = None, params: list[str] | None = None) -> Notification:
    n = Notification(user_id=user_id, to=to, channel=channel, kind=kind, subject=subject, body=body, status="queued")
    db.add(n)
    settings = get_settings()
    if channel == "email" and to and settings.smtp_host:
        try:
            msg = EmailMessage()
            msg["Subject"], msg["To"], msg["From"] = subject, to, "no-reply@farefair.example"
            msg.set_content(body)
            with smtplib.SMTP(settings.smtp_host, timeout=5) as s:
                s.send_message(msg)
            n.status = "sent"
        except Exception as exc:
            n.status = "failed"
            log.warning("Email failed: %s", exc)
    elif channel == "whatsapp" and to and template:
        n.status = send_whatsapp(to, template, params or [])
    elif channel == "inapp":
        n.status = "sent"
    else:
        log.info("Notification recorded (%s to %s): %s", channel, to, subject)
    db.flush()
    return n


def send_whatsapp(to: str, template: str, params: list[str]) -> str:
    """Send an approved template message through the WhatsApp Cloud API. Returns 'sent', 'failed' or 'not_configured'."""
    s = get_settings()
    if not (s.whatsapp_token and s.whatsapp_phone_number_id):
        log.info("WhatsApp not configured; message to %s recorded only", to[-4:])
        return "not_configured"
    import httpx

    payload = {"messaging_product": "whatsapp", "to": to.lstrip("+"), "type": "template",
               "template": {"name": template, "language": {"code": s.whatsapp_template_lang},
                            "components": [{"type": "body", "parameters": [{"type": "text", "text": str(p)[:200]} for p in params]}]}}
    try:
        r = httpx.post(f"https://graph.facebook.com/{s.whatsapp_api_version}/{s.whatsapp_phone_number_id}/messages", json=payload,
                       headers={"authorization": f"Bearer {s.whatsapp_token}"}, timeout=8)
        if r.status_code >= 300:
            log.warning("WhatsApp send failed %s: %s", r.status_code, r.text[:200])
            return "failed"
        return "sent"
    except Exception as exc:
        log.warning("WhatsApp send error: %s", exc)
        return "failed"


def audit(db: Session, actor, action: str, entity: str | None = None, entity_id: str | int | None = None, **detail) -> None:
    db.add(AuditLog(actor_id=getattr(actor, "id", None), actor_role=getattr(actor, "role", None), action=action,
                    entity=entity, entity_id=str(entity_id) if entity_id is not None else None, detail=detail))
