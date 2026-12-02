"""Celery worker. Run: celery -A app.worker worker -l info   and   celery -A app.worker beat -l info"""
import asyncio

from celery import Celery

from app.core.config import get_settings
from app.core.db import SessionLocal

settings = get_settings()
celery = Celery("farefair", broker=settings.redis_url, backend=settings.redis_url)
celery.conf.beat_schedule = {
    "check-price-alerts": {"task": "app.worker.check_price_alerts", "schedule": 60 * 30},
    "release-expired-holds": {"task": "app.worker.release_holds", "schedule": 60},
}
celery.conf.timezone = "UTC"


@celery.task(name="app.worker.check_price_alerts")
def check_price_alerts() -> int:
    from app.notifications import check_all_alerts

    with SessionLocal() as db:
        return len(asyncio.run(check_all_alerts(db)))


@celery.task(name="app.worker.release_holds")
def release_holds() -> int:
    from app.services.seats import release_expired_holds

    with SessionLocal() as db:
        return release_expired_holds(db)
