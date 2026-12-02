"""APScheduler background jobs for proactive business monitoring and daily reports."""

from datetime import datetime, timezone
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.database import SessionLocal
from app.models import BusinessSettings
from app.services.monitoring_service import generate_business_report, run_business_monitoring_scan

scheduler = BackgroundScheduler(timezone="Asia/Kolkata")


def _job_monitoring_scan():
    db = SessionLocal()
    try:
        run_business_monitoring_scan(db, record_history=True)
    finally:
        db.close()


def _job_daily_report():
    db = SessionLocal()
    try:
        generate_business_report(db, report_type="DAILY", generated_by="AUTOMATIC")
        db.commit()
    finally:
        db.close()


def start_scheduler():
    if scheduler.running:
        return

    db = SessionLocal()
    try:
        settings = db.query(BusinessSettings).first()
        hour = settings.daily_report_hour if settings else 20
        minute = settings.daily_report_minute if settings else 0
        # Run an initial scan at startup (without cluttering history on every restart)
        run_business_monitoring_scan(db, record_history=False)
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
