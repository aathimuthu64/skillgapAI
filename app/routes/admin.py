import json
from datetime import date, datetime
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func
from app.extensions import db
from app.models import (
    AdminLog,
    Company,
    EligibilityResult,
    GovernmentEligibilityRule,
    GovernmentJob,
    GovernmentJobRevision,
    GovernmentSource,
    GovernmentSyncLog,
    JobMatch,
    JobRequiredSkill,
    Notification,
    PrivateJob,
    Qualification,
    Resume,
    Skill,
    SkillSynonym,
    User,
)
from app.services.gov_lifecycle_service import (
    compute_lifecycle_status,
    now_ist,
    record_revision,
    run_lifecycle_refresh,
    validate_government_job_dates,
)
from app.services.gov_source_adapters import extract_metadata_from_official_pdf, get_adapter_for_source
from app.utils.decorators import admin_required

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def _log_admin(action: str, table: str = "", target_id: int = None, details: str = ""):
    db.session.add(
        AdminLog(
            admin_id=current_user.id,
            action=action,
            target_table=table,
            target_id=target_id,
            details=details,
        )
    )


def _parse_date(val: str, default_val: date) -> date:
    if not val:
        return default_val
    try:
        return datetime.strptime(val.strip(), "%Y-%m-%d").date()
    except ValueError:
        return default_val


@admin_bp.route("/dashboard")
@login_required
@admin_required
def dashboard():
    stats = {
        "users": User.query.filter_by(role="user").count(),
        "resumes": Resume.query.count(),
        "private_jobs": PrivateJob.query.count(),
        "open_private": PrivateJob.query.filter_by(vacancy_status="Open").count(),
        "gov_jobs": GovernmentJob.query.count(),
        "open_gov": GovernmentJob.query.filter_by(is_archived=False, verification_status="Confirmed").count(),
        "pending_gov": GovernmentJob.query.filter(GovernmentJob.verification_status != "Confirmed").count(),
        "gov_sources": GovernmentSource.query.filter_by(is_active=True).count(),
        "companies": Company.query.count(),
        "skills": Skill.query.count(),
        "matches_logged": JobMatch.query.count(),
        "elig_logged": EligibilityResult.query.count(),
    }

    # Analytics: Match distribution by category
    match_cats = db.session.query(JobMatch.match_category, func.count(JobMatch.id)).group_by(JobMatch.match_category).all()
    match_chart = {row[0]: row[1] for row in match_cats}

    # Top demanded skills across jobs
    top_skills = (
        db.session.query(Skill.name, func.count(JobRequiredSkill.id).label("cnt"))
        .join(JobRequiredSkill)
        .group_by(Skill.id)
        .order_by(func.count(JobRequiredSkill.id).desc())
        .limit(8)
        .all()
    )

    recent_logs = AdminLog.query.order_by(AdminLog.created_at.desc()).limit(10).all()

    return render_template(
        "admin/dashboard.html",
        stats=stats,
        match_chart=match_chart,
        top_skills=top_skills,
        recent_logs=recent_logs,
    )


@admin_bp.route("/private-jobs", methods=["GET", "POST"])
@login_required
@admin_required
def private_jobs():
    if request.method == "POST":
        action = request.form.get("action")
        if action in ("add", "edit"):
            job_id = request.form.get("job_id")
            if action == "edit" and job_id and job_id.isdigit():
                job = db.get_or_404(PrivateJob, int(job_id))
            else:
                job = PrivateJob(
                    job_code=f"PRV-{datetime.now().strftime('%y%m%d%H%M%S')}",
                    posted_date=date.today(),
                )
                db.session.add(job)

            job.company_id = int(request.form.get("company_id"))
            job.title = (request.form.get("title") or "").strip()
            job.category = (request.form.get("category") or "Software Development").strip()
            job.description = (request.form.get("description") or "").strip()
            job.required_qualification = (request.form.get("required_qualification") or "").strip()
            job.required_languages = (request.form.get("required_languages") or "").strip()
            try:
                job.required_experience_years = float(request.form.get("required_experience_years") or 0.0)
            except ValueError:
                job.required_experience_years = 0.0
            smin = request.form.get("salary_min", "").strip()
            smax = request.form.get("salary_max", "").strip()
            job.salary_min = int(smin) if smin.isdigit() else None
            job.salary_max = int(smax) if smax.isdigit() else None
            job.salary_display = (request.form.get("salary_display") or "").strip() or "Competitive"
            job.location = (request.form.get("location") or "").strip()
            job.job_type = request.form.get("job_type") or "Full-Time"
            job.application_url = (request.form.get("application_url") or "https://example.com").strip()
            job.source_url = (request.form.get("source_url") or "https://example.com").strip()
            job.last_date = _parse_date(request.form.get("last_date", ""), date.today())
            job.last_verified_date = _parse_date(request.form.get("last_verified_date", ""), date.today())
            job.vacancy_status = request.form.get("vacancy_status") or "Open"
            job.is_demo_data = bool(request.form.get("is_demo_data"))
            db.session.flush()

            # Sync required skills
            JobRequiredSkill.query.filter_by(job_sector="private", private_job_id=job.id).delete()
            for sid in request.form.getlist("skill_ids"):
                if sid.isdigit():
                    db.session.add(
                        JobRequiredSkill(job_sector="private", private_job_id=job.id, skill_id=int(sid))
                    )
            _log_admin(f"{action.title()} Private Job", "private_jobs", job.id, job.title)
            db.session.commit()
            flash(f"Private job '{job.title}' saved successfully.", "success")

        elif action == "toggle_status":
            job = db.get_or_404(PrivateJob, int(request.form.get("job_id")))
            job.vacancy_status = "Inactive" if job.vacancy_status == "Open" else "Open"
            _log_admin("Toggle Private Job Status", "private_jobs", job.id, job.vacancy_status)
            db.session.commit()
            flash(f"Job '{job.title}' marked {job.vacancy_status}.", "info")

        elif action == "sync_live":
            from app.services.live_jobs_service import sync_live_private_jobs
            res = sync_live_private_jobs(limit_per_source=15)
            _log_admin("Sync Live Private Jobs", "private_jobs", None, f"Added {res['added']} jobs")
            db.session.commit()
            flash(f"Synced {res['added']} new live jobs from Remotive & Arbeitnow.", "success")

        elif action == "delete":
            job = db.get_or_404(PrivateJob, int(request.form.get("job_id")))
            title = job.title
            _log_admin("Delete Private Job", "private_jobs", job.id, title)
            db.session.delete(job)
            db.session.commit()
            flash(f"Deleted private job '{title}'.", "info")

        return redirect(url_for("admin.private_jobs"))

    jobs = PrivateJob.query.order_by(PrivateJob.created_at.desc()).all()
    companies = Company.query.filter_by(is_active=True).order_by(Company.name).all()
    skills = Skill.query.filter_by(is_active=True).order_by(Skill.name).all()
    qualifications = Qualification.query.order_by(Qualification.level_rank).all()
    return render_template(
        "admin/private_jobs.html",
        jobs=jobs,
        companies=companies,
        skills=skills,
        qualifications=qualifications,
    )


@admin_bp.route("/government-jobs", methods=["GET", "POST"])
@login_required
@admin_required
def government_jobs():
    prefill = None
    if request.method == "POST":
        action = request.form.get("action")
        if action in ("add", "edit"):
            gid = request.form.get("job_id")
            is_edit = action == "edit" and gid and gid.isdigit()
            if is_edit:
                gj = db.get_or_404(GovernmentJob, int(gid))
                old_last_date = str(gj.application_last_date)
                old_exam_date = str(gj.exam_date) if gj.exam_date else None
                old_status = gj.recruitment_status
            else:
                gj = GovernmentJob()
                db.session.add(gj)

            start_dt = _parse_date(request.form.get("application_start_date", ""), date.today())
            last_dt = _parse_date(request.form.get("application_last_date", ""), date.today())
            exam_dt_raw = (request.form.get("exam_date") or "").strip()
            exam_dt = datetime.strptime(exam_dt_raw, "%Y-%m-%d").date() if exam_dt_raw else None
            valid_dates, date_err = validate_government_job_dates(start_dt, last_dt, exam_dt)
            if not valid_dates:
                flash(f"Date validation error: {date_err}", "danger")
                return redirect(url_for("admin.government_jobs"))

            gj.recruitment_name = (request.form.get("recruitment_name") or "").strip()
            gj.department = (request.form.get("department") or "").strip()
            gj.post_name = (request.form.get("post_name") or "").strip()
            gj.notification_number = (request.form.get("notification_number") or "").strip()
            src_id = (request.form.get("source_id") or "").strip()
            gj.source_id = int(src_id) if src_id.isdigit() else None
            gj.recruitment_board = (request.form.get("recruitment_board") or gj.department[:80] or "Government Board").strip()
            gj.exam_category = (request.form.get("exam_category") or "Central Government").strip()
            gj.job_type = (request.form.get("job_type") or "Non-Technical").strip()
            vac_raw = (request.form.get("total_vacancies") or "").strip()
            gj.total_vacancies = int(vac_raw) if vac_raw.isdigit() else None
            gj.vacancies_display = (
                (request.form.get("vacancies_display") or "").strip()
                or (f"{gj.total_vacancies} Posts" if gj.total_vacancies is not None else "Not Specified in Official Notification")
            )
            gj.educational_qualification = (request.form.get("educational_qualification") or "").strip()
            gj.min_age = int(request.form.get("min_age") or 18)
            gj.max_age = int(request.form.get("max_age") or 30)
            gj.age_cutoff_date = _parse_date(request.form.get("age_cutoff_date", ""), date(date.today().year, 7, 1))
            relax = {
                "General": 0,
                "EWS": 0,
                "OBC": int(request.form.get("relax_obc") or 3),
                "SC": int(request.form.get("relax_sc") or 5),
                "ST": int(request.form.get("relax_st") or 5),
                "PwD": int(request.form.get("relax_pwd") or 10),
            }
            gj.category_relaxations_json = json.dumps(relax)
            gj.required_certificates = (request.form.get("required_certificates") or "").strip()
            gj.nationality_condition = (request.form.get("nationality_condition") or "Indian Citizen").strip()
            gj.physical_standards = (request.form.get("physical_standards") or "").strip() or None
            gj.selection_process = (request.form.get("selection_process") or "").strip() or None
            gj.application_fee = (request.form.get("application_fee") or "").strip() or "Not Specified in Official Notification"
            gj.state_name = (request.form.get("state_name") or "All India").strip()
            try:
                gj.experience_required_years = float(request.form.get("experience_required_years") or 0.0)
            except ValueError:
                gj.experience_required_years = 0.0
            gj.other_conditions = (request.form.get("other_conditions") or "").strip() or None
            gj.location = (request.form.get("location") or "All India").strip()
            gj.salary_pay_level = (request.form.get("salary_pay_level") or "").strip()
            sal_min_raw = (request.form.get("salary_min_approx") or "").strip()
            gj.salary_min_approx = int(sal_min_raw) if sal_min_raw.isdigit() else gj.salary_min_approx
            gj.application_start_date = start_dt
            gj.application_last_date = last_dt
            gj.exam_date = exam_dt
            gj.exam_date_display = exam_dt.strftime("%d %b %Y") if exam_dt else ((request.form.get("exam_date_display") or "").strip() or "Not Specified in Official Notification")

            for df in ("admit_card_date", "answer_key_date", "result_date"):
                raw_d = (request.form.get(df) or "").strip()
                setattr(gj, df, datetime.strptime(raw_d, "%Y-%m-%d").date() if raw_d else None)

            gj.official_notification_url = (request.form.get("official_notification_url") or "https://example.gov.in").strip()
            gj.application_url = (request.form.get("application_url") or "https://example.gov.in").strip()
            gj.source = (request.form.get("source") or "Verified Official Portal").strip()
            gj.last_verified_date = _parse_date(request.form.get("last_verified_date", ""), date.today())
            gj.last_verified_at = now_ist().replace(tzinfo=None)
            gj.last_source_update = now_ist().replace(tzinfo=None)
            gj.verification_status = (request.form.get("verification_status") or "Confirmed").strip()
            manual_status = (request.form.get("recruitment_status") or "Application Open").strip()
            gj.recruitment_status = manual_status
            comp_status, should_archive = compute_lifecycle_status(gj)
            if manual_status in ("Cancelled", "Postponed", "Admit Card Released", "Exam Completed", "Result Published"):
                gj.recruitment_status = manual_status
                gj.is_archived = manual_status in ("Cancelled", "Result Published")
            else:
                gj.recruitment_status = comp_status
                gj.is_archived = should_archive
            gj.is_demo_data = bool(request.form.get("is_demo_data"))
            db.session.flush()

            if is_edit:
                rev_reason = (request.form.get("revision_note") or "Admin verified update").strip()
                if old_last_date != str(gj.application_last_date):
                    record_revision(gj, "application_last_date", old_last_date, str(gj.application_last_date), rev_reason, current_user.email)
                if old_exam_date != (str(gj.exam_date) if gj.exam_date else None):
                    record_revision(gj, "exam_date", old_exam_date, str(gj.exam_date) if gj.exam_date else None, rev_reason, current_user.email)
                if old_status != gj.recruitment_status:
                    record_revision(gj, "recruitment_status", old_status, gj.recruitment_status, rev_reason, current_user.email)

            JobRequiredSkill.query.filter_by(job_sector="government", government_job_id=gj.id).delete()
            for sid in request.form.getlist("skill_ids"):
                if sid.isdigit():
                    db.session.add(
                        JobRequiredSkill(job_sector="government", government_job_id=gj.id, skill_id=int(sid))
                    )
            _log_admin(f"{action.title()} Government Job", "government_jobs", gj.id, f"{gj.notification_number}: {gj.post_name}")
            db.session.commit()
            flash(f"Government post '{gj.post_name}' saved (Status: {gj.recruitment_status}, Verification: {gj.verification_status}).", "success")

        elif action == "approve_record":
            gj = db.get_or_404(GovernmentJob, int(request.form.get("job_id")))
            old_v = gj.verification_status
            gj.verification_status = "Confirmed"
            gj.last_verified_at = now_ist().replace(tzinfo=None)
            gj.last_verified_date = date.today()
            new_st, arch = compute_lifecycle_status(gj)
            gj.recruitment_status = new_st
            gj.is_archived = arch
            record_revision(gj, "verification_status", old_v, "Confirmed", "Approved after admin official source verification", current_user.email)
            _log_admin("Approve Government Notification", "government_jobs", gj.id, gj.notification_number)
            db.session.commit()
            flash(f"Approved '{gj.notification_number}' as Confirmed official recruitment.", "success")

        elif action == "reject_record":
            gj = db.get_or_404(GovernmentJob, int(request.form.get("job_id")))
            old_v = gj.verification_status
            gj.verification_status = "Rejected"
            gj.recruitment_status = "Cancelled"
            gj.is_archived = True
            record_revision(gj, "verification_status", old_v, "Rejected", request.form.get("reason") or "Rejected by admin review", current_user.email)
            _log_admin("Reject Government Notification", "government_jobs", gj.id, gj.notification_number)
            db.session.commit()
            flash(f"Rejected and archived '{gj.notification_number}'.", "warning")

        elif action == "update_lifecycle":
            gj = db.get_or_404(GovernmentJob, int(request.form.get("job_id")))
            new_status = (request.form.get("new_status") or "").strip()
            new_last = (request.form.get("new_last_date") or "").strip()
            new_exam = (request.form.get("new_exam_date") or "").strip()
            note = (request.form.get("revision_note") or "Revised official announcement").strip()
            if new_last:
                old_val = str(gj.application_last_date)
                gj.application_last_date = datetime.strptime(new_last, "%Y-%m-%d").date()
                record_revision(gj, "application_last_date", old_val, new_last, note, current_user.email)
            if new_exam:
                old_ex = str(gj.exam_date) if gj.exam_date else None
                gj.exam_date = datetime.strptime(new_exam, "%Y-%m-%d").date()
                gj.exam_date_display = gj.exam_date.strftime("%d %b %Y")
                record_revision(gj, "exam_date", old_ex, new_exam, note, current_user.email)
            if new_status:
                old_st = gj.recruitment_status
                gj.recruitment_status = new_status
                record_revision(gj, "recruitment_status", old_st, new_status, note, current_user.email)
            else:
                comp_st, arch = compute_lifecycle_status(gj)
                gj.recruitment_status = comp_st
                gj.is_archived = arch
            if gj.recruitment_status in ("Application Open", "Closing Soon", "Upcoming", "Postponed", "Exam Scheduled", "Admit Card Released"):
                gj.is_archived = False
            elif gj.recruitment_status in ("Application Closed", "Cancelled", "Result Published"):
                gj.is_archived = True
            gj.last_verified_at = now_ist().replace(tzinfo=None)
            gj.revision_note = note
            _log_admin("Update Gov Lifecycle", "government_jobs", gj.id, f"{gj.notification_number}: {gj.recruitment_status}")
            db.session.commit()
            flash(f"Updated lifecycle for '{gj.notification_number}' ({gj.recruitment_status}).", "success")

        elif action == "parse_pdf":
            up = request.files.get("notification_pdf")
            if up and up.filename.lower().endswith(".pdf"):
                prefill = extract_metadata_from_official_pdf(up.read())
                flash("Extracted verifiable metadata from official PDF. Review carefully before saving.", "info")
            else:
                flash("Please choose a valid .pdf notification file.", "warning")

        elif action == "add_rule":
            gj = db.get_or_404(GovernmentJob, int(request.form.get("job_id")))
            db.session.add(
                GovernmentEligibilityRule(
                    government_job_id=gj.id,
                    rule_type=request.form.get("rule_type") or "other",
                    rule_key=(request.form.get("rule_key") or "").strip(),
                    rule_value=(request.form.get("rule_value") or "").strip(),
                    description=(request.form.get("description") or "").strip(),
                )
            )
            _log_admin("Add Gov Eligibility Rule", "government_eligibility_rules", gj.id, gj.post_name)
            db.session.commit()
            flash("Custom eligibility rule added.", "success")

        elif action == "toggle_status":
            gj = db.get_or_404(GovernmentJob, int(request.form.get("job_id")))
            if gj.recruitment_status in ("Application Open", "Open", "Closing Soon"):
                gj.recruitment_status = "Application Closed"
                gj.is_archived = True
            else:
                gj.recruitment_status = "Application Open"
                gj.is_archived = False
            _log_admin("Toggle Gov Job Status", "government_jobs", gj.id, gj.recruitment_status)
            db.session.commit()
            flash(f"Notification '{gj.notification_number}' marked {gj.recruitment_status}.", "info")

        elif action == "delete":
            gj = db.get_or_404(GovernmentJob, int(request.form.get("job_id")))
            num = gj.notification_number
            _log_admin("Delete Government Job", "government_jobs", gj.id, num)
            db.session.delete(gj)
            db.session.commit()
            flash(f"Deleted government job '{num}'.", "info")

        if action != "parse_pdf":
            return redirect(url_for("admin.government_jobs"))

    tab = (request.args.get("tab") or "all").strip().lower()
    query = GovernmentJob.query
    if tab == "pending":
        query = query.filter(GovernmentJob.verification_status != "Confirmed")
    elif tab == "archived":
        query = query.filter(GovernmentJob.is_archived.is_(True))
    elif tab == "active":
        query = query.filter(GovernmentJob.is_archived.is_(False), GovernmentJob.verification_status == "Confirmed")

    jobs = query.order_by(GovernmentJob.created_at.desc()).all()
    pending_count = GovernmentJob.query.filter(GovernmentJob.verification_status != "Confirmed").count()
    archived_count = GovernmentJob.query.filter(GovernmentJob.is_archived.is_(True)).count()
    skills = Skill.query.filter_by(is_active=True).order_by(Skill.name).all()
    sources = GovernmentSource.query.order_by(GovernmentSource.organization_name).all()
    revisions = GovernmentJobRevision.query.order_by(GovernmentJobRevision.created_at.desc()).limit(25).all()
    return render_template(
        "admin/government_jobs.html",
        jobs=jobs,
        skills=skills,
        sources=sources,
        revisions=revisions,
        pending_count=pending_count,
        archived_count=archived_count,
        tab=tab,
        prefill=prefill,
    )


@admin_bp.route("/gov-sources", methods=["GET", "POST"])
@login_required
@admin_required
def gov_sources():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add_source":
            org = (request.form.get("organization_name") or "").strip()
            code = (request.form.get("short_code") or "").strip().upper()
            if org and code:
                src = GovernmentSource(
                    organization_name=org,
                    short_code=code,
                    authority_type=(request.form.get("authority_type") or "Central").strip(),
                    official_portal_url=(request.form.get("official_portal_url") or "").strip(),
                    feed_url=(request.form.get("feed_url") or "").strip() or None,
                    adapter_type=(request.form.get("adapter_type") or "html_notices").strip(),
                    notes=(request.form.get("notes") or "").strip() or None,
                    is_active=True,
                )
                db.session.add(src)
                _log_admin("Add Government Source", "government_sources", None, f"{code}: {org}")
                db.session.commit()
                flash(f"Added recruitment source '{org}' ({code}).", "success")

        elif action == "toggle_source":
            src = db.get_or_404(GovernmentSource, int(request.form.get("source_id")))
            src.is_active = not src.is_active
            _log_admin("Toggle Source Active", "government_sources", src.id, f"{src.short_code}={src.is_active}")
            db.session.commit()
            flash(f"Source '{src.short_code}' is now {'Active' if src.is_active else 'Paused'}.", "info")

        elif action == "sync_source":
            src = db.get_or_404(GovernmentSource, int(request.form.get("source_id")))
            adapter = get_adapter_for_source(src)
            res = adapter.fetch_and_sync(trigger_type="manual")
            _log_admin("Sync Gov Source", "government_sources", src.id, f"{src.short_code}: {res.get('status')}")
            db.session.commit()
            flash(
                f"Sync [{src.short_code}] finished: status={res.get('status')}, discovered={res.get('discovered', 0)}, conflicts={res.get('conflicts', 0)}.",
                "success" if res.get("status") in ("Success", "Manual Only") else "warning",
            )

        elif action == "sync_all":
            active_sources = GovernmentSource.query.filter_by(is_active=True).all()
            ok_cnt, fail_cnt, ins_cnt = 0, 0, 0
            for src in active_sources:
                if src.adapter_type == "manual_verified":
                    continue
                res = get_adapter_for_source(src).fetch_and_sync(trigger_type="manual")
                ins_cnt += res.get("discovered", 0)
                if res.get("status") == "Success":
                    ok_cnt += 1
                else:
                    fail_cnt += 1
            lc = run_lifecycle_refresh(trigger_type="manual")
            _log_admin("Sync All Gov Sources", "government_sync_logs", None, f"ok={ok_cnt}, fail={fail_cnt}, archived={lc['archived']}")
            db.session.commit()
            flash(
                f"Source sync done: {ok_cnt} succeeded, {fail_cnt} unavailable/failed, {ins_cnt} new pending notices, {lc['archived']} expired archived.",
                "info",
            )

        elif action == "run_lifecycle":
            lc = run_lifecycle_refresh(trigger_type="manual")
            _log_admin("Run Lifecycle Refresh", "government_jobs", None, json.dumps(lc))
            db.session.commit()
            flash(f"Lifecycle check complete: {lc['updated']} status changes, {lc['archived']} newly archived, {lc['stale']} stale flagged.", "success")

        return redirect(url_for("admin.gov_sources"))

    sources = GovernmentSource.query.order_by(GovernmentSource.short_code).all()
    sync_logs = GovernmentSyncLog.query.order_by(GovernmentSyncLog.started_at.desc()).limit(30).all()
    pending_reviews = (
        GovernmentJob.query.filter(GovernmentJob.verification_status.in_(["Pending Review", "Conflicting", "Unverified"]))
        .order_by(GovernmentJob.created_at.desc())
        .all()
    )
    return render_template(
        "admin/gov_sources.html",
        sources=sources,
        sync_logs=sync_logs,
        pending_reviews=pending_reviews,
    )


@admin_bp.route("/companies", methods=["GET", "POST"])
@login_required
@admin_required
def companies():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            name = (request.form.get("name") or "").strip()
            if name and not Company.query.filter_by(name=name).first():
                comp = Company(
                    name=name,
                    industry=(request.form.get("industry") or "").strip(),
                    location=(request.form.get("location") or "").strip(),
                    website=(request.form.get("website") or "").strip(),
                    description=(request.form.get("description") or "").strip(),
                    is_demo_data=bool(request.form.get("is_demo_data")),
                )
                db.session.add(comp)
                db.session.flush()
                _log_admin("Add Company", "companies", comp.id, name)
                db.session.commit()
                flash(f"Company '{name}' added.", "success")
            else:
                flash("Company name is missing or already exists.", "warning")
        elif action == "toggle":
            comp = db.get_or_404(Company, int(request.form.get("company_id")))
            comp.is_active = not comp.is_active
            _log_admin("Toggle Company", "companies", comp.id, f"Active={comp.is_active}")
            db.session.commit()
            flash(f"Updated status for {comp.name}.", "info")
        elif action == "delete":
            comp = db.get_or_404(Company, int(request.form.get("company_id")))
            _log_admin("Delete Company", "companies", comp.id, comp.name)
            db.session.delete(comp)
            db.session.commit()
            flash("Company deleted.", "info")
        return redirect(url_for("admin.companies"))

    all_companies = Company.query.order_by(Company.name).all()
    return render_template("admin/companies.html", companies=all_companies)


@admin_bp.route("/skills", methods=["GET", "POST"])
@login_required
@admin_required
def skills():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add_skill":
            name = (request.form.get("name") or "").strip()
            if name and not Skill.query.filter(Skill.name.ilike(name)).first():
                sk = Skill(
                    name=name,
                    category=request.form.get("category") or "Technical Skill",
                    description=(request.form.get("description") or "").strip(),
                )
                db.session.add(sk)
                db.session.flush()
                _log_admin("Add Skill", "skills", sk.id, name)
                db.session.commit()
                flash(f"Skill '{name}' added.", "success")
            else:
                flash("Skill already exists or name is empty.", "warning")

        elif action == "add_synonym":
            skill_id = int(request.form.get("skill_id"))
            syn_text = (request.form.get("synonym") or "").strip()
            if syn_text and not SkillSynonym.query.filter(SkillSynonym.synonym.ilike(syn_text)).first():
                syn = SkillSynonym(skill_id=skill_id, synonym=syn_text)
                db.session.add(syn)
                _log_admin("Add Skill Synonym", "skill_synonyms", skill_id, syn_text)
                db.session.commit()
                flash(f"Synonym '{syn_text}' added.", "success")
            else:
                flash("Synonym already exists or is empty.", "warning")

        elif action == "add_qualification":
            qname = (request.form.get("qual_name") or "").strip()
            rank = int(request.form.get("level_rank") or 3)
            cat = (request.form.get("qual_category") or "Degree").strip()
            if qname and not Qualification.query.filter(Qualification.name.ilike(qname)).first():
                q = Qualification(name=qname, level_rank=rank, category=cat)
                db.session.add(q)
                db.session.flush()
                _log_admin("Add Qualification", "qualifications", q.id, qname)
                db.session.commit()
                flash(f"Qualification '{qname}' added.", "success")

        elif action == "delete_skill":
            sk = db.get_or_404(Skill, int(request.form.get("skill_id")))
            _log_admin("Delete Skill", "skills", sk.id, sk.name)
            db.session.delete(sk)
            db.session.commit()
            flash("Skill deleted.", "info")

        return redirect(url_for("admin.skills"))

    all_skills = Skill.query.order_by(Skill.category, Skill.name).all()
    all_quals = Qualification.query.order_by(Qualification.level_rank, Qualification.name).all()
    return render_template("admin/skills.html", skills=all_skills, qualifications=all_quals)


@admin_bp.route("/notifications", methods=["GET", "POST"])
@login_required
@admin_required
def notifications():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "add":
            n = Notification(
                title=(request.form.get("title") or "").strip(),
                message=(request.form.get("message") or "").strip(),
                notification_type=request.form.get("notification_type") or "Government Recruitment",
                link_url=(request.form.get("link_url") or "").strip() or None,
                is_global=True,
            )
            db.session.add(n)
            db.session.flush()
            _log_admin("Broadcast Notification", "notifications", n.id, n.title)
            db.session.commit()
            flash("Notification published to all users.", "success")
        elif action == "sync_live":
            from app.services.live_jobs_service import sync_live_private_jobs
            res = sync_live_private_jobs(limit_per_source=15)
            _log_admin("Sync Live Private Jobs", "private_jobs", None, f"Added {res['added']} jobs")
            db.session.commit()
            flash(f"Synced {res['added']} new live jobs from Remotive & Arbeitnow.", "success")

        elif action == "delete":
            n = db.get_or_404(Notification, int(request.form.get("notif_id")))
            db.session.delete(n)
            db.session.commit()
            flash("Notification removed.", "info")
        return redirect(url_for("admin.notifications"))

    all_notifs = Notification.query.order_by(Notification.created_at.desc()).all()
    return render_template("admin/notifications.html", notifications=all_notifs)


@admin_bp.route("/users", methods=["GET", "POST"])
@login_required
@admin_required
def users():
    if request.method == "POST":
        action = request.form.get("action")
        target = db.get_or_404(User, int(request.form.get("user_id")))
        if target.id == current_user.id:
            flash("You cannot modify your own active admin status here.", "warning")
            return redirect(url_for("admin.users"))

        if action == "toggle_active":
            target.is_active = not target.is_active
            _log_admin("Toggle User Active", "users", target.id, f"{target.email} active={target.is_active}")
            db.session.commit()
            flash(f"User {target.email} is now {'Active' if target.is_active else 'Inactive'}.", "info")
        elif action == "toggle_role":
            target.role = "admin" if target.role == "user" else "user"
            _log_admin("Change User Role", "users", target.id, f"{target.email} role={target.role}")
            db.session.commit()
            flash(f"Updated role for {target.email} to {target.role}.", "info")
        return redirect(url_for("admin.users"))

    all_users = User.query.order_by(User.created_at.desc()).all()
    return render_template("admin/users.html", users=all_users)
