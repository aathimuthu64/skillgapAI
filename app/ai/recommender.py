import json
from flask import current_app
from app.models.skill import LearningResource, Skill

# Curated local role taxonomy for reliable rule-based fallback
CAREER_TRACKS = [
    {
        "role": "Python Backend Developer",
        "core_skills": ["Python", "Flask", "Django", "SQL", "MySQL", "REST API", "Git"],
        "practice_projects": [
            "Build a JWT-authenticated REST API with Flask & MySQL",
            "Develop a Multi-tenant Job Portal Backend with Django ORM",
        ],
    },
    {
        "role": "Data Scientist / ML Engineer",
        "core_skills": ["Python", "Machine Learning", "Pandas", "NumPy", "Scikit-learn", "SQL", "NLP", "Statistics"],
        "practice_projects": [
            "Resume Screening & Skill Extraction Pipeline with TF-IDF and NLP",
            "Customer Churn Prediction Dashboard with Scikit-learn & Chart.js",
        ],
    },
    {
        "role": "Full-Stack Web Developer",
        "core_skills": ["JavaScript", "HTML5", "CSS3", "Bootstrap", "React", "Python", "SQL", "Git"],
        "practice_projects": [
            "Responsive Career Tracker Web App with REST API & Chart.js",
            "E-Commerce Storefront with Role-Based Admin Dashboard",
        ],
    },
    {
        "role": "Data & Business Intelligence Analyst",
        "core_skills": ["SQL", "MySQL", "Python", "Pandas", "Microsoft Excel", "Power BI", "Statistics", "Data Analysis"],
        "practice_projects": [
            "Public Sector & Tech Hiring Trends Analytics Dashboard in Power BI",
            "Automated Sales & KPI Reporting Pipeline using Python & SQL",
        ],
    },
    {
        "role": "Cloud & DevOps Associate",
        "core_skills": ["Linux", "Docker", "Kubernetes", "AWS", "Git", "Python", "Computer Networks"],
        "practice_projects": [
            "Containerize a Flask + MySQL Application with Docker Compose",
            "Automated CI/CD Testing & Deployment Pipeline on Linux",
        ],
    },
    {
        "role": "Government IT & Technical Officer Aspirant",
        "core_skills": ["Python", "Java", "SQL", "Computer Networks", "Operating Systems", "Cybersecurity", "Quantitative Aptitude"],
        "practice_projects": [
            "Practice Previous-Year Technical Officer & NIC CS Fundamentals Mock Tests",
            "Build a Secure Role-Based Document Verification Portal",
        ],
    },
]


def _local_rule_based_recommendations(user, top_matches: list[dict], missing_skills_freq: list[tuple[str, int]]) -> dict:
    profile = user.profile
    user_skills = {
        us.skill.name
        for us in user.user_skills
        if us.skill and us.is_verified and getattr(us, "verification_status", "Verified") == "Verified"
    }
    user_skills_lower = {s.lower() for s in user_skills}

    # Rank career tracks by skill overlap
    suggested_roles = []
    for track in CAREER_TRACKS:
        core = track["core_skills"]
        matched = [s for s in core if s.lower() in user_skills_lower]
        missing = [s for s in core if s.lower() not in user_skills_lower]
        readiness = round((len(matched) / len(core)) * 100.0, 1)
        suggested_roles.append({
            "role": track["role"],
            "readiness_pct": readiness,
            "matched_skills": matched,
            "skills_to_learn": missing,
            "practice_projects": track["practice_projects"],
        })
    suggested_roles.sort(key=lambda x: x["readiness_pct"], reverse=True)

    # Identify programming languages vs technical skills to learn
    all_db_skills = {s.name: s for s in Skill.query.filter_by(is_active=True).all()}
    priority_missing = [sk for sk, _ in missing_skills_freq]
    if not priority_missing and suggested_roles:
        priority_missing = suggested_roles[0]["skills_to_learn"]

    langs_to_learn = []
    tech_to_improve = []
    for sk in priority_missing:
        obj = all_db_skills.get(sk)
        if obj and obj.category == "Programming Language":
            langs_to_learn.append(sk)
        else:
            tech_to_improve.append(sk)

    if not langs_to_learn:
        for default_lang in ["Python", "SQL", "JavaScript"]:
            if default_lang.lower() not in user_skills_lower:
                langs_to_learn.append(default_lang)

    # Gather learning resources from database
    recommended_resources = []
    for sk_name in (langs_to_learn + tech_to_improve)[:6]:
        sk_obj = all_db_skills.get(sk_name)
        if sk_obj:
            for res in LearningResource.query.filter_by(skill_id=sk_obj.id).limit(2).all():
                recommended_resources.append({
                    "skill": sk_name,
                    "title": res.title,
                    "provider": res.provider,
                    "type": res.resource_type,
                    "url": res.url,
                    "hours": res.estimated_hours,
                })

    practice_projects = []
    for track in suggested_roles[:2]:
        practice_projects.extend(track["practice_projects"])

    roadmap_phases = [
        {
            "phase": "Weeks 1–3: Foundation & Core Languages",
            "focus": langs_to_learn[:2] or ["Core Programming & SQL"],
            "action": "Strengthen syntax, data structures, and database querying through daily coding exercises.",
        },
        {
            "phase": "Weeks 4–6: High-Demand Frameworks & Technical Stack",
            "focus": tech_to_improve[:3] or ["REST API", "Git", "Framework Mastery"],
            "action": "Bridge top missing job skills identified across your target private and government roles.",
        },
        {
            "phase": "Weeks 7–8: Portfolio Projects & Assessment Readiness",
            "focus": [suggested_roles[0]["role"]] if suggested_roles else ["Portfolio & Mock Interviews"],
            "action": "Complete 2 end-to-end projects, update your verified profile, and re-run job matching.",
        },
    ]

    qual = profile.highest_qualification if profile and profile.highest_qualification else "your degree"
    interests = profile.career_interests if profile and profile.career_interests else "Software & Analytics"
    summary_text = (
        f"Based on your qualification ({qual}), {len(user_skills)} verified skills, "
        f"{len(user.projects)} projects, and career interest in {interests}, "
        f"your strongest target track is '{suggested_roles[0]['role']}' "
        f"({suggested_roles[0]['readiness_pct']}% core readiness)."
    )

    return {
        "engine": "Local Rule-Based AI Recommender",
        "summary": summary_text,
        "suggested_roles": suggested_roles[:4],
        "languages_to_learn": langs_to_learn[:4],
        "technical_skills_to_improve": tech_to_improve[:6],
        "recommended_resources": recommended_resources,
        "practice_projects": practice_projects[:4],
        "roadmap": roadmap_phases,
    }


def generate_career_recommendations(user, top_matches: list[dict], missing_skills_freq: list[tuple[str, int]]) -> dict:
    """
    Generate personalized career roadmap using optional Gemini API on server side,
    with seamless fallback to the local rule-based recommender.
    """
    base_plan = _local_rule_based_recommendations(user, top_matches, missing_skills_freq)

    api_key = current_app.config.get("GEMINI_API_KEY", "")
    if not api_key:
        return base_plan

    try:
        import google.generativeai as genai

        genai.configure(api_key=api_key)
        model = genai.GenerativeModel("gemini-1.5-flash")

        profile = user.profile
        prompt_payload = {
            "qualification": profile.highest_qualification if profile else None,
            "experience_years": profile.total_experience_years if profile else 0,
            "career_interests": profile.career_interests if profile else None,
            "verified_skills": user.get_verified_skill_names(),
            "projects": [p.title for p in user.projects[:5]],
            "top_missing_skills": [sk for sk, _ in missing_skills_freq[:6]],
            "top_matched_roles": [m["title"] for m in top_matches[:3]],
        }
        prompt = (
            "You are a career guidance counselor for a CS graduate. Based strictly on this verified JSON profile, "
            "write a concise 3-sentence personalized career recommendation summary and 3 actionable next-step tips. "
            "Do not invent credentials the user does not have.\n"
            f"{json.dumps(prompt_payload)}"
        )
        response = model.generate_content(prompt)
        if response and getattr(response, "text", None):
            base_plan["engine"] = "Gemini AI + Rule-Based Hybrid"
            base_plan["ai_narrative"] = response.text.strip()
    except Exception:
        # Gracefully retain local rule-based output if API call fails or quota is unavailable
        pass

    return base_plan
