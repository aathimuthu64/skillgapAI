from typing import Iterable, Optional
from app.models.skill import LearningResource, Skill


def analyze_skill_gap(
    user,
    job,
    sector: str = "private",
    extra_skills: Optional[Iterable[str]] = None,
) -> dict:
    """
    Compare a job's required skills against the user's verified skills
    (plus optional What-If simulated skills).
    """
    verified_names = {
        us.skill.name
        for us in user.user_skills
        if us.skill and us.is_verified and getattr(us, "verification_status", "Verified") == "Verified"
    }
    simulated_set = set()
    if extra_skills:
        simulated_set = {s.strip() for s in extra_skills if s and s.strip()}

    effective_skills = verified_names | simulated_set
    effective_lower = {s.lower(): s for s in effective_skills}

    required_skills = job.get_required_skills()
    if sector == "private" and getattr(job, "required_languages", None):
        for lang in [x.strip() for x in job.required_languages.split(",") if x.strip()]:
            if lang not in required_skills:
                required_skills.append(lang)

    matched_skills = [sk for sk in required_skills if sk.lower() in effective_lower]
    missing_skills = [sk for sk in required_skills if sk.lower() not in effective_lower]

    if required_skills:
        skill_match_pct = round((len(matched_skills) / len(required_skills)) * 100.0, 2)
    else:
        skill_match_pct = 100.0

    # Build actionable improvement plan from DB LearningResource records
    improvement_plan = []
    for sk_name in missing_skills:
        skill_obj = Skill.query.filter(Skill.name.ilike(sk_name)).first()
        resources = []
        if skill_obj:
            db_res = LearningResource.query.filter_by(skill_id=skill_obj.id).all()
            for r in db_res:
                resources.append({
                    "title": r.title,
                    "provider": r.provider,
                    "type": r.resource_type,
                    "difficulty": r.difficulty,
                    "url": r.url,
                    "hours": r.estimated_hours,
                    "is_free": r.is_free,
                })
        if not resources:
            resources.append({
                "title": f"Fundamentals & Hands-on Practice in {sk_name}",
                "provider": "Official Documentation / Self-Paced",
                "type": "Documentation",
                "difficulty": "Beginner",
                "url": f"https://www.google.com/search?q={sk_name.replace(' ', '+')}+tutorial+documentation",
                "hours": 12,
                "is_free": True,
            })

        improvement_plan.append({
            "skill": sk_name,
            "priority": "High" if len(improvement_plan) < 3 else "Medium",
            "estimated_weeks": 2 if len(improvement_plan) < 2 else 3,
            "resources": resources,
        })

    job_title = job.title if sector == "private" else f"{job.post_name} ({job.department})"
    return {
        "job_id": job.id,
        "sector": sector,
        "job_title": job_title,
        "required_skills": required_skills,
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "verified_skills": sorted(verified_names),
        "simulated_skills": sorted(simulated_set - verified_names),
        "skill_match_percentage": skill_match_pct,
        "improvement_plan": improvement_plan,
        "chart_data": {
            "labels": ["Matched Skills", "Missing Skills"],
            "counts": [len(matched_skills), len(missing_skills)],
            "skill_labels": required_skills,
            "skill_status": [100 if sk in matched_skills else 0 for sk in required_skills],
        },
    }
