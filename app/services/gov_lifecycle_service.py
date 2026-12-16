import logging
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from app.extensions import db
from app.models import (
    GovernmentJob,
    GovernmentJobRevision,
    GovernmentSyncLog,
    Notification,
    User,
    UserJobApplication,
    UserReminderSetting,
)

logger = logging.getLogger(__name__)

IST_TZ = ZoneInfo("Asia/Kolkata")
TERMINAL_OR_EVENT_STATUSES = {
    "Admit Card Released",
    "Exam Scheduled",
    "Exam Completed",
    "Result Published",
    "Cancelled",
    "Postponed",
}


def now_ist() -> datetime:
    return datetime.now(IST_TZ)


def today_ist() -> date:
    return now_ist().date()


def compute_lifecycle_status(job: GovernmentJob, ref_date: date | None = None) -> tuple[str, bool]:
    """
    Compute deterministic application lifecycle status and archive flag using Asia/Kolkata date boundaries.
    Never confuses application closing dates with exam dates.
    Returns (recruitment_status, is_archived).
    """
    current_date = ref_date or today_ist()
    current_status = (job.recruitment_status or "").strip()

    # Preserve explicit administrative/official event states (Cancelled, Postponed, Result Published, etc.)
    if current_status in {"Cancelled", "Postponed", "Result Published", "Exam Completed"}:
        archived = current_status in {"Cancelled", "Result Published", "Exam Completed"} or (
            job.application_last_date is not None and current_date > job.application_last_date
        )
        return current_status, archived

    if current_status in {"Admit Card Released", "Exam Scheduled"}:
        # Application deadline already passed for exam-stage posts -> keep out of Active Applications
        archived = bool(job.application_last_date and current_date > job.application_last_date)
        return current_status, archived

    if job.application_last_date and current_date > job.application_last_date:
        return "Application Closed", True

    if job.application_start_date and current_date < job.application_start_date:
        return "Upcoming", False

    if job.application_last_date:
        days_left = (job.application_last_date - current_date).days
        if 0 <= days_left <= 5:
            return "Closing Soon", False

    return "Application Open", False


def validate_government_job_dates(
    start_date: date,
    last_date: date,
    exam_date: date | None = None,
) -> tuple[bool, str]:
    if not start_date or not last_date:
        return False, "Application start date and closing date are required."
    if last_date < start_date:
        return False, "Application closing date cannot be earlier than application start date."
    if exam_date and exam_date < start_date:
        return False, "Exam date cannot be earlier than application start date."
    return True, ""


def record_revision(
    job: GovernmentJob,
    field: str,
    old_val,
    new_val,
    reason: str,
    changed_by: str = "System Scheduler",
) -> None:
    if str(old_val) == str(new_val):
        return
    db.session.add(
        GovernmentJobRevision(
            government_job_id=job.id,
            changed_field=field,
            old_value=str(old_val)[:300] if old_val is not None else None,
            new_value=str(new_val)[:300] if new_val is not None else None,
            change_reason=reason[:300],
            changed_by=changed_by[:100],
        )
    )


def upsert_government_notification(payload: dict, source_org=None, changed_by: str = "Source Adapter") -> str:
    """
    Validate, deduplicate, detect revisions or source conflicts, and persist a government notification.
    Returns one of: 'discovered', 'updated', 'duplicate', 'conflict', 'invalid'.
    """
    notif_num = (payload.get("notification_number") or "").strip()
    post_name = (payload.get("post_name") or "").strip()
    dept = (payload.get("department") or "").strip()
    official_url = (payload.get("official_notification_url") or "").strip()

    if not notif_num or not post_name or not dept or not official_url.startswith(("http://", "https://")):
        return "invalid"

    start_dt = payload.get("application_start_date")
    last_dt = payload.get("application_last_date")
    exam_dt = payload.get("exam_date")
    ok_dates, _ = validate_government_job_dates(start_dt, last_dt, exam_dt)
    if not ok_dates:
        return "invalid"

    vacancies = payload.get("total_vacancies")
    if vacancies is not None and int(vacancies) < 0:
        return "invalid"

    # Duplicate / existing check by notification_number (case-insensitive) or exact official URL + post
    existing = GovernmentJob.query.filter(
        db.func.lower(GovernmentJob.notification_number) == notif_num.lower()
    ).first()

    if existing:
        is_revision = bool(payload.get("is_revision"))
        incoming_source = (payload.get("source") or "").strip()
        different_source = incoming_source and existing.source and incoming_source.lower() != existing.source.lower()

        date_changed = existing.application_last_date != last_dt
        exam_changed = exam_dt is not None and existing.exam_date != exam_dt
        vac_changed = vacancies is not None and existing.total_vacancies != vacancies
        status_override = payload.get("recruitment_status")
        status_changed = status_override in {"Postponed", "Cancelled", "Admit Card Released", "Result Published"} and status_override != existing.recruitment_status

        if not (date_changed or exam_changed or vac_changed or status_changed):
            # Touch last_verified timestamp cleanly
            existing.last_verified_date = today_ist()
            existing.last_verified_at = datetime.now(timezone.utc).replace(tzinfo=None)
            return "duplicate"

        if different_source and not is_revision:
            # Two official sources conflict -> flag for admin manual verification
            existing.verification_status = "Conflicting"
            record_revision(
                existing,
                "conflict_detected",
                f"last_date={existing.application_last_date}, vacancies={existing.total_vacancies}",
                f"last_date={last_dt}, vacancies={vacancies} (from {incoming_source})",
                "Conflicting parameters received from another source; flagged for admin verification.",
                changed_by=changed_by,
            )
            return "conflict"

        # Apply official revision (extended deadline, postponed exam, or status update)
        if date_changed:
            record_revision(existing, "application_last_date", existing.application_last_date, last_dt, payload.get("revision_note") or "Revised official deadline", changed_by)
            existing.application_last_date = last_dt
        if exam_changed:
            record_revision(existing, "exam_date", existing.exam_date, exam_dt, payload.get("revision_note") or "Updated official exam schedule", changed_by)
            existing.exam_date = exam_dt
            existing.exam_date_display = exam_dt.strftime("%d %b %Y")
        if vac_changed:
            record_revision(existing, "total_vacancies", existing.total_vacancies, vacancies, payload.get("revision_note") or "Revised vacancy count", changed_by)
            existing.total_vacancies = vacancies
            existing.vacancies_display = str(vacancies)
        if status_changed:
            record_revision(existing, "recruitment_status", existing.recruitment_status, status_override, payload.get("revision_note") or f"Status updated to {status_override}", changed_by)
            existing.recruitment_status = status_override

        existing.revision_number = (existing.revision_number or 1) + 1
        existing.revision_note = payload.get("revision_note") or "Revised from official notification"
        existing.last_source_update = datetime.now(timezone.utc).replace(tzinfo=None)
        existing.last_verified_date = today_ist()
        existing.last_verified_at = datetime.now(timezone.utc).replace(tzinfo=None)
        new_status, archived = compute_lifecycle_status(existing)
        existing.recruitment_status = new_status
        existing.is_archived = archived
        existing.archived_at = datetime.now(timezone.utc).replace(tzinfo=None) if archived else None
        return "updated"

    # Insert new notification
    new_job = GovernmentJob(
        source_id=source_org.id if source_org else payload.get("source_id"),
        recruitment_name=payload["recruitment_name"][:220],
        department=dept[:200],
        recruitment_board=(payload.get("recruitment_board") or "Official Authority")[:120],
        exam_category=(payload.get("exam_category") or "Central Government")[:80],
        job_type=(payload.get("job_type") or "Technical")[:40],
        post_name=post_name[:180],
        notification_number=notif_num[:100],
        total_vacancies=vacancies,
        vacancies_display=str(vacancies) if vacancies is not None else "Not Specified in Official Notification",
        educational_qualification=(payload.get("educational_qualification") or "See Official Notification")[:220],
        min_age=int(payload.get("min_age") or 18),
        max_age=int(payload.get("max_age") or 30),
        age_cutoff_date=payload.get("age_cutoff_date") or last_dt,
        category_relaxations_json=payload.get("category_relaxations_json"),
        required_certificates=payload.get("required_certificates"),
        experience_required_years=float(payload.get("experience_required_years") or 0.0),
        nationality_condition=payload.get("nationality_condition") or "Indian Citizen",
        physical_standards=payload.get("physical_standards"),
        other_conditions=payload.get("other_conditions"),
        selection_process=payload.get("selection_process"),
        application_fee=payload.get("application_fee"),
        location=(payload.get("location") or "All India")[:150],
        state_name=(payload.get("state_name") or "All India")[:100],
        salary_pay_level=payload.get("salary_pay_level"),
        salary_min_approx=payload.get("salary_min_approx"),
        original_notification_date=payload.get("original_notification_date") or start_dt,
        application_start_date=start_dt,
        application_last_date=last_dt,
        exam_date=exam_dt,
        exam_date_display=exam_dt.strftime("%d %b %Y") if exam_dt else (payload.get("exam_date_display") or "Not Specified in Official Notification"),
        admit_card_date=payload.get("admit_card_date"),
        answer_key_date=payload.get("answer_key_date"),
        result_date=payload.get("result_date"),
        official_notification_url=official_url[:500],
        application_url=(payload.get("application_url") or official_url)[:500],
        source=(payload.get("source") or official_url)[:200],
        last_verified_date=today_ist(),
        last_verified_at=datetime.now(timezone.utc).replace(tzinfo=None),
        last_source_update=datetime.now(timezone.utc).replace(tzinfo=None),
        recruitment_status=payload.get("recruitment_status") or "Application Open",
        verification_status=payload.get("verification_status") or "Pending Review",
        is_demo_data=False,
    )
    new_status, archived = compute_lifecycle_status(new_job)
    new_job.recruitment_status = new_status
    new_job.is_archived = archived
    if archived:
        new_job.archived_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.session.add(new_job)
    db.session.flush()
    return "discovered"


def generate_user_reminders(ref_date: date | None = None) -> int:
    """
    Create verified in-app deadline & exam reminders for users who saved or tracked jobs
    according to their `UserReminderSetting`. Only counts notifications persisted in DB.
    """
    current_date = ref_date or today_ist()
    delivered = 0

    users = User.query.filter_by(role="user", is_active=True).all()
    for user in users:
        prefs = UserReminderSetting.query.filter_by(user_id=user.id).first()
        closing_days = prefs.remind_closing_days if prefs else 5
        exam_days = prefs.remind_exam_days if prefs else 7

        tracked_apps = UserJobApplication.query.filter_by(user_id=user.id).all()
        tracked_ids = {a.government_job_id for a in tracked_apps}
        for sj in user.saved_jobs:
            if sj.job_sector == "government" and sj.government_job_id:
                tracked_ids.add(sj.government_job_id)

        for gid in tracked_ids:
            gj = db.session.get(GovernmentJob, gid)
            if not gj or gj.verification_status != "Confirmed":
                continue

            # Closing deadline reminder
            if not gj.is_archived and gj.application_last_date:
                days_left = (gj.application_last_date - current_date).days
                if 0 <= days_left <= closing_days:
                    title = f"Deadline Approaching ({days_left}d left): {gj.post_name[:90]}"
                    if not Notification.query.filter_by(user_id=user.id, title=title).first():
                        db.session.add(
                            Notification(
                                user_id=user.id,
                                title=title,
                                message=f"Official closing date for {gj.notification_number} is {gj.application_last_date.strftime('%d %b %Y')}. Verify on {gj.official_notification_url}.",
                                notification_type="Government Recruitment",
                                link_url=f"/jobs/government/{gj.id}",
                            )
                        )
                        delivered += 1

            # Exam date approaching reminder
            if gj.exam_date:
                ex_days = (gj.exam_date - current_date).days
                if 0 <= ex_days <= exam_days:
                    title = f"Exam Approaching ({ex_days}d left): {gj.post_name[:90]}"
                    if not Notification.query.filter_by(user_id=user.id, title=title).first():
                        db.session.add(
                            Notification(
                                user_id=user.id,
                                title=title,
                                message=f"Scheduled exam date for {gj.notification_number} is {gj.exam_date.strftime('%d %b %Y')}.",
                                notification_type="Government Recruitment",
                                link_url=f"/jobs/government/{gj.id}",
                            )
                        )
                        delivered += 1

    if delivered:
        db.session.commit()
    return delivered


def run_lifecycle_refresh(trigger_type: str = "scheduler", ref_date: date | None = None) -> dict:
    """
    Refresh application statuses, archive expired jobs, mark stale records,
    generate deadline reminders, and write a structured `GovernmentSyncLog`.
    """
    current_date = ref_date or today_ist()
    started = datetime.now(timezone.utc).replace(tzinfo=None)
    updated = 0
    archived_cnt = 0
    stale_cnt = 0

    for gj in GovernmentJob.query.all():
        new_status, should_archive = compute_lifecycle_status(gj, ref_date=current_date)
        changed = False
        if gj.recruitment_status != new_status:
            record_revision(gj, "recruitment_status", gj.recruitment_status, new_status, f"Lifecycle refresh ({current_date.isoformat()})", changed_by="System Scheduler")
            gj.recruitment_status = new_status
            changed = True
        if gj.is_archived != should_archive:
            gj.is_archived = should_archive
            gj.archived_at = datetime.now(timezone.utc).replace(tzinfo=None) if should_archive else None
            if should_archive:
                archived_cnt += 1
            changed = True

        # Flag stale confirmed records not verified in > 21 days
        if gj.last_verified_date and (current_date - gj.last_verified_date).days > 21 and gj.verification_status == "Confirmed":
            gj.verification_status = "Outdated"
            stale_cnt += 1
            changed = True

        if changed:
            updated += 1

    reminders_sent = generate_user_reminders(ref_date=current_date)

    log = GovernmentSyncLog(
        source_id=None,
        trigger_type=trigger_type,
        started_at=started,
        completed_at=datetime.now(timezone.utc).replace(tzinfo=None),
        status="Success",
        records_discovered=0,
        records_updated=updated,
        records_archived=archived_cnt,
        duplicates_skipped=0,
        conflicts_detected=0,
        details=f"Refreshed statuses in Asia/Kolkata ({current_date.isoformat()}). Updated={updated}, Archived={archived_cnt}, Stale={stale_cnt}, Reminders={reminders_sent}.",
    )
    db.session.add(log)
    db.session.commit()

    return {
        "updated": updated,
        "archived": archived_cnt,
        "stale": stale_cnt,
        "reminders": reminders_sent,
    }
