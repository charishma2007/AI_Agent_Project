"""APScheduler background jobs for proactive business monitoring and daily reports."""

from datetime import datetime, timezone
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.database import SessionLocal, tenant_scope
from app.models import BusinessOwner, BusinessSettings
from app.services.monitoring_service import generate_business_report, run_business_monitoring_scan

scheduler = BackgroundScheduler(timezone="Asia/Kolkata")


def _job_monitoring_scan():
    db = SessionLocal()
    try:
        owner_ids = [owner_id for (owner_id,) in db.query(BusinessOwner.id).all()]
        for owner_id in owner_ids:
            with tenant_scope(owner_id):
                run_business_monitoring_scan(db, record_history=True)
    finally:
        db.close()


def _job_daily_report():
    db = SessionLocal()
    try:
        owner_ids = [owner_id for (owner_id,) in db.query(BusinessOwner.id).all()]
        for owner_id in owner_ids:
            with tenant_scope(owner_id):
                generate_business_report(db, report_type="DAILY", generated_by="AUTOMATIC")
                db.commit()
    finally:
        db.close()


def start_scheduler():
    if scheduler.running:
        return

    db = SessionLocal()
    try:
        owners = db.query(BusinessOwner.id).order_by(BusinessOwner.id).all()
        settings = None
        for (owner_id,) in owners:
            with tenant_scope(owner_id):
                if settings is None:
                    settings = db.query(BusinessSettings).first()
                run_business_monitoring_scan(db, record_history=False)
        hour = settings.daily_report_hour if settings else 20
        minute = settings.daily_report_minute if settings else 0
    finally:
        db.close()

    scheduler.add_job(
        _job_monitoring_scan,
        trigger=IntervalTrigger(minutes=15),
        id="business_monitoring_scan",
        replace_existing=True,
    )
    scheduler.add_job(
        _job_daily_report,
        trigger=CronTrigger(hour=hour, minute=minute),
        id="daily_business_report",
        replace_existing=True,
    )
    scheduler.start()


def stop_scheduler():
    if scheduler.running:
        scheduler.shutdown(wait=False)
