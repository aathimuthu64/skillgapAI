import re
from typing import Iterable, Optional
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

QUALIFICATION_RANKS = {
    "10th": 1,
    "sslc": 1,
    "matriculation": 1,
    "12th": 2,
    "hsc": 2,
    "10+2": 2,
    "higher secondary": 2,
    "iti": 2,
    "diploma": 2,
    "b.sc": 3,
    "bsc": 3,
    "bca": 3,
    "bba": 3,
    "b.tech": 3,
    "btech": 3,
    "b.e": 3,
    "be": 3,
    "b.com": 3,
    "bcom": 3,
    "b.a": 3,
    "ba": 3,
    "bachelor": 3,
    "graduate": 3,
    "any degree": 3,
    "any bachelor": 3,
    "m.sc": 4,
    "msc": 4,
    "mca": 4,
    "m.tech": 4,
    "mtech": 4,
    "m.e": 4,
    "mba": 4,
    "m.com": 4,
    "mcom": 4,
    "m.a": 4,
    "ma": 4,
    "master": 4,
    "postgraduate": 4,
    "ph.d": 5,
    "phd": 5,
    "doctorate": 5,
}


def infer_qualification_rank(text: Optional[str]) -> int:
    if not text:
        return 0
    lower = text.lower()
    best = 0
    for key, rank in QUALIFICATION_RANKS.items():
        if re.search(rf"(?<![a-z0-9]){re.escape(key)}(?![a-z0-9])", lower):
            best = max(best, rank)
    return best


def _extract_domains(text: str) -> set[str]:
    lower = (text or "").lower()
    domains = set()
    if any(k in lower for k in ["computer science", "cs", "mca", "bca", "it", "information technology", "software", "dsai", "data science"]):
        domains.add("cs_it")
    if any(k in lower for k in ["b.tech", "btech", "b.e", "m.tech", "mtech", "engineering", "diploma in"]):
        domains.add("engineering")
    if any(k in lower for k in ["iti", "ncvt", "scvt"]):
        domains.add("iti")
    if any(k in lower for k in ["commerce", "b.com", "bcom", "m.com", "mcom", "bba", "mba", "finance", "accounting"]):
        domains.add("commerce")
    if any(k in lower for k in ["b.a", "m.a", "arts", "history", "english", "tamil"]):
        domains.add("arts")
    if any(k in lower for k in ["physics", "chemistry", "mathematics", "math", "statistics", "b.sc", "m.sc"]):
        domains.add("science")
    return domains


def check_qualification_match(user_qual: Optional[str], required_qual: Optional[str]) -> tuple[bool, str]:
    """
    Compare candidate qualification against job's required qualification
    considering both academic level (10th < 12th/Diploma < Bachelor < Master < PhD)
    and stream/domain constraints (e.g., CS/IT/Engineering vs Any Graduate).
    Returns (is_matched, explanation).
    """
    if not required_qual or "any" in required_qual.lower() and infer_qualification_rank(required_qual) == 0:
        if user_qual:
            return True, f"Your qualification ({user_qual}) meets the open requirement ({required_qual or 'Any'})."
        return False, "Qualification missing from your profile; please update your profile."

    if not user_qual:
        return False, f"Required qualification is '{required_qual}', but your profile has no qualification listed."

    user_rank = infer_qualification_rank(user_qual)
    req_rank = infer_qualification_rank(required_qual)

    u_low = user_qual.lower()
    r_low = required_qual.lower()

    # Direct substring match
    if u_low in r_low or r_low in u_low:
        return True, f"Matched required qualification: {user_qual} matches {required_qual}."

    # Level check: user cannot qualify for Bachelor post with 10th/12th
    if req_rank > 0 and user_rank < req_rank:
        return False, f"Qualification level mismatch: Job requires '{required_qual}', whereas your profile lists '{user_qual}'."

    # General open-stream requirements (10th, 12th, Any Bachelor's Degree / Any Graduate)
    is_open_stream = (
        req_rank in (1, 2) and not any(k in r_low for k in ["iti", "diploma", "engineering", "science stream"])
    ) or any(k in r_low for k in ["any bachelor", "any degree", "any graduate", "bachelor’s degree", "bachelor's degree"])

    if is_open_stream and user_rank >= req_rank:
        return True, f"Your qualification ({user_qual}) satisfies the open-stream minimum requirement ({required_qual})."

    # Domain-restricted checks (e.g., Engineering, ITI, CS/IT)
    req_domains = _extract_domains(required_qual)
    user_domains = _extract_domains(user_qual)

    # If job explicitly requires CS/IT or Engineering or ITI, check overlap
    if req_domains:
        # Allow B.Sc CS / BCA / MCA / M.Sc CS to match cs_it; B.E/B.Tech CS matches both cs_it and engineering
        if user_domains & req_domains:
            if user_rank >= req_rank:
                return True, f"Your qualification ({user_qual}) matches the stream and level required ({required_qual})."
        # Special case: 10th/12th + ITI posts when user only holds general 10th/12th without ITI/Diploma
        if "iti" in req_domains and "iti" not in user_domains and "engineering" not in user_domains:
            return False, f"Technical trade mismatch: '{required_qual}' requires ITI/Diploma trade qualification."
        # Special case: Engineering/CS post vs non-technical Arts/Commerce degree
        if ({"cs_it", "engineering"} & req_domains) and not ({"cs_it", "engineering"} & user_domains) and req_rank >= 3:
            return False, f"Stream mismatch: '{required_qual}' specifies technical/CS/IT discipline, whereas your profile lists '{user_qual}'."

    if req_rank > 0 and user_rank >= req_rank:
        return True, f"Your qualification ({user_qual}) meets or exceeds the required level ({required_qual})."

    return False, f"Qualification mismatch: Job requires '{required_qual}', whereas your profile lists '{user_qual}'."


def compute_tfidf_similarity(candidate_text: str, job_text: str) -> float:
    """Compute TF-IDF cosine similarity percentage (0-100) between resume/profile text and job text."""
    if not candidate_text.strip() or not job_text.strip():
        return 0.0
    try:
        vectorizer = TfidfVectorizer(stop_words="english")
        tfidf = vectorizer.fit_transform([candidate_text, job_text])
        sim = cosine_similarity(tfidf[0:1], tfidf[1:2])[0][0]
        return round(float(sim) * 100.0, 2)
    except Exception:
        return 0.0


def evaluate_private_job_match(
    user,
    job,
    weights: Optional[dict] = None,
    extra_skills: Optional[Iterable[str]] = None,
) -> dict:
    """
    Evaluate private-sector job match with configurable weighted scoring
    and mandatory requirement enforcement.
    """
    w = weights or {
        "education": 25,
        "programming_languages": 30,
        "technical_skills": 25,
        "projects_experience": 15,
        "certifications": 5,
    }

    profile = user.profile
    user_qual = profile.highest_qualification if profile else None
    user_exp = float(profile.total_experience_years or 0.0) if profile else 0.0

    # Combine verified user skills with optional simulated What-If skills
    verified_skill_objs = [
        us.skill
        for us in user.user_skills
        if us.skill and us.is_verified and getattr(us, "verification_status", "Verified") == "Verified"
    ]
    user_skill_names = {s.name for s in verified_skill_objs}
    if extra_skills:
        user_skill_names.update(s.strip() for s in extra_skills if s and s.strip())
    user_skill_lower = {s.lower(): s for s in user_skill_names}

    # 1. Mandatory qualification & experience hard check
    qual_ok, qual_reason = check_qualification_match(user_qual, job.required_qualification)
    req_exp = float(job.required_experience_years or 0.0)
    exp_ok = user_exp >= req_exp
    if exp_ok:
        exp_reason = f"Experience {user_exp} yrs meets minimum {req_exp} yrs."
    else:
        exp_reason = f"Experience gap: {user_exp} yrs vs required {req_exp} yrs."

    mandatory_qualified = qual_ok and exp_ok
    edu_score = float(w["education"]) if qual_ok else 0.0

    # 2. Programming languages score (30%)
    req_langs = [x.strip() for x in (job.required_languages or "").split(",") if x.strip()]
    # Also include skills tagged as Programming Language in job_required_skills
    for link in job.required_skill_links:
        if link.skill and link.skill.category == "Programming Language" and link.skill.name not in req_langs:
            req_langs.append(link.skill.name)

    matched_langs = [lang for lang in req_langs if lang.lower() in user_skill_lower]
    missing_langs = [lang for lang in req_langs if lang.lower() not in user_skill_lower]
    if req_langs:
        lang_score = round((len(matched_langs) / len(req_langs)) * w["programming_languages"], 2)
    else:
        lang_score = float(w["programming_languages"])

    # 3. Technical skills score (25%)
    all_job_skills = [link.skill.name for link in job.required_skill_links if link.skill]
    # Ensure required languages are also represented in overall skill comparison
    combined_req_skills = list(dict.fromkeys(all_job_skills + req_langs))
    tech_only_skills = [
        link.skill.name
        for link in job.required_skill_links
        if link.skill and link.skill.category != "Programming Language"
    ]
    if not tech_only_skills:
        tech_only_skills = combined_req_skills

    matched_tech = [sk for sk in tech_only_skills if sk.lower() in user_skill_lower]
    missing_tech = [sk for sk in tech_only_skills if sk.lower() not in user_skill_lower]
    if tech_only_skills:
        tech_score = round((len(matched_tech) / len(tech_only_skills)) * w["technical_skills"], 2)
    else:
        tech_score = float(w["technical_skills"])

    matched_all = [sk for sk in combined_req_skills if sk.lower() in user_skill_lower]
    missing_all = [sk for sk in combined_req_skills if sk.lower() not in user_skill_lower]

    # 4. Projects & Experience score (15%)
    proj_count = len(user.projects)
    if req_exp > 0:
        exp_ratio = min(1.0, user_exp / req_exp)
    else:
        exp_ratio = 1.0 if user_exp > 0 else 0.65
    proj_ratio = min(1.0, proj_count / 2.0)  # 2+ relevant projects gives full project credit
    proj_exp_score = round(((0.6 * exp_ratio) + (0.4 * proj_ratio)) * w["projects_experience"], 2)

    # 5. Certifications score (5%)
    cert_count = len(user.certifications)
    cert_score = round(min(1.0, cert_count / 2.0) * w["certifications"], 2)

    raw_total = round(edu_score + lang_score + tech_score + proj_exp_score + cert_score, 2)

    # Hard requirement enforcement: failed mandatory requirement must NOT produce Strong/Partial override
    final_score = raw_total
    if not mandatory_qualified:
        final_score = min(raw_total, 55.0)

    if not mandatory_qualified:
        match_category = "Low Match"
    elif final_score >= 80:
        match_category = "Strong Match"
    elif final_score >= 60:
        match_category = "Partial Match"
    else:
        match_category = "Low Match"

    # Auxiliary TF-IDF Cosine Similarity
    candidate_corpus = " ".join(
        list(user_skill_names)
        + [user_qual or "", profile.specialization if profile and profile.specialization else ""]
        + [p.title + " " + (p.technologies or "") for p in user.projects]
        + [c.title for c in user.certifications]
    )
    job_corpus = " ".join(
        [job.title, job.description or "", job.required_qualification or "", job.required_languages or ""]
        + combined_req_skills
    )
    tfidf_similarity = compute_tfidf_similarity(candidate_corpus, job_corpus)

    reasons = [qual_reason, exp_reason]
    if missing_all:
        reasons.append(f"Missing skills to bridge: {', '.join(missing_all)}.")
    else:
        reasons.append("All listed job skills are present in your profile.")
    if not mandatory_qualified:
        reasons.append(
            "Hard requirement not satisfied: score capped below 60% because mandatory qualification or experience check failed."
        )

    recommendations = []
    if not qual_ok:
        recommendations.append(f"Verify your academic qualification against '{job.required_qualification}'.")
    if not exp_ok:
        recommendations.append(f"Gain at least {round(req_exp - user_exp, 1)} more years of relevant experience/internships.")
    if missing_all:
        recommendations.append(f"Prioritize learning: {', '.join(missing_all[:4])}.")
    if proj_count < 2:
        recommendations.append("Add at least 2 portfolio projects demonstrating these job skills.")

    return {
        "job_id": job.id,
        "match_score": final_score,
        "raw_weighted_score": raw_total,
        "tfidf_similarity": tfidf_similarity,
        "match_category": match_category,
        "mandatory_qualified": mandatory_qualified,
        "qual_matched": qual_ok,
        "exp_matched": exp_ok,
        "qual_reason": qual_reason,
        "exp_reason": exp_reason,
        "matched_skills": matched_all,
        "missing_skills": missing_all,
        "required_skills": combined_req_skills,
        "breakdown": {
            "education": {"score": edu_score, "max": w["education"]},
            "programming_languages": {"score": lang_score, "max": w["programming_languages"]},
            "technical_skills": {"score": tech_score, "max": w["technical_skills"]},
            "projects_experience": {"score": proj_exp_score, "max": w["projects_experience"]},
            "certifications": {"score": cert_score, "max": w["certifications"]},
        },
        "reason": " ".join(reasons),
        "recommendations": recommendations,
    }
