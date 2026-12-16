import logging
import os
from apscheduler.schedulers.background import BackgroundScheduler

logger = logging.getLogger(__name__)

_SCHEDULER: BackgroundScheduler | None = None
_LOCK_FH = None


def _acquire_scheduler_lock(instance_path: str) -> bool:
    """Prevent duplicate schedulers when multiple workers or reloaders start."""
    global _LOCK_FH
    lock_path = os.path.join(instance_path, "gov_scheduler.lock")
    os.makedirs(instance_path, exist_ok=True)
    try:
        fh = open(lock_path, "a+")
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        _LOCK_FH = fh
        return True
    except Exception:
        return False


def start_government_scheduler(app) -> None:
    """
    Start APScheduler reliably once per host process in Asia/Kolkata timezone.
    Skipped automatically during automated unit tests.
    """
    global _SCHEDULER
    if app.config.get("TESTING") or _SCHEDULER is not None:
        return

    # In Flask debug mode, skip the outer reloader parent process
    if app.debug and os.environ.get("WERKZEUG_RUN_MAIN") != "true":
        return

    if not _acquire_scheduler_lock(app.instance_path):
        logger.info("Government scheduler lock held by another worker; skipping duplicate start.")
        return

    def _run_lifecycle_job():
        with app.app_context():
            try:
                from app.services.gov_lifecycle_service import run_lifecycle_refresh
                summary = run_lifecycle_refresh(trigger_type="scheduler")
                logger.info("Scheduled government lifecycle refresh complete: %s", summary)
            except Exception:
                logger.exception("Scheduled government lifecycle refresh failed.")

    scheduler = BackgroundScheduler(timezone="Asia/Kolkata")
    scheduler.add_job(
        _run_lifecycle_job,
        trigger="interval",
        hours=6,
        id="gov_lifecycle_refresh",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.start()
    _SCHEDULER = scheduler
    logger.info("APScheduler started (timezone=Asia/Kolkata) for Government Recruitment Lifecycle.")
