import calendar
import json
from datetime import timedelta
from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from app.ai.recommender import generate_career_recommendations
from app.extensions import db
from app.models import (
    EligibilityResult,
    GovernmentJob,
    GovernmentJobRevision,
    GovernmentSource,
    JobMatch,
    Notification,
    PrivateJob,
    SavedJob,
    Skill,
    SkillGapReport,
    UserJobApplication,
    UserReminderSetting,
    UserSkill,
)
from app.services.eligibility_engine import evaluate_government_eligibility
from app.services.gov_lifecycle_service import generate_user_reminders, today_ist
from app.services.matching_engine import evaluate_private_job_match
from app.services.skill_gap_service import analyze_skill_gap

jobs_bp = Blueprint("jobs", __name__)


@jobs_bp.route("/jobs/private")
def private_list():
    q = (request.args.get("q") or "").strip()
    qualification = (request.args.get("qualification") or "").strip()
    location = (request.args.get("location") or "").strip()
    category = (request.args.get("category") or "").strip()
    min_salary = request.args.get("min_salary", "").strip()
    max_exp = request.args.get("max_exp", "").strip()
    sort_by = request.args.get("sort", "match_desc" if current_user.is_authenticated else "latest")

    query = PrivateJob.query.filter(PrivateJob.vacancy_status == "Open")
    if q:
        query = query.filter(
            (PrivateJob.title.ilike(f"%{q}%"))
            | (PrivateJob.description.ilike(f"%{q}%"))
            | (PrivateJob.required_languages.ilike(f"%{q}%"))
        )
    if qualification:
        query = query.filter(PrivateJob.required_qualification.ilike(f"%{qualification}%"))
    if location:
        query = query.filter(PrivateJob.location.ilike(f"%{location}%"))
    if category:
        query = query.filter(PrivateJob.category == category)
    if min_salary.isdigit():
        query = query.filter(PrivateJob.salary_max >= int(min_salary))
    if max_exp:
        try:
            query = query.filter(PrivateJob.required_experience_years <= float(max_exp))
        except ValueError:
            pass

    if sort_by == "salary_desc":
        query = query.order_by(PrivateJob.salary_max.desc())
    else:
        query = query.order_by(PrivateJob.posted_date.desc())

    jobs = query.all()
    categories = [c[0] for c in db.session.query(PrivateJob.category).distinct().all() if c[0]]
    locations = [l[0] for l in db.session.query(PrivateJob.location).distinct().all() if l[0]]

    saved_ids = set()
    match_map = {}
    match_counts = {"Strong Match": 0, "Partial Match": 0, "Low Match": 0}
    weights = current_app.config.get("MATCH_WEIGHTS")

    if current_user.is_authenticated:
        saved_ids = {
            s.private_job_id
            for s in SavedJob.query.filter_by(user_id=current_user.id, job_sector="private").all()
            if s.private_job_id
        }
        for j in jobs:
            res = evaluate_private_job_match(current_user, j, weights=weights)
            match_map[j.id] = res
            match_counts[res["match_category"]] = match_counts.get(res["match_category"], 0) + 1
        if sort_by == "match_desc":
            jobs.sort(key=lambda j: match_map[j.id]["match_score"], reverse=True)

    return render_template(
        "jobs/private_list.html",
        jobs=jobs,
        categories=sorted(categories),
        locations=sorted(locations),
        saved_ids=saved_ids,
        match_map=match_map,
        match_counts=match_counts,
        weights=weights,
        sort_by=sort_by,
    )


@jobs_bp.route("/jobs/private/sync", methods=["POST"])
@login_required
def sync_live_jobs():
    from app.services.live_jobs_service import sync_live_private_jobs

    result = sync_live_private_jobs(limit_per_source=12)
    sources_str = ", ".join(result["sources"]) if result["sources"] else "cached feeds"
    flash(f"Synced {result['added']} new live private-sector openings from {sources_str}.", "success")
    return redirect(url_for("jobs.private_list"))


PORTAL_GROUP_ORDER = [
    "TNPSC",
    "SSC",
    "RRB (Railway)",
    "UPSC",
    "Banking",
    "Police & Defence",
    "Tech & Space (ISRO / DRDO / MeitY / NIC)",
    "PSUs & India Post",
    "Universities & Research",
]


def _portal_group_for_job(gj: GovernmentJob) -> str:
    board = (gj.recruitment_board or "").upper()
    nnum = (gj.notification_number or "").upper()
    cat = (gj.exam_category or "").lower()
    dept = (gj.department or "").lower()

    if "TNPSC" in board or "TNPSC" in nnum:
        return "TNPSC"
    if "TNUSRB" in board or "TNUSRB" in nnum or cat == "police" or "ARMY" in nnum or "GD" in nnum:
        return "Police & Defence"
    if "SSC" in board or "SSC" in nnum:
        return "SSC"
    if "RRB" in board or "RRB" in nnum or cat == "railway":
        return "RRB (Railway)"
    if "UPSC" in board or "UPSC" in nnum or cat == "upsc":
        return "UPSC"
    if cat == "banking" or any(k in board or k in nnum for k in ("IBPS", "SBI", "BOB", "EXIM", "IPPB", "BANK")):
        return "Banking"
    if any(k in board or k in nnum for k in ("ISRO", "DRDO", "MEITY", "NIC", "NIELIT", "CERT-IN")):
        return "Tech & Space (ISRO / DRDO / MeitY / NIC)"
    if "INSTITUTE" in board.upper() or "UNIVERSITY" in board.upper() or any(k in dept for k in ("csir", "iiit", "manit", "university")):
        return "Universities & Research"
    if "NHPC" in board or "PSU" in board or "POST" in board or "INDIAPOST" in nnum:
        return "PSUs & India Post"
    return gj.recruitment_board or "Other Government Portals"


@jobs_bp.route("/jobs/government")
def government_list():
    view = (request.args.get("view") or "active").strip().lower()  # active | archived
    portal = (request.args.get("portal") or "All").strip()
    elig_tab = (request.args.get("elig_tab") or "all").strip().lower()  # all | eligible | potentially | not_eligible
    q = (request.args.get("q") or "").strip()
    qualification = (request.args.get("qualification") or "").strip()
    board = (request.args.get("board") or "").strip()
    location = (request.args.get("location") or "").strip()
    state_filter = (request.args.get("state") or "").strip()
    exam_category = (request.args.get("exam_category") or "").strip()
    job_type = (request.args.get("job_type") or "").strip()
    status = (request.args.get("status") or "All").strip()
    min_salary_raw = (request.args.get("min_salary") or "").strip()
    deadline_days_raw = (request.args.get("deadline_days") or "").strip()
    exam_days_raw = (request.args.get("exam_days") or "").strip()
    category_filter = (request.args.get("category") or "").strip()
    age_filter_raw = (request.args.get("age") or "").strip()
    sort_by = (request.args.get("sort") or "closing_soon").strip()
    eligible_only = request.args.get("eligible_only") == "1"

    base_confirmed = GovernmentJob.query.filter(GovernmentJob.verification_status == "Confirmed")
    active_count = base_confirmed.filter(GovernmentJob.is_archived.is_(False)).count()
    archived_count = base_confirmed.filter(GovernmentJob.is_archived.is_(True)).count()

    query = base_confirmed.filter(GovernmentJob.is_archived.is_(view == "archived"))

    if status and status != "All":
        if status == "Open":
            query = query.filter(GovernmentJob.recruitment_status.in_(["Application Open", "Closing Soon", "Open"]))
        else:
            query = query.filter(GovernmentJob.recruitment_status == status)

    if q:
        query = query.filter(
            (GovernmentJob.recruitment_name.ilike(f"%{q}%"))
            | (GovernmentJob.post_name.ilike(f"%{q}%"))
            | (GovernmentJob.department.ilike(f"%{q}%"))
            | (GovernmentJob.notification_number.ilike(f"%{q}%"))
            | (GovernmentJob.recruitment_board.ilike(f"%{q}%"))
        )

    if qualification:
        if qualification == "10th":
            query = query.filter(GovernmentJob.educational_qualification.ilike("%10th%"))
        elif qualification == "12th":
            query = query.filter(GovernmentJob.educational_qualification.ilike("%12th%"))
        elif qualification == "diploma":
            query = query.filter(
                GovernmentJob.educational_qualification.ilike("%Diploma%")
                | GovernmentJob.educational_qualification.ilike("%ITI%")
            )
        elif qualification == "any_degree":
            query = query.filter(GovernmentJob.educational_qualification.ilike("%Any Bachelor%"))
        elif qualification == "cs_it":
            query = query.filter(
                GovernmentJob.educational_qualification.ilike("%Computer%")
                | GovernmentJob.educational_qualification.ilike("%M.Sc%")
                | GovernmentJob.educational_qualification.ilike("%MCA%")
                | GovernmentJob.educational_qualification.ilike("%B.Tech%")
            )
        elif qualification == "postgraduate":
            query = query.filter(
                GovernmentJob.educational_qualification.ilike("%M.Sc%")
                | GovernmentJob.educational_qualification.ilike("%M.Tech%")
                | GovernmentJob.educational_qualification.ilike("%MCA%")
                | GovernmentJob.educational_qualification.ilike("%Ph.D%")
                | GovernmentJob.educational_qualification.ilike("%Postgraduate%")
            )
        else:
            query = query.filter(GovernmentJob.educational_qualification.ilike(f"%{qualification}%"))

    if board:
        query = query.filter(
            (GovernmentJob.recruitment_board.ilike(f"%{board}%"))
            | (GovernmentJob.recruitment_name.ilike(f"%{board}%"))
            | (GovernmentJob.department.ilike(f"%{board}%"))
            | (GovernmentJob.notification_number.ilike(f"%{board}%"))
        )
    if location:
        query = query.filter(GovernmentJob.location.ilike(f"%{location}%"))
    if state_filter:
        query = query.filter(
            (GovernmentJob.state_name.ilike(f"%{state_filter}%"))
            | (GovernmentJob.location.ilike(f"%{state_filter}%"))
        )
    if exam_category:
        if exam_category == "Technical Jobs":
            query = query.filter(GovernmentJob.job_type == "Technical")
        elif exam_category == "Non-Technical Jobs":
            query = query.filter(GovernmentJob.job_type == "Non-Technical")
        else:
            query = query.filter(GovernmentJob.exam_category == exam_category)
    if job_type:
        query = query.filter(GovernmentJob.job_type == job_type)
    if min_salary_raw.isdigit():
        query = query.filter(GovernmentJob.salary_min_approx >= int(min_salary_raw))

    today = today_ist()
    if deadline_days_raw.isdigit():
        cutoff_dl = today + timedelta(days=int(deadline_days_raw))
        query = query.filter(
            GovernmentJob.application_last_date >= today,
            GovernmentJob.application_last_date <= cutoff_dl,
        )
    if exam_days_raw.isdigit():
        cutoff_ex = today + timedelta(days=int(exam_days_raw))
        query = query.filter(
            GovernmentJob.exam_date.isnot(None),
            GovernmentJob.exam_date >= today,
            GovernmentJob.exam_date <= cutoff_ex,
        )
    if age_filter_raw.isdigit():
        age_val = int(age_filter_raw)
        query = query.filter(GovernmentJob.min_age <= age_val)

    # Sorting
    if sort_by == "latest":
        query = query.order_by(GovernmentJob.application_start_date.desc(), GovernmentJob.created_at.desc())
    elif sort_by == "upcoming_exam":
        query = query.order_by(GovernmentJob.exam_date.is_(None), GovernmentJob.exam_date.asc(), GovernmentJob.application_last_date.asc())
    elif sort_by == "highest_salary":
        query = query.order_by(GovernmentJob.salary_min_approx.is_(None), GovernmentJob.salary_min_approx.desc())
    elif sort_by == "vacancies":
        query = query.order_by(GovernmentJob.total_vacancies.is_(None), GovernmentJob.total_vacancies.desc())
    else:
        query = query.order_by(GovernmentJob.application_last_date.asc())

    jobs = query.all()

    # Optional category + age filter refinement using stored category relaxation rules
    if age_filter_raw.isdigit() and category_filter:
        age_val = int(age_filter_raw)
        refined = []
        for gj in jobs:
            rel = gj.get_category_relaxations()
            eff_max = gj.max_age + int(rel.get(category_filter, 0))
            if gj.min_age <= age_val <= eff_max:
                refined.append(gj)
        jobs = refined

    saved_ids = set()
    applied_map = {}
    eligibility_map = {}
    elig_counts = {
        "Eligible": 0,
        "Potentially Eligible": 0,
        "Manual Verification Required": 0,
        "Needs More Information": 0,
        "Not Eligible": 0,
    }

    checked_job = None
    checked_result = None

    bucket_counts = {"eligible": 0, "potentially": 0, "not_eligible": 0}
    if current_user.is_authenticated:
        saved_ids = {
            s.government_job_id
            for s in SavedJob.query.filter_by(user_id=current_user.id, job_sector="government").all()
            if s.government_job_id
        }
        applied_map = {
            a.government_job_id: a
            for a in UserJobApplication.query.filter_by(user_id=current_user.id).all()
        }
        filtered_jobs = []
        for gj in jobs:
            ev = evaluate_government_eligibility(current_user, gj)
            eligibility_map[gj.id] = ev
            elig_counts[ev["status"]] = elig_counts.get(ev["status"], 0) + 1
            if ev["status"] == "Eligible":
                bucket_counts["eligible"] += 1
            elif ev["status"] == "Not Eligible":
                bucket_counts["not_eligible"] += 1
            else:
                bucket_counts["potentially"] += 1

            if eligible_only and ev["status"] not in ("Eligible", "Potentially Eligible"):
                continue
            if elig_tab == "eligible" and ev["status"] != "Eligible":
                continue
            if elig_tab == "potentially" and ev["status"] not in ("Potentially Eligible", "Manual Verification Required", "Needs More Information"):
                continue
            if elig_tab == "not_eligible" and ev["status"] != "Not Eligible":
                continue
            filtered_jobs.append(gj)
        jobs = filtered_jobs

        check_id = request.args.get("check_id", "").strip()
        if check_id.isdigit():
            checked_job = db.session.get(GovernmentJob, int(check_id))
        elif jobs:
            checked_job = jobs[0]
        if checked_job:
            checked_result = eligibility_map.get(checked_job.id) or evaluate_government_eligibility(current_user, checked_job)

    # Group jobs by dedicated exam/recruitment portal for separate tabs & sections
    grouped_map: dict[str, list[GovernmentJob]] = {}
    for gj in jobs:
        grp = _portal_group_for_job(gj)
        grouped_map.setdefault(grp, []).append(gj)

    portal_tabs = []
    for grp in PORTAL_GROUP_ORDER:
        if grp in grouped_map:
            portal_tabs.append({"name": grp, "count": len(grouped_map[grp])})
    for grp in sorted(grouped_map):
        if grp not in PORTAL_GROUP_ORDER:
            portal_tabs.append({"name": grp, "count": len(grouped_map[grp])})

    if portal != "All" and portal in grouped_map:
        visible_sections = [{"name": portal, "jobs": grouped_map[portal]}]
        display_jobs = grouped_map[portal]
    else:
        portal = "All"
        visible_sections = [{"name": t["name"], "jobs": grouped_map[t["name"]]} for t in portal_tabs]
        display_jobs = jobs

    return render_template(
        "jobs/government_list.html",
        jobs=display_jobs,
        all_jobs_count=len(jobs),
        portal_tabs=portal_tabs,
        selected_portal=portal,
        visible_sections=visible_sections,
        view=view,
        active_count=active_count,
        archived_count=archived_count,
        saved_ids=saved_ids,
        applied_map=applied_map,
        selected_status=status,
        sort_by=sort_by,
        eligibility_map=eligibility_map,
        elig_counts=elig_counts,
        bucket_counts=bucket_counts,
        elig_tab=elig_tab,
        eligible_only=eligible_only,
        checked_job=checked_job,
        checked_result=checked_result,
        today_dt=today,
    )


@jobs_bp.route("/jobs/government/exams")
def government_exams():
    category = (request.args.get("category") or "All").strip()
    portal = (request.args.get("portal") or "All").strip()
    event_status = (request.args.get("status") or "All").strip()
    month_param = (request.args.get("month") or "").strip()

    today = today_ist()
    if month_param and len(month_param) == 7 and "-" in month_param:
        try:
            year_num, month_num = [int(x) for x in month_param.split("-")]
            if not (1 <= month_num <= 12):
                raise ValueError
        except ValueError:
            year_num, month_num = today.year, today.month
    else:
        year_num, month_num = today.year, today.month

    query = GovernmentJob.query.filter(GovernmentJob.verification_status == "Confirmed")
    if category != "All":
        if category == "Technical Jobs":
            query = query.filter(GovernmentJob.job_type == "Technical")
        elif category == "Non-Technical Jobs":
            query = query.filter(GovernmentJob.job_type == "Non-Technical")
        elif category == "Other State Governments":
            query = query.filter(
                ~GovernmentJob.state_name.in_(["All India", "Tamil Nadu"]),
                GovernmentJob.state_name.isnot(None),
            )
        else:
            query = query.filter(GovernmentJob.exam_category == category)

    if event_status != "All":
        query = query.filter(GovernmentJob.recruitment_status == event_status)

    jobs = query.order_by(
        GovernmentJob.exam_date.is_(None),
        GovernmentJob.exam_date.asc(),
        GovernmentJob.application_last_date.asc(),
    ).all()

    exam_grouped: dict[str, list[GovernmentJob]] = {}
    for gj in jobs:
        exam_grouped.setdefault(_portal_group_for_job(gj), []).append(gj)
    portal_tabs = [{"name": g, "count": len(exam_grouped[g])} for g in PORTAL_GROUP_ORDER if g in exam_grouped]
    for g in sorted(exam_grouped):
        if g not in PORTAL_GROUP_ORDER:
            portal_tabs.append({"name": g, "count": len(exam_grouped[g])})

    if portal != "All" and portal in exam_grouped:
        jobs = exam_grouped[portal]
        exam_sections = [{"name": portal, "jobs": jobs}]
    else:
        portal = "All"
        exam_sections = [{"name": t["name"], "jobs": exam_grouped[t["name"]]} for t in portal_tabs]

    events_by_day: dict[str, list[dict]] = {}
    all_events = []
    for gj in jobs:
        base_meta = {
            "job": gj,
            "source_url": gj.official_notification_url,
            "verified_at": gj.last_verified_at or gj.last_verified_date,
        }
        date_points = [
            ("App Start", gj.application_start_date, "info"),
            ("App Close", gj.application_last_date, "warning"),
            ("Admit Card", gj.admit_card_date, "primary"),
            ("Exam Date", gj.exam_date, "danger" if gj.recruitment_status in ("Cancelled", "Postponed") else "success"),
            ("Answer Key", gj.answer_key_date, "secondary"),
            ("Result", gj.result_date, "dark"),
        ]
        for label, dt_val, badge in date_points:
            if not dt_val:
                continue
            ev = {**base_meta, "event_type": label, "event_date": dt_val, "badge": badge}
            all_events.append(ev)
            iso = dt_val.isoformat()
            events_by_day.setdefault(iso, []).append(ev)

    all_events.sort(key=lambda e: e["event_date"])
    cal_weeks = calendar.Calendar(firstweekday=6).monthdatescalendar(year_num, month_num)
    month_label = f"{calendar.month_name[month_num]} {year_num}"
    prev_m = (year_num - 1, 12) if month_num == 1 else (year_num, month_num - 1)
    next_m = (year_num + 1, 1) if month_num == 12 else (year_num, month_num + 1)

    exam_categories = [
        "All",
        "Central Government",
        "Tamil Nadu Government",
        "Other State Governments",
        "Railway",
        "SSC",
        "UPSC",
        "Banking",
        "Police",
        "Teaching",
        "Technical Jobs",
        "Non-Technical Jobs",
    ]
    return render_template(
        "jobs/government_exams.html",
        jobs=jobs,
        all_events=all_events,
        events_by_day=events_by_day,
        cal_weeks=cal_weeks,
        month_num=month_num,
        year_num=year_num,
        month_label=month_label,
        prev_month=f"{prev_m[0]:04d}-{prev_m[1]:02d}",
        next_month=f"{next_m[0]:04d}-{next_m[1]:02d}",
        selected_category=category,
        selected_portal=portal,
        portal_tabs=portal_tabs,
        exam_sections=exam_sections,
        selected_status=event_status,
        exam_categories=exam_categories,
        today_dt=today,
    )


@jobs_bp.route("/jobs/government/compare")
@login_required
def compare_government_jobs():
    all_gov = (
        GovernmentJob.query.filter_by(verification_status="Confirmed", is_archived=False)
        .order_by(GovernmentJob.recruitment_name.asc())
        .all()
    )
    selected_ids = []
    for raw in request.args.getlist("job_ids"):
        if raw.isdigit():
            val = int(raw)
            if val not in selected_ids:
                selected_ids.append(val)
    if len(selected_ids) < 2 and len(all_gov) >= 2:
        selected_ids = [j.id for j in all_gov[:3]]
    selected_ids = selected_ids[:4]

    compared = []
    for jid in selected_ids:
        gj = db.session.get(GovernmentJob, jid)
        if gj and gj.verification_status == "Confirmed":
            ev = evaluate_government_eligibility(current_user, gj)
            compared.append({"job": gj, "elig": ev})

    def _spec(val):
        if val is None or str(val).strip() == "":
            return "Not Specified in Official Notification"
        return str(val).strip()

    def _fmt_dt(dt_val):
        return dt_val.strftime("%d %b %Y") if dt_val else "Not Specified in Official Notification"

    def _fmt_relax(gj):
        rel = gj.get_category_relaxations()
        if not rel:
            return "Not Specified in Official Notification"
        return ", ".join(f"{k}: +{v}y" for k, v in rel.items() if int(v) > 0) or "None specified"

    missing_token = "Not Specified in Official Notification"
    field_defs = [
        ("Department / Board", lambda c: _spec(c["job"].department)),
        ("Post Name", lambda c: _spec(c["job"].post_name)),
        ("Total Vacancies", lambda c: str(c["job"].total_vacancies) if c["job"].total_vacancies is not None else _spec(c["job"].vacancies_display)),
        ("Educational Qualification", lambda c: _spec(c["job"].educational_qualification)),
        ("Age Limit", lambda c: f"{c['job'].min_age} – {c['job'].max_age} yrs (Cutoff: {_fmt_dt(c['job'].age_cutoff_date)})" if c["job"].max_age else missing_token),
        ("Category Relaxation", lambda c: _fmt_relax(c["job"])),
        ("Salary / Pay Level", lambda c: _spec(c["job"].salary_pay_level)),
        ("Application Fee", lambda c: _spec(c["job"].application_fee)),
        ("Application Start Date", lambda c: _fmt_dt(c["job"].application_start_date)),
        ("Application Closing Date", lambda c: _fmt_dt(c["job"].application_last_date)),
        ("Exam Date", lambda c: _fmt_dt(c["job"].exam_date) if c["job"].exam_date else _spec(c["job"].exam_date_display)),
        ("Selection Process", lambda c: _spec(c["job"].selection_process)),
        ("Job Location", lambda c: _spec(c["job"].location)),
        ("Official Notification", lambda c: c["job"].notification_number),
        ("Your Eligibility Status", lambda c: c["elig"]["status"]),
    ]

    comparison_rows = []
    differing_fields = []
    for label, extractor in field_defs:
        vals = [extractor(c) for c in compared]
        known_vals = [v for v in vals if v != missing_token]
        # Never treat missing information as equal
        has_diff = len(set(known_vals)) > 1 or (len(known_vals) > 0 and len(known_vals) < len(vals))
        if has_diff:
            differing_fields.append(label)
        comparison_rows.append({
            "label": label,
            "cells": vals,
            "has_diff": has_diff,
            "all_missing": len(known_vals) == 0,
        })

    # Neutral comparison summary without inventing recommendations
    summary_notes = []
    if len(compared) >= 2:
        summary_notes.append(f"Comparing {len(compared)} confirmed notifications; differences highlighted across {len(differing_fields)} field(s).")
        eligible_posts = [c["job"].post_name for c in compared if c["elig"]["status"] in ("Eligible", "Potentially Eligible")]
        if eligible_posts:
            summary_notes.append(f"Rule-eligible posts among selection: {', '.join(eligible_posts)}.")
        dated_closing = [c["job"] for c in compared if c["job"].application_last_date]
        if dated_closing:
            earliest = min(dated_closing, key=lambda j: j.application_last_date)
            summary_notes.append(f"Earliest application deadline: {earliest.notification_number} ({earliest.application_last_date.strftime('%d %b %Y')}).")

    return render_template(
        "jobs/government_compare.html",
        all_gov=all_gov,
        compared=compared,
        selected_ids=selected_ids,
        comparison_rows=comparison_rows,
        summary_notes=summary_notes,
        missing_token=missing_token,
    )


@jobs_bp.route("/jobs/government/dashboard", methods=["GET", "POST"])
@login_required
def government_dashboard():
    setting = UserReminderSetting.query.filter_by(user_id=current_user.id).first()
    if not setting:
        setting = UserReminderSetting(user_id=current_user.id)
        db.session.add(setting)
        db.session.commit()

    if request.method == "POST":
        action = request.form.get("action")
        if action == "track_application":
            gid = request.form.get("government_job_id", "").strip()
            if gid.isdigit():
                gj = db.get_or_404(GovernmentJob, int(gid))
                app_rec = UserJobApplication.query.filter_by(
                    user_id=current_user.id, government_job_id=gj.id
                ).first()
                if not app_rec:
                    app_rec = UserJobApplication(user_id=current_user.id, government_job_id=gj.id)
                    db.session.add(app_rec)
                app_rec.application_status = (request.form.get("application_status") or "Applied").strip()
                app_rec.application_reference = (request.form.get("application_reference") or "").strip()[:100]
                app_rec.notes = (request.form.get("notes") or "").strip()[:255]
                db.session.commit()
                flash(f"Updated tracker for {gj.recruitment_name} ({app_rec.application_status}).", "success")

        elif action == "delete_application":
            aid = request.form.get("app_id", "").strip()
            if aid.isdigit():
                rec = UserJobApplication.query.filter_by(id=int(aid), user_id=current_user.id).first()
                if rec:
                    db.session.delete(rec)
                    db.session.commit()
                    flash("Removed application tracker entry.", "info")

        elif action == "save_reminders":
            setting.remind_opening = bool(request.form.get("remind_opening"))
            setting.remind_admit_card = bool(request.form.get("remind_admit_card"))
            setting.remind_result = bool(request.form.get("remind_result"))
            try:
                setting.remind_closing_days = max(1, min(30, int(request.form.get("remind_closing_days") or 5)))
                setting.remind_exam_days = max(1, min(60, int(request.form.get("remind_exam_days") or 7)))
            except ValueError:
                pass
            db.session.commit()
            created = generate_user_reminders()
            flash(f"Reminder preferences saved. {created} new in-app reminder(s) generated.", "success")

        next_url = request.form.get("next") or url_for("jobs.government_dashboard")
        return redirect(next_url)

    today = today_ist()
    confirmed = GovernmentJob.query.filter_by(verification_status="Confirmed")
    active_jobs = confirmed.filter_by(is_archived=False).order_by(GovernmentJob.application_last_date.asc()).all()
    expired_jobs = confirmed.filter_by(is_archived=True).order_by(GovernmentJob.application_last_date.desc()).all()

    eligible_jobs = []
    open_jobs = []
    closing_soon_jobs = []
    upcoming_exam_jobs = []
    for gj in active_jobs:
        if gj.recruitment_status in ("Application Open", "Closing Soon", "Open"):
            open_jobs.append(gj)
        if gj.recruitment_status == "Closing Soon":
            closing_soon_jobs.append(gj)
        if gj.exam_date and gj.exam_date >= today:
            upcoming_exam_jobs.append(gj)
        ev = evaluate_government_eligibility(current_user, gj)
        if ev["status"] in ("Eligible", "Potentially Eligible"):
            eligible_jobs.append({"job": gj, "elig": ev})

    saved_gov = (
        SavedJob.query.filter_by(user_id=current_user.id, job_sector="government")
        .order_by(SavedJob.saved_at.desc())
        .all()
    )
    tracked_apps = (
        UserJobApplication.query.filter_by(user_id=current_user.id)
        .order_by(UserJobApplication.updated_at.desc())
        .all()
    )
    applied_count = sum(1 for a in tracked_apps if a.application_status != "Saved")
    gov_notifications = (
        Notification.query.filter(
            (Notification.user_id == current_user.id) | (Notification.is_global.is_(True)),
            Notification.notification_type.in_(["Government Recruitment", "System"]),
        )
        .order_by(Notification.created_at.desc())
        .limit(12)
        .all()
    )

    kpis = {
        "active": len(active_jobs),
        "open": len(open_jobs),
        "closing_soon": len(closing_soon_jobs),
        "upcoming_exams": len(upcoming_exam_jobs),
        "eligible": len(eligible_jobs),
        "saved": len(saved_gov),
        "applied": applied_count,
        "expired": len(expired_jobs),
    }

    return render_template(
        "jobs/government_dashboard.html",
        kpis=kpis,
        active_jobs=active_jobs,
        eligible_jobs=eligible_jobs[:10],
        closing_soon_jobs=closing_soon_jobs,
        upcoming_exam_jobs=upcoming_exam_jobs[:8],
        expired_jobs=expired_jobs[:10],
        saved_gov=saved_gov,
        tracked_apps=tracked_apps,
        setting=setting,
        gov_notifications=gov_notifications,
    )


@jobs_bp.route("/jobs/private/<int:job_id>")
def private_detail(job_id):
    job = db.get_or_404(PrivateJob, job_id)
    match_result = None
    is_saved = False
    if current_user.is_authenticated:
        weights = current_app.config.get("MATCH_WEIGHTS")
        match_result = evaluate_private_job_match(current_user, job, weights=weights)
        is_saved = bool(
            SavedJob.query.filter_by(user_id=current_user.id, job_sector="private", private_job_id=job.id).first()
        )
    return render_template("jobs/detail.html", sector="private", job=job, match_result=match_result, is_saved=is_saved)


@jobs_bp.route("/jobs/government/<int:job_id>")
def government_detail(job_id):
    job = db.get_or_404(GovernmentJob, job_id)
    if job.verification_status != "Confirmed" and not (current_user.is_authenticated and current_user.is_admin):
        abort(404)
    elig_result = None
    is_saved = False
    user_app = None
    if current_user.is_authenticated:
        elig_result = evaluate_government_eligibility(current_user, job)
        is_saved = bool(
            SavedJob.query.filter_by(user_id=current_user.id, job_sector="government", government_job_id=job.id).first()
        )
        user_app = UserJobApplication.query.filter_by(user_id=current_user.id, government_job_id=job.id).first()
    revisions = (
        GovernmentJobRevision.query.filter_by(government_job_id=job.id)
        .order_by(GovernmentJobRevision.created_at.desc())
        .limit(10)
        .all()
    )
    return render_template(
        "jobs/detail.html",
        sector="government",
        job=job,
        elig_result=elig_result,
        is_saved=is_saved,
        user_app=user_app,
        revisions=revisions,
    )


@jobs_bp.route("/jobs/private/matches")
@login_required
def private_matches():
    open_jobs = PrivateJob.query.filter_by(vacancy_status="Open").order_by(PrivateJob.posted_date.desc()).all()
    weights = current_app.config.get("MATCH_WEIGHTS")
    results = []
    for job in open_jobs:
        res = evaluate_private_job_match(current_user, job, weights=weights)
        results.append({"job": job, "res": res})

        # Persist latest match snapshot for tracker/reports if not duplicated in same session
        recent = (
            JobMatch.query.filter_by(user_id=current_user.id, private_job_id=job.id)
            .order_by(JobMatch.created_at.desc())
            .first()
        )
        if not recent or abs(recent.match_score - res["match_score"]) > 0.01:
            db.session.add(
                JobMatch(
                    user_id=current_user.id,
                    private_job_id=job.id,
                    match_score=res["match_score"],
                    match_category=res["match_category"],
                    mandatory_qualified=res["mandatory_qualified"],
                    matched_skills_json=json.dumps(res["matched_skills"]),
                    missing_skills_json=json.dumps(res["missing_skills"]),
                    breakdown_json=json.dumps(res["breakdown"]),
                    reason=res["reason"],
                )
            )
    db.session.commit()
    results.sort(key=lambda x: x["res"]["match_score"], reverse=True)
    return render_template("jobs/private_matches.html", results=results, weights=weights)


@jobs_bp.route("/jobs/government/eligibility")
@jobs_bp.route("/jobs/government/<int:job_id>/eligibility")
@login_required
def government_eligibility(job_id=None):
    all_gov = (
        GovernmentJob.query.filter_by(is_archived=False, verification_status="Confirmed")
        .order_by(GovernmentJob.application_last_date.asc())
        .all()
    )
    if not all_gov:
        flash("No active verified government notifications are currently available.", "info")
        return render_template(
            "jobs/government_eligibility.html",
            all_gov=[],
            selected_job=None,
            result=None,
            overview=[],
            counts={"Eligible": 0, "Potentially Eligible": 0, "Manual Verification Required": 0, "Needs More Information": 0, "Not Eligible": 0},
            filter_mode="all",
        )

    selected_job = db.get_or_404(GovernmentJob, job_id) if job_id else all_gov[0]
    result = evaluate_government_eligibility(current_user, selected_job)

    # Save audit snapshot
    db.session.add(
        EligibilityResult(
            user_id=current_user.id,
            government_job_id=selected_job.id,
            status=result["status"],
            checks_json=json.dumps(result["checks"]),
            summary_explanation=result["summary_explanation"],
        )
    )
    db.session.commit()

    # Evaluate overview across all active gov posts with optional filter
    filter_mode = (request.args.get("filter") or "all").strip()
    overview = []
    counts = {
        "Eligible": 0,
        "Potentially Eligible": 0,
        "Manual Verification Required": 0,
        "Needs More Information": 0,
        "Not Eligible": 0,
    }
    for gj in all_gov:
        ev = evaluate_government_eligibility(current_user, gj)
        counts[ev["status"]] = counts.get(ev["status"], 0) + 1
        if filter_mode == "eligible" and ev["status"] not in ("Eligible", "Potentially Eligible"):
            continue
        if filter_mode in ("TNPSC", "SSC", "RRB", "UPSC", "IBPS", "SBI", "TNUSRB") and filter_mode.lower() not in (gj.recruitment_name + " " + gj.department + " " + gj.notification_number).lower():
            continue
        overview.append({"job": gj, "status": ev["status"]})

    return render_template(
        "jobs/government_eligibility.html",
        all_gov=all_gov,
        selected_job=selected_job,
        result=result,
        overview=overview,
        counts=counts,
        filter_mode=filter_mode,
    )


@jobs_bp.route("/jobs/skill-gap", methods=["GET", "POST"])
@jobs_bp.route("/jobs/skill-gap/<sector>/<int:job_id>", methods=["GET", "POST"])
@login_required
def skill_gap(sector="private", job_id=None):
    # Skill Gap analysis is strictly for Private Sector roles
    if sector != "private":
        return redirect(url_for("jobs.skill_gap"))

    private_jobs = PrivateJob.query.filter_by(vacancy_status="Open").order_by(PrivateJob.title).all()
    selected_job = db.get_or_404(PrivateJob, job_id) if job_id else (private_jobs[0] if private_jobs else None)

    simulated_skills = []
    what_if_match = None

    if request.method == "POST" and selected_job:
        action = request.form.get("action", "simulate")
        simulated_skills = [s.strip() for s in request.form.getlist("simulated_skills") if s.strip()]

        if action == "confirm_save" and simulated_skills:
            # Explicit user confirmation before updating verified profile
            added = []
            for sk_name in simulated_skills:
                sk_obj = Skill.query.filter(Skill.name.ilike(sk_name)).first()
                if sk_obj and not UserSkill.query.filter_by(user_id=current_user.id, skill_id=sk_obj.id).first():
                    db.session.add(
                        UserSkill(
                            user_id=current_user.id,
                            skill_id=sk_obj.id,
                            proficiency="Intermediate",
                            source="Verified",
                            is_verified=True,
                        )
                    )
                    added.append(sk_obj.name)
            db.session.commit()
            simulated_skills = []
            flash(
                f"Confirmed & added to your verified profile: {', '.join(added) if added else 'already present'}.",
                "success",
            )
            return redirect(url_for("jobs.skill_gap", sector="private", job_id=selected_job.id))

    if not selected_job:
        flash("No private jobs available for skill gap analysis.", "info")
        return render_template(
            "jobs/skill_gap.html",
            private_jobs=private_jobs,
            selected_job=None,
            sector="private",
            gap=None,
            baseline_match=None,
            what_if_match=None,
        )

    gap = analyze_skill_gap(current_user, selected_job, sector="private", extra_skills=simulated_skills)
    weights = current_app.config.get("MATCH_WEIGHTS")
    baseline_match = evaluate_private_job_match(current_user, selected_job, weights=weights)
    if simulated_skills:
        what_if_match = evaluate_private_job_match(
            current_user, selected_job, weights=weights, extra_skills=simulated_skills
        )

    # Save progress snapshot on clean GET (baseline, not temporary simulation)
    if request.method == "GET":
        last_rep = (
            SkillGapReport.query.filter_by(
                user_id=current_user.id,
                job_sector="private",
                private_job_id=selected_job.id,
            )
            .order_by(SkillGapReport.created_at.desc())
            .first()
        )
        if not last_rep or abs(last_rep.skill_match_percentage - gap["skill_match_percentage"]) > 0.01:
            db.session.add(
                SkillGapReport(
                    user_id=current_user.id,
                    job_sector="private",
                    private_job_id=selected_job.id,
                    government_job_id=None,
                    job_title_snapshot=gap["job_title"],
                    skill_match_percentage=gap["skill_match_percentage"],
                    matched_skills_json=json.dumps(gap["matched_skills"]),
                    missing_skills_json=json.dumps(gap["missing_skills"]),
                    recommendations_json=json.dumps(gap["improvement_plan"]),
                )
            )
            db.session.commit()

    return render_template(
        "jobs/skill_gap.html",
        private_jobs=private_jobs,
        selected_job=selected_job,
        sector="private",
        gap=gap,
        baseline_match=baseline_match,
        what_if_match=what_if_match,
    )


@jobs_bp.route("/career/roadmap")
@login_required
def career_roadmap():
    open_jobs = PrivateJob.query.filter_by(vacancy_status="Open").all()
    weights = current_app.config.get("MATCH_WEIGHTS")
    top_matches = []
    missing_freq: dict[str, int] = {}
    for job in open_jobs:
        res = evaluate_private_job_match(current_user, job, weights=weights)
        top_matches.append({
            "id": job.id,
            "title": job.title,
            "company": job.company.name if job.company else "",
            "match_score": res["match_score"],
            "match_category": res["match_category"],
        })
        for sk in res["missing_skills"]:
            missing_freq[sk] = missing_freq.get(sk, 0) + 1

    top_matches.sort(key=lambda x: x["match_score"], reverse=True)
    sorted_missing = sorted(missing_freq.items(), key=lambda x: x[1], reverse=True)
    roadmap_data = generate_career_recommendations(current_user, top_matches, sorted_missing)

    return render_template("jobs/career_roadmap.html", roadmap=roadmap_data, top_matches=top_matches[:5])


@jobs_bp.route("/jobs/compare")
@login_required
def compare_jobs():
    all_jobs = PrivateJob.query.filter_by(vacancy_status="Open").order_by(PrivateJob.title).all()
    selected_ids = []
    for raw in request.args.getlist("job_ids"):
        if raw.isdigit():
            selected_ids.append(int(raw))
    if not selected_ids and len(all_jobs) >= 2:
        selected_ids = [j.id for j in all_jobs[:3]]
    selected_ids = selected_ids[:3]

    weights = current_app.config.get("MATCH_WEIGHTS")
    compared = []
    for jid in selected_ids:
        job = db.session.get(PrivateJob, jid)
        if job:
            res = evaluate_private_job_match(current_user, job, weights=weights)
            compared.append({"job": job, "res": res})

    return render_template("jobs/compare.html", all_jobs=all_jobs, compared=compared, selected_ids=selected_ids)
