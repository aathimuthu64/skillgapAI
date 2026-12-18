from app.models import PrivateJob, User
from app.services.matching_engine import evaluate_private_job_match
from app.services.skill_gap_service import analyze_skill_gap


def test_private_job_matching_and_mandatory_guard(app):
    demo_user = User.query.filter_by(email="arun.kumar@student.demo").first()
    # Job requiring 0 exp & M.Sc/B.Tech -> Caterpillar Software Engineer
    entry_job = PrivateJob.query.filter_by(job_code="IND-CAT-PY01").first()
    res = evaluate_private_job_match(demo_user, entry_job)
    assert res["mandatory_qualified"] is True
    assert res["match_score"] >= 60.0
    assert "Python" in res["matched_skills"]
    assert [f["name"] for f in res["ordered_factors"]] == [
        "Educational Qualification",
        "Technical Skills",
        "Programming Languages",
        "Work Experience",
        "Projects",
        "Certifications",
        "Job Description Keywords",
    ]

    # Job requiring 2.0 yrs exp (user only has 0.5 yrs) -> mandatory requirement fails, cannot score Strong/Partial
    senior_job = PrivateJob.query.filter_by(job_code="IND-INF-ML12").first()
    res_senior = evaluate_private_job_match(demo_user, senior_job)
    assert res_senior["mandatory_qualified"] is False
    assert res_senior["match_score"] <= 55.0
    assert res_senior["match_category"] == "Low Match"


def test_skill_gap_and_what_if_simulation(app):
    demo_user = User.query.filter_by(email="arun.kumar@student.demo").first()
    entry_job = PrivateJob.query.filter_by(job_code="IND-CAT-PY01").first()

    baseline = analyze_skill_gap(demo_user, entry_job, sector="private")
    assert "REST API" in baseline["missing_skills"]
    assert baseline["skill_match_percentage"] < 100.0

    simulated = analyze_skill_gap(demo_user, entry_job, sector="private", extra_skills=["REST API"])
    assert "REST API" in simulated["matched_skills"]
    assert simulated["skill_match_percentage"] > baseline["skill_match_percentage"]
