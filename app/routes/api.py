from flask import Blueprint, current_app, jsonify, request
from flask_login import current_user, login_required
from app.extensions import csrf
from app.models import GovernmentJob, PrivateJob
from app.services.matching_engine import evaluate_private_job_match
from app.services.skill_gap_service import analyze_skill_gap

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.route("/health")
def health():
    return jsonify({"status": "ok", "service": "AI Skill Gap Analyzer"})


@api_bp.route("/jobs/private")
def api_private_jobs():
    jobs = PrivateJob.query.filter_by(vacancy_status="Open").order_by(PrivateJob.posted_date.desc()).all()
    return jsonify([
        {
            "id": j.id,
            "job_code": j.job_code,
            "title": j.title,
            "company": j.company.name if j.company else None,
            "location": j.location,
            "salary": j.salary_display,
            "required_qualification": j.required_qualification,
            "required_skills": j.get_required_skills(),
            "is_demo_data": j.is_demo_data,
        }
        for j in jobs
    ])


@api_bp.route("/jobs/government")
def api_gov_jobs():
    jobs = GovernmentJob.query.filter_by(recruitment_status="Open").order_by(GovernmentJob.application_last_date.asc()).all()
    return jsonify([
        {
            "id": j.id,
            "recruitment_name": j.recruitment_name,
            "post_name": j.post_name,
            "department": j.department,
            "notification_number": j.notification_number,
            "educational_qualification": j.educational_qualification,
            "min_age": j.min_age,
            "max_age": j.max_age,
            "age_cutoff_date": j.age_cutoff_date.isoformat(),
            "is_demo_data": j.is_demo_data,
        }
        for j in jobs
    ])


@api_bp.route("/matches")
@login_required
def api_matches():
    weights = current_app.config.get("MATCH_WEIGHTS")
    jobs = PrivateJob.query.filter_by(vacancy_status="Open").all()
    data = []
    for job in jobs:
        res = evaluate_private_job_match(current_user, job, weights=weights)
        data.append({"job_id": job.id, "title": job.title, **res})
    data.sort(key=lambda x: x["match_score"], reverse=True)
    return jsonify(data)


@api_bp.route("/what-if-match", methods=["POST"])
@csrf.exempt
@login_required
def api_what_if_match():
    payload = request.get_json(silent=True) or {}
    job_id = payload.get("job_id")
    extra_skills = payload.get("extra_skills") or []
    job = PrivateJob.query.get(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404
    weights = current_app.config.get("MATCH_WEIGHTS")
    match_res = evaluate_private_job_match(current_user, job, weights=weights, extra_skills=extra_skills)
    gap_res = analyze_skill_gap(current_user, job, sector="private", extra_skills=extra_skills)
    return jsonify({"match": match_res, "skill_gap": gap_res})
