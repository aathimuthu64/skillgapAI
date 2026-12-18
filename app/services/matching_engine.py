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
    "m.phil": 5,
    "mphil": 5,
    "ph.d": 6,
    "phd": 6,
    "doctorate": 6,
}

STOPWORDS = {
    "and", "the", "for", "with", "that", "this", "from", "will", "have", "your",
    "you", "are", "into", "using", "work", "experience", "required", "skills",
    "knowledge", "good", "strong", "ability", "years", "year", "role", "job",
    "team", "development", "build", "building", "design", "data", "system",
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
    considering academic level (10th < 12th/Diploma < UG < PG < M.Phil < PhD)
    and stream/domain constraints.
    """
    if not required_qual or ("any" in required_qual.lower() and infer_qualification_rank(required_qual) == 0):
        if user_qual:
            return True, f"Your qualification ({user_qual}) meets the open requirement ({required_qual or 'Any'})."
        return False, "Qualification missing from your profile; please update your profile."

    if not user_qual:
        return False, f"Required qualification is '{required_qual}', but your profile has no qualification listed."

    user_rank = infer_qualification_rank(user_qual)
    req_rank = infer_qualification_rank(required_qual)

    u_low = user_qual.lower()
    r_low = required_qual.lower()

    if u_low in r_low or r_low in u_low:
        return True, f"Matched required qualification: {user_qual} matches {required_qual}."

    if req_rank > 0 and user_rank < req_rank:
        return False, f"Qualification level mismatch: Job requires '{required_qual}', whereas your profile lists '{user_qual}'."

    is_open_stream = (
        req_rank in (1, 2) and not any(k in r_low for k in ["iti", "diploma", "engineering", "science stream"])
    ) or any(k in r_low for k in ["any bachelor", "any degree", "any graduate", "bachelor’s degree", "bachelor's degree", "any postgraduate", "any master"])

    if is_open_stream and user_rank >= req_rank:
        return True, f"Your qualification ({user_qual}) satisfies the open-stream minimum requirement ({required_qual})."

    req_domains = _extract_domains(required_qual)
    user_domains = _extract_domains(user_qual)

    if req_domains:
        if user_domains & req_domains and user_rank >= req_rank:
            return True, f"Your qualification ({user_qual}) matches the stream and level required ({required_qual})."
        if "iti" in req_domains and "iti" not in user_domains and "engineering" not in user_domains:
            return False, f"Technical trade mismatch: '{required_qual}' requires ITI/Diploma trade qualification."
        if ({"cs_it", "engineering"} & req_domains) and not ({"cs_it", "engineering"} & user_domains) and req_rank >= 3:
            return False, f"Stream mismatch: '{required_qual}' specifies technical/CS/IT discipline, whereas your profile lists '{user_qual}'."
        if "science" in req_domains and not ({"science", "cs_it", "engineering"} & user_domains) and req_rank >= 3:
            return False, f"Subject mismatch: '{required_qual}' requires a Science/Technical discipline, whereas your profile lists '{user_qual}'."
        if "commerce" in req_domains and "commerce" not in user_domains and req_rank >= 3:
            return False, f"Stream mismatch: '{required_qual}' specifies Commerce/Management discipline, whereas your profile lists '{user_qual}'."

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


def _extract_jd_keywords(job_text: str) -> list[str]:
    tokens = re.findall(r"[a-zA-Z][a-zA-Z0-9+#.\-]{2,}", (job_text or "").lower())
    seen = []
    for tok in tokens:
        t = tok.strip(".-")
        if len(t) >= 3 and t not in STOPWORDS and t not in seen:
            seen.append(t)
    return seen[:20]


def evaluate_private_job_match(
    user,
    job,
    weights: Optional[dict] = None,
    extra_skills: Optional[Iterable[str]] = None,
) -> dict:
    """
    Private Job Analysis Engine (strictly separate from Government Eligibility).
    Evaluates the candidate profile in the exact 7-factor sequence:
      1. Educational Qualification
      2. Technical Skills
      3. Programming Languages
      4. Work Experience
      5. Projects
      6. Certifications
      7. Job Description Keywords
    """
    default_w = {
        "education": 20,
        "technical_skills": 25,
        "programming_languages": 25,
        "work_experience": 10,
        "projects": 10,
        "certifications": 5,
        "job_keywords": 5,
    }
    if weights and "work_experience" in weights:
        w = {**default_w, **weights}
    elif weights and "projects_experience" in weights:
        pe = float(weights.get("projects_experience", 15))
        w = {
            "education": float(weights.get("education", 25)) - 5 if weights.get("education", 25) >= 25 else float(weights.get("education", 20)),
            "technical_skills": float(weights.get("technical_skills", 25)),
            "programming_languages": float(weights.get("programming_languages", 30)) - 5 if weights.get("programming_languages", 30) >= 30 else float(weights.get("programming_languages", 25)),
            "work_experience": round(pe * 0.6, 1),
            "projects": round(pe * 0.4, 1),
            "certifications": float(weights.get("certifications", 5)),
            "job_keywords": 5.0,
        }
        # Normalize cleanly if sum != 100
        tot = sum(w.values())
        if tot and abs(tot - 100.0) > 0.1:
            w = {k: round((v / tot) * 100.0, 2) for k, v in w.items()}
    else:
        w = default_w

    profile = user.profile
    user_qual = profile.highest_qualification if profile else None
    user_exp = float(profile.total_experience_years or 0.0) if profile else 0.0

    # Combine verified user skills + optional What-If skills
    verified_skill_objs = [
        us.skill
        for us in user.user_skills
        if us.skill and us.is_verified and getattr(us, "verification_status", "Verified") == "Verified"
    ]
    user_skill_names = {s.name for s in verified_skill_objs}
    if extra_skills:
        user_skill_names.update(s.strip() for s in extra_skills if s and s.strip())
    user_skill_lower = {s.lower(): s for s in user_skill_names}

    # Factor 1: Educational Qualification
    completed_edu_strs = []
    if getattr(user, "educations", None):
        for edu in user.educations:
            if (edu.status or "Completed").lower() != "pursuing":
                completed_edu_strs.append(f"{edu.degree} {edu.specialization or ''}".strip())
    if not completed_edu_strs and user_qual:
        completed_edu_strs = [user_qual]

    qual_ok = False
    qual_reason = "Qualification missing from profile."
    for q_str in completed_edu_strs:
        ok, msg = check_qualification_match(q_str, job.required_qualification)
        if ok:
            qual_ok = True
            qual_reason = msg
            break
        qual_reason = msg
    edu_score = round(float(w["education"]), 2) if qual_ok else 0.0

    # Factor 2: Technical Skills
    req_langs = [x.strip() for x in (job.required_languages or "").split(",") if x.strip()]
    for link in job.required_skill_links:
        if link.skill and link.skill.category == "Programming Language" and link.skill.name not in req_langs:
            req_langs.append(link.skill.name)

    all_job_skills = [link.skill.name for link in job.required_skill_links if link.skill]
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
    tech_score = (
        round((len(matched_tech) / len(tech_only_skills)) * w["technical_skills"], 2)
        if tech_only_skills
        else float(w["technical_skills"])
    )

    # Factor 3: Programming Languages
    matched_langs = [lang for lang in req_langs if lang.lower() in user_skill_lower]
    missing_langs = [lang for lang in req_langs if lang.lower() not in user_skill_lower]
    lang_score = (
        round((len(matched_langs) / len(req_langs)) * w["programming_languages"], 2)
        if req_langs
        else float(w["programming_languages"])
    )

    matched_all = [sk for sk in combined_req_skills if sk.lower() in user_skill_lower]
    missing_all = [sk for sk in combined_req_skills if sk.lower() not in user_skill_lower]

    # Factor 4: Work Experience
    req_exp = float(job.required_experience_years or 0.0)
    exp_ok = user_exp >= req_exp
    if req_exp > 0:
        exp_ratio = min(1.0, user_exp / req_exp)
        exp_reason = f"Experience {user_exp} yrs meets minimum {req_exp} yrs." if exp_ok else f"Experience gap: {user_exp} yrs vs required {req_exp} yrs."
    else:
        exp_ratio = 1.0 if user_exp > 0 else 0.75
        exp_reason = f"Entry-level role (0 yrs required); you have {user_exp} yrs experience."
    exp_score = round(exp_ratio * w["work_experience"], 2)

    # Factor 5: Projects
    proj_count = len(user.projects)
    proj_ratio = min(1.0, proj_count / 2.0)
    proj_score = round(proj_ratio * w["projects"], 2)

    # Factor 6: Certifications
    cert_count = len(user.certifications)
    cert_score = round(min(1.0, cert_count / 2.0) * w["certifications"], 2)

    # Factor 7: Job Description Keywords + TF-IDF Cosine Similarity
    candidate_corpus = " ".join(
        list(user_skill_names)
        + [user_qual or "", profile.specialization if profile and profile.specialization else "", profile.summary if profile and profile.summary else ""]
        + [p.title + " " + (p.technologies or "") + " " + (p.description or "") for p in user.projects]
        + [c.title for c in user.certifications]
        + [e.role_title + " " + (e.description or "") for e in user.experiences]
    )
    job_corpus = " ".join(
        [job.title, job.description or "", job.required_qualification or "", job.required_languages or ""]
        + combined_req_skills
    )
    tfidf_similarity = compute_tfidf_similarity(candidate_corpus, job_corpus)
    jd_keywords = _extract_jd_keywords(f"{job.title} {job.description or ''}")
    cand_low = candidate_corpus.lower()
    matched_keywords = [kw for kw in jd_keywords if kw in cand_low]
    missing_keywords = [kw for kw in jd_keywords if kw not in cand_low]
    kw_ratio = (len(matched_keywords) / len(jd_keywords)) if jd_keywords else 0.5
    tfidf_ratio = min(1.0, tfidf_similarity / 50.0)
    keyword_score = round(((0.6 * kw_ratio) + (0.4 * tfidf_ratio)) * w["job_keywords"], 2)

    mandatory_qualified = qual_ok and exp_ok
    raw_total = round(edu_score + tech_score + lang_score + exp_score + proj_score + cert_score + keyword_score, 2)

    # Hard requirement guard
    final_score = raw_total if mandatory_qualified else min(raw_total, 55.0)
    if not mandatory_qualified:
        match_category = "Low Match"
        suitability = "Unsuitable"
    elif final_score >= 80:
        match_category = "Strong Match"
        suitability = "Suitable"
    elif final_score >= 60:
        match_category = "Partial Match"
        suitability = "Partially Suitable"
    else:
        match_category = "Low Match"
        suitability = "Unsuitable"

    ordered_factors = [
        {
            "step": 1,
            "name": "Educational Qualification",
            "score": edu_score,
            "max": w["education"],
            "status": "Matched" if qual_ok else "Failed",
            "details": qual_reason,
        },
        {
            "step": 2,
            "name": "Technical Skills",
            "score": tech_score,
            "max": w["technical_skills"],
            "status": "Matched" if not missing_tech else ("Partial" if matched_tech else "Missing"),
            "details": f"Matched: {', '.join(matched_tech) or 'None'}; Missing: {', '.join(missing_tech) or 'None'}",
        },
        {
            "step": 3,
            "name": "Programming Languages",
            "score": lang_score,
            "max": w["programming_languages"],
            "status": "Matched" if not missing_langs else ("Partial" if matched_langs else "Missing"),
            "details": f"Matched: {', '.join(matched_langs) or 'None'}; Missing: {', '.join(missing_langs) or 'None'}",
        },
        {
            "step": 4,
            "name": "Work Experience",
            "score": exp_score,
            "max": w["work_experience"],
            "status": "Matched" if exp_ok else "Gap",
            "details": exp_reason,
        },
        {
            "step": 5,
            "name": "Projects",
            "score": proj_score,
            "max": w["projects"],
            "status": "Strong" if proj_count >= 2 else ("Basic" if proj_count == 1 else "Missing"),
            "details": f"{proj_count} project(s) listed in profile.",
        },
        {
            "step": 6,
            "name": "Certifications",
            "score": cert_score,
            "max": w["certifications"],
            "status": "Strong" if cert_count >= 2 else ("Basic" if cert_count == 1 else "None"),
            "details": f"{cert_count} certification(s) listed in profile.",
        },
        {
            "step": 7,
            "name": "Job Description Keywords",
            "score": keyword_score,
            "max": w["job_keywords"],
            "status": "High Overlap" if tfidf_similarity >= 30 else "Moderate/Low",
            "details": f"Matched {len(matched_keywords)}/{len(jd_keywords)} JD keywords (TF-IDF: {tfidf_similarity}%).",
        },
    ]

    reasons = [qual_reason, exp_reason]
    if missing_all:
        reasons.append(f"Missing skills: {', '.join(missing_all)}.")
    else:
        reasons.append("All listed skills matched.")
    if not mandatory_qualified:
        reasons.append("Mandatory qualification or minimum experience condition was not met (score capped at 55%).")

    recommendations = []
    if not qual_ok:
        recommendations.append(f"Verify qualification against '{job.required_qualification}'.")
    if not exp_ok:
        recommendations.append(f"Gain {round(req_exp - user_exp, 1)} more year(s) of experience or relevant internships.")
    if missing_all:
        recommendations.append(f"Learn missing skills: {', '.join(missing_all[:4])}.")
    if proj_count < 2:
        recommendations.append("Build at least 2 projects demonstrating the role's core stack.")

    return {
        "job_id": job.id,
        "match_score": final_score,
        "raw_weighted_score": raw_total,
        "tfidf_similarity": tfidf_similarity,
        "match_category": match_category,
        "suitability": suitability,
        "mandatory_qualified": mandatory_qualified,
        "qual_matched": qual_ok,
        "exp_matched": exp_ok,
        "qual_reason": qual_reason,
        "exp_reason": exp_reason,
        "matched_skills": matched_all,
        "missing_skills": missing_all,
        "required_skills": combined_req_skills,
        "matched_keywords": matched_keywords[:8],
        "missing_keywords": missing_keywords[:8],
        "ordered_factors": ordered_factors,
        "breakdown": {
            "education": {"score": edu_score, "max": w["education"]},
            "technical_skills": {"score": tech_score, "max": w["technical_skills"]},
            "programming_languages": {"score": lang_score, "max": w["programming_languages"]},
            "work_experience": {"score": exp_score, "max": w["work_experience"]},
            "projects": {"score": proj_score, "max": w["projects"]},
            "projects_experience": {"score": round(exp_score + proj_score, 2), "max": round(w["work_experience"] + w["projects"], 2)},
            "certifications": {"score": cert_score, "max": w["certifications"]},
            "job_keywords": {"score": keyword_score, "max": w["job_keywords"]},
        },
        "reason": " ".join(reasons),
        "recommendations": recommendations,
    }
