import json
import os
from datetime import datetime
from flask import Blueprint, current_app, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user, login_required
from app.ai.recommender import generate_career_recommendations
from app.extensions import db
from app.models import (
    Certification,
    EligibilityResult,
    GovernmentJob,
    JobMatch,
    Notification,
    PrivateJob,
    Project,
    Qualification,
    SavedJob,
    Skill,
    SkillGapReport,
    UserProfile,
    UserSkill,
    WorkExperience,
)
from app.services.eligibility_engine import evaluate_government_eligibility
from app.services.matching_engine import evaluate_private_job_match
from app.services.report_service import generate_user_pdf_report
from app.services.skill_gap_service import analyze_skill_gap

user_bp = Blueprint("user", __name__)


def _ensure_profile(user):
    if not user.profile:
        prof = UserProfile(user_id=user.id, category="General", preferred_job_sector="Both")
        db.session.add(prof)
        db.session.commit()
    return user.profile


@user_bp.route("/dashboard")
@login_required
def dashboard():
    profile = _ensure_profile(current_user)
    open_private = PrivateJob.query.filter_by(vacancy_status="Open").order_by(PrivateJob.posted_date.desc()).all()
    open_gov = (
        GovernmentJob.query.filter_by(is_archived=False, verification_status="Confirmed")
        .filter(GovernmentJob.recruitment_status.in_(["Open", "Application Open", "Closing Soon", "Upcoming"]))
        .all()
    )

    weights = current_app.config.get("MATCH_WEIGHTS")
    evaluated_private = []
    for job in open_private:
        res = evaluate_private_job_match(current_user, job, weights=weights)
        evaluated_private.append({"job": job, "result": res})
    evaluated_private.sort(key=lambda x: x["result"]["match_score"], reverse=True)

    # Smart Job Alerts: latest open jobs with >= 55% match or posted in last 7 days
    smart_alerts = [item for item in evaluated_private if item["result"]["match_score"] >= 55][:5]

    gov_summary = {
        "Eligible": 0,
        "Potentially Eligible": 0,
        "Not Eligible": 0,
        "Needs More Information": 0,
        "Manual Verification Required": 0,
    }
    for gj in open_gov:
        eres = evaluate_government_eligibility(current_user, gj)
        gov_summary[eres["status"]] = gov_summary.get(eres["status"], 0) + 1
    gov_summary["eligible_total"] = gov_summary["Eligible"] + gov_summary["Potentially Eligible"]

    notifications = (
        Notification.query.filter((Notification.user_id == current_user.id) | (Notification.is_global.is_(True)))
        .order_by(Notification.created_at.desc())
        .limit(6)
        .all()
    )

    # Skill category breakdown for Chart.js
    cat_counts = {}
    for us in current_user.user_skills:
        if us.skill and us.is_verified and getattr(us, "verification_status", "Verified") == "Verified":
            cat_counts[us.skill.category] = cat_counts.get(us.skill.category, 0) + 1

    top_chart_labels = [x["job"].title[:24] for x in evaluated_private[:5]]
    top_chart_scores = [x["result"]["match_score"] for x in evaluated_private[:5]]
    private_matched_count = sum(1 for x in evaluated_private if x["result"]["match_score"] >= 60)

    missing_freq = {}
    for item in evaluated_private[:10]:
        for sk in item["result"]["missing_skills"]:
            missing_freq[sk] = missing_freq.get(sk, 0) + 1
    top_missing_skills = [k for k, _ in sorted(missing_freq.items(), key=lambda x: x[1], reverse=True)[:6]]

    from app.services.gov_lifecycle_service import today_ist
    today = today_ist()
    upcoming_deadlines = []
    for gj in open_gov:
        if gj.application_last_date and gj.application_last_date >= today:
            upcoming_deadlines.append({
                "title": gj.post_name,
                "org": gj.recruitment_board or gj.department,
                "deadline": gj.application_last_date,
                "url": url_for("jobs.government_detail", job_id=gj.id),
                "sector": "Government",
            })
    upcoming_deadlines.sort(key=lambda x: x["deadline"])
    upcoming_deadlines = upcoming_deadlines[:5]

    recent_activity = []
    if current_user.resumes:
        r0 = current_user.resumes[0]
        recent_activity.append({"label": f"Uploaded resume: {r0.original_filename}", "when": r0.uploaded_at, "url": url_for("resume.results", resume_id=r0.id)})
    for sg in SkillGapReport.query.filter_by(user_id=current_user.id).order_by(SkillGapReport.created_at.desc()).limit(2).all():
        recent_activity.append({"label": f"Skill gap check: {sg.job_title_snapshot} ({sg.skill_match_percentage}%)", "when": sg.created_at, "url": url_for("user.reports")})
    for er in EligibilityResult.query.filter_by(user_id=current_user.id).order_by(EligibilityResult.checked_at.desc()).limit(2).all():
        recent_activity.append({"label": f"Eligibility check: {er.status}", "when": er.checked_at, "url": url_for("jobs.government_eligibility", job_id=er.government_job_id)})
    recent_activity.sort(key=lambda x: x["when"], reverse=True)

    return render_template(
        "user/dashboard.html",
        profile=profile,
        top_matches=evaluated_private[:5],
        smart_alerts=smart_alerts,
        gov_summary=gov_summary,
        private_matched_count=private_matched_count,
        top_missing_skills=top_missing_skills,
        upcoming_deadlines=upcoming_deadlines,
        recent_activity=recent_activity[:5],
        saved_count=SavedJob.query.filter_by(user_id=current_user.id).count(),
        resume_count=len(current_user.resumes),
        latest_resume=current_user.resumes[0] if current_user.resumes else None,
        verified_skill_count=len(current_user.get_verified_skill_names()),
        notifications=notifications,
        cat_counts=cat_counts,
        top_chart_labels=top_chart_labels,
        top_chart_scores=top_chart_scores,
    )


@user_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    prof = _ensure_profile(current_user)
    if request.method == "POST":
        action = request.form.get("action", "update_profile")

        if action == "update_profile":
            current_user.full_name = (request.form.get("full_name") or current_user.full_name).strip()
            prof.phone = (request.form.get("phone") or "").strip() or None
            dob_str = (request.form.get("date_of_birth") or "").strip()
            if dob_str:
                try:
                    prof.date_of_birth = datetime.strptime(dob_str, "%Y-%m-%d").date()
                except ValueError:
                    flash("Invalid date of birth format.", "warning")
            else:
                prof.date_of_birth = None
            prof.category = request.form.get("category") or "General"
            prof.gender = (request.form.get("gender") or "").strip() or None
            prof.location = (request.form.get("location") or "").strip() or None
            prof.highest_qualification = (request.form.get("highest_qualification") or "").strip() or None
            prof.specialization = (request.form.get("specialization") or "").strip() or None
            prof.college_university = (request.form.get("college_university") or "").strip() or None
            gy_str = (request.form.get("graduation_year") or "").strip()
            prof.graduation_year = int(gy_str) if gy_str.isdigit() else None
            try:
                prof.total_experience_years = max(0.0, float(request.form.get("total_experience_years") or 0.0))
            except ValueError:
                prof.total_experience_years = 0.0
            prof.preferred_job_sector = request.form.get("preferred_job_sector") or "Both"
            prof.career_interests = (request.form.get("career_interests") or "").strip() or None
            prof.has_community_certificate = bool(request.form.get("has_community_certificate"))
            prof.has_ncl_certificate = bool(request.form.get("has_ncl_certificate"))
            prof.has_educational_certificates = bool(request.form.get("has_educational_certificates"))
            prof.summary = (request.form.get("summary") or "").strip() or None
            prof.is_verified = True
            db.session.commit()
            flash("Your verified profile has been saved.", "success")

        elif action == "add_skill":
            skill_id = request.form.get("skill_id")
            proficiency = request.form.get("proficiency") or "Intermediate"
            if skill_id and skill_id.isdigit():
                sk = db.session.get(Skill, int(skill_id))
                if sk:
                    existing = UserSkill.query.filter_by(user_id=current_user.id, skill_id=sk.id).first()
                    if existing:
                        existing.proficiency = proficiency
                        existing.is_verified = True
                    else:
                        db.session.add(
                            UserSkill(
                                user_id=current_user.id,
                                skill_id=sk.id,
                                proficiency=proficiency,
                                source="Manual",
                                is_verified=True,
                            )
                        )
                    db.session.commit()
                    flash(f"Added skill '{sk.name}' to your profile.", "success")

        elif action == "remove_skill":
            us_id = request.form.get("user_skill_id")
            if us_id and us_id.isdigit():
                us = UserSkill.query.filter_by(id=int(us_id), user_id=current_user.id).first()
                if us:
                    db.session.delete(us)
                    db.session.commit()
                    flash("Skill removed from profile.", "info")

        elif action == "add_project":
            title = (request.form.get("title") or "").strip()
            if title:
                db.session.add(
                    Project(
                        user_id=current_user.id,
                        title=title,
                        technologies=(request.form.get("technologies") or "").strip(),
                        description=(request.form.get("description") or "").strip(),
                    )
                )
                db.session.commit()
                flash("Project added to profile.", "success")

        elif action == "add_certification":
            title = (request.form.get("title") or "").strip()
            if title:
                yr_str = (request.form.get("issue_year") or "").strip()
                db.session.add(
                    Certification(
                        user_id=current_user.id,
                        title=title,
                        issuer=(request.form.get("issuer") or "").strip(),
                        issue_year=int(yr_str) if yr_str.isdigit() else None,
                    )
                )
                db.session.commit()
                flash("Certification added to profile.", "success")

        elif action == "add_experience":
            role_title = (request.form.get("role_title") or "").strip()
            if role_title:
                try:
                    yrs = float(request.form.get("years") or 0.0)
                except ValueError:
                    yrs = 0.0
                db.session.add(
                    WorkExperience(
                        user_id=current_user.id,
                        role_title=role_title,
                        organization=(request.form.get("organization") or "").strip(),
                        duration_text=(request.form.get("duration_text") or "").strip(),
                        years=yrs,
                        description=(request.form.get("description") or "").strip(),
                    )
                )
                db.session.commit()
                flash("Experience record added.", "success")

        return redirect(url_for("user.profile"))

    all_skills = Skill.query.filter_by(is_active=True).order_by(Skill.name).all()
    qualifications = Qualification.query.order_by(Qualification.level_rank, Qualification.name).all()
    return render_template("user/profile.html", profile=prof, all_skills=all_skills, qualifications=qualifications)


@user_bp.route("/saved-jobs", methods=["GET", "POST"])
@login_required
def saved_jobs():
    if request.method == "POST":
        action = request.form.get("action")
        sector = request.form.get("sector", "private")
        job_id = request.form.get("job_id")
        if action == "save" and job_id and job_id.isdigit():
            jid = int(job_id)
            if sector == "private":
                exists = SavedJob.query.filter_by(user_id=current_user.id, job_sector="private", private_job_id=jid).first()
                if not exists:
                    db.session.add(SavedJob(user_id=current_user.id, job_sector="private", private_job_id=jid))
            else:
                exists = SavedJob.query.filter_by(user_id=current_user.id, job_sector="government", government_job_id=jid).first()
                if not exists:
                    db.session.add(SavedJob(user_id=current_user.id, job_sector="government", government_job_id=jid))
            db.session.commit()
            flash("Job saved to your bookmarks.", "success")
        elif action == "remove":
            sj_id = request.form.get("saved_id")
            if sj_id and sj_id.isdigit():
                sj = SavedJob.query.filter_by(id=int(sj_id), user_id=current_user.id).first()
                if sj:
                    db.session.delete(sj)
                    db.session.commit()
                    flash("Removed from saved jobs.", "info")
        return redirect(request.referrer or url_for("user.saved_jobs"))

    items = SavedJob.query.filter_by(user_id=current_user.id).order_by(SavedJob.saved_at.desc()).all()
    return render_template("user/saved_jobs.html", saved_items=items)


@user_bp.route("/progress")
@login_required
def progress():
    gap_history = (
        SkillGapReport.query.filter_by(user_id=current_user.id)
        .order_by(SkillGapReport.created_at.asc())
        .all()
    )
    match_history = (
        JobMatch.query.filter_by(user_id=current_user.id)
        .order_by(JobMatch.created_at.desc())
        .limit(20)
        .all()
    )
    chart_labels = [f"{r.created_at.strftime('%d %b')} ({r.job_title_snapshot[:15]})" for r in gap_history]
    chart_values = [r.skill_match_percentage for r in gap_history]
    return render_template(
        "user/progress.html",
        gap_history=list(reversed(gap_history)),
        match_history=match_history,
        chart_labels=chart_labels,
        chart_values=chart_values,
    )


@user_bp.route("/reports")
@login_required
def reports():
    gap_reports = (
        SkillGapReport.query.filter_by(user_id=current_user.id)
        .order_by(SkillGapReport.created_at.desc())
        .all()
    )
    eligibility_reports = (
        EligibilityResult.query.filter_by(user_id=current_user.id)
        .order_by(EligibilityResult.checked_at.desc())
        .all()
    )
    return render_template("user/reports.html", gap_reports=gap_reports, eligibility_reports=eligibility_reports)


@user_bp.route("/reports/download-pdf")
@login_required
def download_pdf_report():
    latest_resume = current_user.resumes[0] if current_user.resumes else None
    latest_resume_data = latest_resume.get_extracted_data() if latest_resume else {}

    weights = current_app.config.get("MATCH_WEIGHTS")
    open_private = PrivateJob.query.filter_by(vacancy_status="Open").all()
    private_matches = []
    missing_freq: dict[str, int] = {}
    for job in open_private:
        res = evaluate_private_job_match(current_user, job, weights=weights)
        private_matches.append({
            "title": job.title,
            "company": job.company.name if job.company else "Company",
            "match_score": res["match_score"],
            "match_category": res["match_category"],
            "missing_skills": res["missing_skills"],
        })
        for sk in res["missing_skills"]:
            missing_freq[sk] = missing_freq.get(sk, 0) + 1
    private_matches.sort(key=lambda x: x["match_score"], reverse=True)

    open_gov = (
        GovernmentJob.query.filter_by(is_archived=False, verification_status="Confirmed")
        .filter(GovernmentJob.recruitment_status.in_(["Open", "Application Open", "Closing Soon", "Upcoming"]))
        .all()
    )
    gov_results = []
    for gj in open_gov:
        eres = evaluate_government_eligibility(current_user, gj)
        gov_results.append({
            "post_name": gj.post_name,
            "department": gj.department,
            "notification_number": gj.notification_number,
            "source": gj.source,
            "status": eres["status"],
        })

    top_job = open_private[0] if open_private else None
    if private_matches:
        top_job_obj = PrivateJob.query.filter_by(title=private_matches[0]["title"]).first() or top_job
    else:
        top_job_obj = top_job

    skill_gap_summary = analyze_skill_gap(current_user, top_job_obj, sector="private") if top_job_obj else {}
    sorted_missing = sorted(missing_freq.items(), key=lambda x: x[1], reverse=True)
    recommendations = generate_career_recommendations(current_user, private_matches, sorted_missing)

    report_dir = current_app.config["REPORT_FOLDER"]
    filename = f"skill_gap_report_user_{current_user.id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    output_path = os.path.join(report_dir, filename)

    generate_user_pdf_report(
        output_path=output_path,
        user=current_user,
        latest_resume_data=latest_resume_data,
        private_matches=private_matches,
        gov_results=gov_results,
        skill_gap_summary=skill_gap_summary,
        recommendations=recommendations,
    )

    return send_file(output_path, as_attachment=True, download_name=filename, mimetype="application/pdf")
