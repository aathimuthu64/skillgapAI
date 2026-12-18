import re
from calendar import monthrange
from datetime import date

ALL_ELIGIBILITY_STATUSES = (
    "Eligible",
    "Potentially Eligible",
    "Not Eligible",
    "Needs More Information",
    "Manual Verification Required",
)

QUALIFICATION_TYPES = (
    "Any 10th Pass",
    "Any 12th Pass",
    "Any Diploma",
    "Specific Diploma",
    "Any Undergraduate Degree",
    "Specific Undergraduate Degree",
    "Any Postgraduate Degree",
    "Specific Postgraduate Degree",
    "PhD",
    "ITI / Professional / Technical Qualifications",
    "Equivalent Qualifications",
)

OPEN_UG_PHRASES = (
    "any degree",
    "any bachelor",
    "any undergraduate",
    "any graduate",
    "graduate in any",
    "graduation in any",
    "bachelor's degree in any",
    "bachelor degree in any",
    "degree from a recognized university",
)

OPEN_PG_PHRASES = (
    "any pg",
    "any post graduate",
    "any postgraduate",
    "any post-graduate",
    "any master",
    "master's degree in any",
    "master degree in any",
    "postgraduate degree in any",
    "post graduate degree in any",
    "pg degree in any",
    "post graduation in any",
)

# Full Academic Hierarchy (10th < 12th < UG < PG < M.Phil < PhD)
# Note: Diploma / ITI are handled as an independent vocational/technical branch!
GOV_QUAL_RANKS = {
    "10th": 1,
    "sslc": 1,
    "matriculation": 1,
    "12th": 2,
    "hsc": 2,
    "10+2": 2,
    "higher secondary": 2,
    "b.sc": 3,
    "bsc": 3,
    "b.a": 3,
    "ba": 3,
    "b.com": 3,
    "bcom": 3,
    "bca": 3,
    "bba": 3,
    "b.tech": 3,
    "btech": 3,
    "b.e": 3,
    "be": 3,
    "b.ed": 3,
    "bed": 3,
    "llb": 3,
    "mbbs": 3,
    "b.pharm": 3,
    "bachelor": 3,
    "undergraduate": 3,
    "graduate": 3,
    "any degree": 3,
    "any bachelor": 3,
    "any undergraduate": 3,
    "m.sc": 4,
    "msc": 4,
    "m.a": 4,
    "ma": 4,
    "m.com": 4,
    "mcom": 4,
    "mca": 4,
    "mba": 4,
    "m.tech": 4,
    "mtech": 4,
    "m.e": 4,
    "m.ed": 4,
    "llm": 4,
    "master": 4,
    "postgraduate": 4,
    "post graduate": 4,
    "post-graduate": 4,
    "any pg": 4,
    "m.phil": 5,
    "mphil": 5,
    "ph.d": 6,
    "phd": 6,
    "doctorate": 6,
}

SUBJECT_KEYWORDS = {
    "computer science": "cs_it",
    "computer applications": "cs_it",
    "cs": "cs_it",
    "mca": "cs_it",
    "bca": "cs_it",
    "information technology": "cs_it",
    "it": "cs_it",
    "data science": "cs_it",
    "dsai": "cs_it",
    "artificial intelligence": "cs_it",
    "electronics": "ece_eee",
    "electrical": "ece_eee",
    "mechanical": "mechanical",
    "civil": "civil",
    "mathematics": "mathematics",
    "math": "mathematics",
    "statistics": "statistics",
    "physics": "physics",
    "chemistry": "chemistry",
    "commerce": "commerce",
    "b.com": "commerce",
    "m.com": "commerce",
    "accounting": "commerce",
    "finance": "commerce",
    "mba": "management",
    "bba": "management",
    "english": "english",
    "history": "history",
    "tamil": "tamil",
    "law": "law",
    "llb": "law",
    "education": "education",
    "b.ed": "education",
    "nursing": "medical",
    "mbbs": "medical",
    "pharmacy": "medical",
    "engineering": "engineering",
    "b.tech": "engineering",
    "b.e": "engineering",
    "m.tech": "engineering",
}


def calculate_age_on_date(dob: date, cutoff_date: date) -> tuple[int, int, int]:
    """Compute exact (years, months, days) age of candidate on cutoff_date."""
    years = cutoff_date.year - dob.year
    months = cutoff_date.month - dob.month
    days = cutoff_date.day - dob.day
    if days < 0:
        months -= 1
        prev_month = cutoff_date.month - 1 or 12
        prev_year = cutoff_date.year if cutoff_date.month > 1 else cutoff_date.year - 1
        days += monthrange(prev_year, prev_month)[1]
    if months < 0:
        years -= 1
        months += 12
    return years, months, days


def _infer_gov_rank(text: str) -> int:
    lower = (text or "").lower()
    # Guard against 'Post Graduate Diploma' being ranked as a full Postgraduate Degree (rank 4).
    if re.search(r"\b(?:post\s*-?\s*graduate\s+diploma|pg\s*diploma|pgdca)\b", lower):
        return 0
    best = 0
    for key, rank in GOV_QUAL_RANKS.items():
        if re.search(rf"(?<![a-z0-9]){re.escape(key)}(?![a-z0-9])", lower):
            best = max(best, rank)
    return best


def _extract_subjects(text: str) -> set[str]:
    lower = (text or "").lower()
    found = set()
    for kw, group in SUBJECT_KEYWORDS.items():
        if re.search(rf"(?<![a-z0-9]){re.escape(kw)}(?![a-z0-9])", lower):
            found.add(group)
    return found


def _is_diploma_or_iti(text: str) -> tuple[bool, bool]:
    low = (text or "").lower()
    has_diploma = bool(re.search(r"\b(?:diploma|polytechnic)\b", low))
    has_iti = bool(re.search(r"\b(?:iti|ncvt|scvt)\b", low))
    return has_diploma, has_iti


def _is_professional_or_tech_cert(text: str) -> bool:
    low = (text or "").lower()
    return bool(
        re.search(
            r"\b(?:iti|ncvt|scvt|doeacc|nielit|b-level|pgdca|chartered accountant|icwa|cma|typewriting|ca|llb|b\.ed|mbbs)\b",
            low,
        )
    )


def classify_single_clause(clause: str) -> str:
    """Classify a single qualification clause into one of the 11 official notification categories."""
    c_low = (clause or "").strip().lower()
    if not c_low:
        return "Equivalent Qualifications"

    if any(k in c_low for k in OPEN_PG_PHRASES):
        return "Any Postgraduate Degree"
    if any(k in c_low for k in OPEN_UG_PHRASES):
        return "Any Undergraduate Degree"

    req_rank = _infer_gov_rank(c_low)
    req_diploma, req_iti = _is_diploma_or_iti(c_low)
    req_subs = _extract_subjects(c_low)
    is_prof = _is_professional_or_tech_cert(c_low)

    if req_iti or (is_prof and req_rank < 3 and not req_diploma):
        return "ITI / Professional / Technical Qualifications"

    if req_diploma and req_rank < 3:
        if (
            any(k in c_low for k in ("any diploma", "diploma in any", "3-year diploma", "3 year diploma", "polytechnic diploma"))
            and (not req_subs or req_subs == {"engineering"})
        ):
            return "Any Diploma"
        return "Specific Diploma"

    if req_rank == 6:
        return "PhD"
    if req_rank in (4, 5):
        return "Specific Postgraduate Degree"
    if req_rank == 3:
        if is_prof and any(k in c_low for k in ("b.ed", "llb", "mbbs", "b.pharm", "nielit", "doeacc")):
            return "ITI / Professional / Technical Qualifications"
        return "Specific Undergraduate Degree"
    if req_rank == 2:
        return "Any 12th Pass"
    if req_rank == 1:
        return "Any 10th Pass"
    if "equivalent" in c_low:
        return "Equivalent Qualifications"
    if is_prof:
        return "ITI / Professional / Technical Qualifications"
    return "Equivalent Qualifications"


def _split_qualification_clauses(req_qual: str) -> list[str]:
    normalized = (req_qual or "").replace(" or ", " |OR| ").replace(" / ", " |OR| ")
    clauses = [c.strip() for c in normalized.split("|OR|") if c.strip()]
    return clauses or ([req_qual.strip()] if req_qual and req_qual.strip() else [])


def classify_government_qualification(req_qual: str) -> str:
    """
    Classify an overall government notification qualification string into one of the
    11 standardized qualification categories based on its primary / entry requirement.
    """
    clauses = _split_qualification_clauses(req_qual)
    if not clauses:
        return "Equivalent Qualifications"
    if len(clauses) == 1:
        return classify_single_clause(clauses[0])

    cats = [classify_single_clause(c) for c in clauses]
    priority = (
        "Any 10th Pass",
        "Any 12th Pass",
        "Any Diploma",
        "Specific Diploma",
        "ITI / Professional / Technical Qualifications",
        "Any Undergraduate Degree",
        "Specific Undergraduate Degree",
        "Any Postgraduate Degree",
        "Specific Postgraduate Degree",
        "PhD",
        "Equivalent Qualifications",
    )
    for cat in priority:
        if cat in cats:
            return cat
    return cats[0]


def _check_single_clause_against_user(completed_quals: list[str], clause: str) -> tuple[bool, str, str]:
    """
    Deterministic check of one notification qualification clause against all completed qualifications
    independently possessed by the candidate.
    Returns (matched: bool, explanation: str, match_basis: str).
    """
    c_low = clause.strip().lower()
    if not c_low:
        return False, "", ""

    clause_cat = classify_single_clause(clause)
    req_rank = _infer_gov_rank(c_low)
    req_diploma, req_iti = _is_diploma_or_iti(c_low)
    req_subjects = _extract_subjects(c_low)
    is_open_pg = any(k in c_low for k in OPEN_PG_PHRASES)
    is_open_ug = any(k in c_low for k in OPEN_UG_PHRASES)
    is_open_any = is_open_ug or is_open_pg
    is_school_open = req_rank in (1, 2) and not req_diploma and not req_iti and not any(
        k in c_low for k in ("science stream", "mathematics & english", "with mathematics", "with physics")
    )

    # 1. Diploma / ITI / Vocational branch (independent possession required unless an OR degree clause also exists)
    if (req_diploma or req_iti) and req_rank < 3:
        specific_req_subs = req_subjects - {"engineering"} if len(req_subjects) > 1 else req_subjects
        for uq in completed_quals:
            u_low = uq.lower()
            u_dip, u_iti = _is_diploma_or_iti(u_low)
            u_subs = _extract_subjects(u_low)
            if (req_iti and u_iti) or (req_diploma and u_dip):
                if clause_cat == "Any Diploma" and u_dip:
                    return True, f"Matched via Any Diploma: your completed qualification ({uq}) satisfies '{clause.strip()}'.", f"Matched via {clause_cat}"
                if specific_req_subs and specific_req_subs != {"engineering"}:
                    if u_subs & specific_req_subs:
                        return True, f"Matched via {clause_cat}: your completed qualification ({uq}) satisfies '{clause.strip()}'.", f"Matched via {clause_cat}"
                elif not specific_req_subs or (u_subs & specific_req_subs) or "engineering" in u_low:
                    return True, f"Matched via {clause_cat}: your independently possessed qualification ({uq}) matches '{clause.strip()}'.", f"Matched via {clause_cat}"
        return False, f"Requires independent {'ITI' if req_iti else 'Diploma'} qualification ('{clause.strip()}').", clause_cat

    # 2. Specific school clause with mandatory subjects (e.g., 10th with Mathematics & English, 12th Science)
    if req_rank in (1, 2) and not is_school_open and not req_diploma and not req_iti:
        for uq in completed_quals:
            ur = _infer_gov_rank(uq)
            u_subs = _extract_subjects(uq)
            if ur >= req_rank:
                basis = clause_cat if ur == req_rank else f"Lower Qualification Hierarchy ({clause_cat})"
                if req_rank == 1 and ur >= 1:
                    return True, f"Matched via {basis}: your completed qualification ({uq}) covers minimum requirement '{clause.strip()}'.", f"Matched via {basis}"
                if not req_subjects or (u_subs & req_subjects) or ("cs_it" in u_subs and "mathematics" in req_subjects):
                    return True, f"Matched via {basis}: your completed qualification ({uq}) matches '{clause.strip()}'.", f"Matched via {basis}"
        return False, f"Specific subject/stream requirement not confirmed for '{clause.strip()}'.", clause_cat

    # 3. Open School (10th / 12th) or Open Any Undergraduate Degree / Open Any Postgraduate Degree
    if is_school_open or is_open_any:
        min_needed = 4 if is_open_pg else (req_rank if req_rank > 0 else 3)
        for uq in completed_quals:
            ur = _infer_gov_rank(uq)
            if ur >= min_needed:
                if is_open_ug and ur == 3:
                    basis = "Any Undergraduate Degree"
                elif is_open_ug and ur >= 4:
                    basis = "Any Undergraduate Degree (Lower Qualification Hierarchy)"
                elif is_open_pg and ur == 4:
                    basis = "Any Postgraduate Degree"
                elif is_open_pg and ur >= 5:
                    basis = "Any Postgraduate Degree (Lower Qualification Hierarchy)"
                elif ur == min_needed:
                    basis = clause_cat
                else:
                    basis = f"Lower Qualification Hierarchy ({clause_cat})"
                return (
                    True,
                    f"Matched via {basis}: your completed qualification ({uq}) satisfies '{clause.strip()}' regardless of specialization.",
                    f"Matched via {basis}",
                )
        return False, f"Requires minimum completed level for {clause_cat} ('{clause.strip()}').", clause_cat

    # 4. Specific Degree / Specific PG / M.Phil / PhD / Professional / Technical
    for uq in completed_quals:
        u_low = uq.lower()
        ur = _infer_gov_rank(u_low)
        u_subs = _extract_subjects(u_low)

        if u_low in c_low or c_low in u_low:
            return True, f"Matched via {clause_cat}: {uq} directly matches '{clause.strip()}'.", f"Matched via {clause_cat}"

        # Exact level match: enforce subject / degree-type match
        if req_rank > 0 and ur == req_rank:
            specific_degree_tokens = (
                "mca", "mba", "m.com", "mcom", "b.com", "bcom", "bca", "bba",
                "b.tech", "b.e", "m.tech", "m.sc", "b.sc", "m.a", "b.a", "m.phil", "ph.d", "phd",
            )
            req_tokens = [t for t in specific_degree_tokens if re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", c_low)]
            u_tokens = [t for t in specific_degree_tokens if re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", u_low)]

            if any(t in ("b.tech", "b.e") for t in req_tokens) and any(t in ("b.tech", "b.e") for t in u_tokens):
                if not req_subjects or (req_subjects <= {"engineering"}) or (u_subs & req_subjects):
                    return True, f"Matched via {clause_cat}: your completed degree ({uq}) matches '{clause.strip()}'.", f"Matched via {clause_cat}"
            if req_tokens and u_tokens and not (set(req_tokens) & set(u_tokens)):
                continue

            if req_subjects:
                specific_req_subs = req_subjects - {"engineering"} if len(req_subjects) > 1 else req_subjects
                if specific_req_subs & u_subs:
                    return True, f"Matched via {clause_cat}: your degree & subject ({uq}) match '{clause.strip()}'.", f"Matched via {clause_cat}"
            else:
                return True, f"Matched via {clause_cat}: your completed qualification ({uq}) matches '{clause.strip()}'.", f"Matched via {clause_cat}"

        elif req_rank > 0 and ur > req_rank:
            # Higher degree allowed ONLY if same subject/discipline
            if req_subjects:
                specific_req_subs = req_subjects - {"engineering"} if len(req_subjects) > 1 else req_subjects
                if specific_req_subs & u_subs:
                    return True, f"Matched via {clause_cat} (Higher Same-Discipline Degree): {uq} satisfies '{clause.strip()}'.", f"Matched via {clause_cat}"

    return False, f"Qualification requirement '{clause.strip()}' ({clause_cat}) not satisfied by completed qualifications ({', '.join(completed_quals)}).", clause_cat


def check_government_qualification_detailed(completed_quals: list[str], req_qual: str) -> dict:
    """
    Evaluate candidate completed qualifications against notification qualification clauses.
    Returns dict with keys: matched, explanation, qualification_type, match_basis.
    """
    overall_cat = classify_government_qualification(req_qual)
    clauses = _split_qualification_clauses(req_qual) or [req_qual]

    last_msg = ""
    global_subjects = _extract_subjects(req_qual)
    for clause in clauses:
        ok, msg, basis = _check_single_clause_against_user(completed_quals, clause)
        if ok:
            return {
                "matched": True,
                "explanation": msg,
                "qualification_type": classify_single_clause(clause) if len(clauses) > 1 else overall_cat,
                "match_basis": basis,
            }
        if global_subjects and not _extract_subjects(clause):
            enriched = f"{clause} {' '.join(global_subjects)}"
            ok2, msg2, basis2 = _check_single_clause_against_user(completed_quals, enriched)
            if ok2:
                return {
                    "matched": True,
                    "explanation": msg2,
                    "qualification_type": classify_single_clause(enriched) if len(clauses) > 1 else overall_cat,
                    "match_basis": basis2,
                }
        last_msg = msg

    return {
        "matched": False,
        "explanation": last_msg,
        "qualification_type": overall_cat,
        "match_basis": f"Requires {overall_cat}",
    }


def check_government_qualification(completed_quals: list[str], req_qual: str) -> tuple[bool, str]:
    """Evaluate candidate completed qualifications against notification qualification clauses."""
    res = check_government_qualification_detailed(completed_quals, req_qual)
    return res["matched"], res["explanation"]


def _extract_user_educations(user, profile):
    """
    Separate verified/declared qualifications into completed vs pursuing lists.
    Never treats a pursuing qualification as completed.
    """
    completed = []
    pursuing = []

    if getattr(user, "educations", None):
        for edu in user.educations:
            label = f"{edu.degree} {edu.specialization or ''}".strip()
            if not label:
                continue
            status = (edu.status or "Completed").strip().lower()
            if status == "pursuing":
                pursuing.append(label)
            else:
                completed.append(label)

    if profile and profile.highest_qualification:
        hq = profile.highest_qualification.strip()
        if "pursuing" in hq.lower():
            if hq not in pursuing:
                pursuing.append(hq)
        elif not completed:
            completed.append(hq)

    return completed, pursuing


def evaluate_government_eligibility(user, gov_job) -> dict:
    """
    Deterministic Rule-Based Government Eligibility Engine.
    Completely independent from Private Job Matching (never uses technical skills,
    programming languages, projects, ATS score, or TF-IDF similarity).

    Evaluates:
      - Full Educational Qualification Hierarchy (PhD, M.Phil, PG, UG, 12th, 10th) + independent Diploma/ITI
      - Specific vs Any Degree/Subject rules + Completed vs Pursuing separation
      - Age on official cutoff date + category age relaxation
      - Community certificate & Non-Creamy Layer (NCL) requirements
      - Gender restrictions (if specified)
      - Physical standards, Nationality/Domicile, Experience, Admin Rules

    Returns strictly one of:
      'Eligible' | 'Potentially Eligible' | 'Not Eligible' | 'Needs More Information' | 'Manual Verification Required'
    """
    profile = user.profile
    source_ref = f"{gov_job.source or gov_job.recruitment_board or gov_job.department} (Notification: {gov_job.notification_number})"
    checks = []

    has_failed = False
    needs_more_info = False
    needs_manual_verify = False
    is_potentially_only = False
    rules_applied = []

    # 1. Educational Qualification Hierarchy + 11-Category Qualification Type Check
    completed_quals, pursuing_quals = _extract_user_educations(user, profile)
    cand_qual_display = ", ".join(completed_quals + [f"{p} (Pursuing)" for p in pursuing_quals]) or "Not provided"
    req_qual = gov_job.educational_qualification or "Not Specified in Official Notification"
    qualification_type = classify_government_qualification(req_qual)
    match_basis = f"Requires {qualification_type}"
    rules_applied.append(f"Educational Qualification ({qualification_type}): {req_qual}")

    if not completed_quals and not pursuing_quals:
        needs_more_info = True
        checks.append({
            "condition": f"Educational Qualification ({qualification_type})",
            "official_requirement": req_qual,
            "user_provided": "Not provided in profile",
            "match_status": "Missing Info",
            "explanation": "Please enter your verified educational qualification (Completed or Pursuing) in your profile.",
            "source": source_ref,
        })
    elif req_qual == "Not Specified in Official Notification":
        needs_manual_verify = True
        checks.append({
            "condition": "Educational Qualification & Stream",
            "official_requirement": req_qual,
            "user_provided": cand_qual_display,
            "match_status": "Manual Verification",
            "explanation": "Educational qualification is not structured; verify against official notification PDF.",
            "source": source_ref,
        })
    else:
        qual_res = (
            check_government_qualification_detailed(completed_quals, req_qual)
            if completed_quals
            else {"matched": False, "explanation": "", "qualification_type": qualification_type, "match_basis": match_basis}
        )
        qual_ok = qual_res["matched"]
        qual_msg = qual_res["explanation"]
        qualification_type = qual_res["qualification_type"]
        match_basis = qual_res["match_basis"]
        if qual_ok:
            checks.append({
                "condition": f"Educational Qualification ({qualification_type})",
                "official_requirement": req_qual,
                "user_provided": ", ".join(completed_quals),
                "match_status": "Matched",
                "explanation": qual_msg,
                "source": source_ref,
            })
        else:
            purs_res = (
                check_government_qualification_detailed(pursuing_quals, req_qual)
                if pursuing_quals
                else {"matched": False, "explanation": "", "qualification_type": qualification_type, "match_basis": match_basis}
            )
            purs_ok = purs_res["matched"]
            combined_text = f"{req_qual} {gov_job.other_conditions or ''}".lower()
            allows_pursuing = any(k in combined_text for k in ("final year", "appearing", "pursuing"))

            if purs_ok:
                if allows_pursuing:
                    is_potentially_only = True
                    match_basis = f"Provisional ({purs_res['match_basis']})"
                    checks.append({
                        "condition": f"Educational Qualification ({qualification_type})",
                        "official_requirement": req_qual,
                        "user_provided": cand_qual_display,
                        "match_status": "Matched (Provisional)",
                        "explanation": (
                            f"Your pursuing qualification ({', '.join(pursuing_quals)}) may qualify provisionally under "
                            f"{qualification_type} if final results are declared by the official cutoff date."
                        ),
                        "source": source_ref,
                    })
                else:
                    has_failed = True
                    checks.append({
                        "condition": f"Educational Qualification ({qualification_type})",
                        "official_requirement": f"{req_qual} (Completed)",
                        "user_provided": cand_qual_display,
                        "match_status": "Failed",
                        "explanation": (
                            f"Your matching qualification ({', '.join(pursuing_quals)}) is Pursuing and cannot be assumed completed. "
                            "Official notification requires a completed qualification."
                        ),
                        "source": source_ref,
                    })
            elif "equivalent" in req_qual.lower():
                needs_manual_verify = True
                match_basis = "Equivalent Qualification Check Required"
                checks.append({
                    "condition": f"Educational Qualification ({qualification_type})",
                    "official_requirement": req_qual,
                    "user_provided": cand_qual_display,
                    "match_status": "Manual Verification",
                    "explanation": "Notification accepts equivalent qualifications; equivalence must be confirmed by the recruiting authority.",
                    "source": source_ref,
                })
            else:
                has_failed = True
                checks.append({
                    "condition": f"Educational Qualification ({qualification_type})",
                    "official_requirement": req_qual,
                    "user_provided": cand_qual_display,
                    "match_status": "Failed",
                    "explanation": qual_msg or f"Qualification '{cand_qual_display}' does not satisfy '{req_qual}'.",
                    "source": source_ref,
                })

    # 2. Age on Cutoff Date, Category & Category-wise Age Relaxation
    dob = profile.date_of_birth if profile else None
    category = profile.category.strip() if profile and profile.category and profile.category.strip() else None
    relaxations = gov_job.get_category_relaxations()
    cutoff_label = gov_job.age_cutoff_date.strftime("%d-%b-%Y") if gov_job.age_cutoff_date else "Not Specified"
    rules_applied.append(f"Age Limit: {gov_job.min_age}-{gov_job.max_age} yrs on {cutoff_label}")

    if not dob or not category:
        needs_more_info = True
        missing_parts = []
        if not dob:
            missing_parts.append("Date of Birth")
        if not category:
            missing_parts.append("Reservation Category")
        checks.append({
            "condition": f"Age on Cutoff Date ({cutoff_label})",
            "official_requirement": f"{gov_job.min_age} to {gov_job.max_age} years (+ category relaxation)",
            "user_provided": f"Missing: {', '.join(missing_parts)}",
            "match_status": "Missing Info",
            "explanation": "Exact Date of Birth and Reservation Category are required; neither is assumed.",
            "source": source_ref,
        })
    elif not gov_job.age_cutoff_date or not gov_job.max_age or gov_job.max_age <= 0:
        needs_manual_verify = True
        checks.append({
            "condition": f"Age on Cutoff Date ({cutoff_label})",
            "official_requirement": "Age limit or cutoff date not fully specified",
            "user_provided": f"DOB: {dob.strftime('%d-%b-%Y')} ({category})",
            "match_status": "Manual Verification",
            "explanation": "Verify age limit and cutoff date directly in the official notification PDF.",
            "source": source_ref,
        })
    else:
        age_y, age_m, age_d = calculate_age_on_date(dob, gov_job.age_cutoff_date)
        relax_years = int(relaxations.get(category, 0))
        effective_max = gov_job.max_age + relax_years
        age_display = f"{age_y} yrs, {age_m} mos, {age_d} days (Category: {category})"

        if age_y < gov_job.min_age:
            has_failed = True
            checks.append({
                "condition": f"Age on Cutoff Date ({cutoff_label})",
                "official_requirement": f"Min {gov_job.min_age} yrs, Max {effective_max} yrs (incl. {relax_years}y {category})",
                "user_provided": age_display,
                "match_status": "Failed",
                "explanation": f"Candidate age ({age_y} yrs) is below minimum required age ({gov_job.min_age} yrs).",
                "source": source_ref,
            })
        elif age_y > effective_max or (age_y == effective_max and (age_m > 0 or age_d > 0)):
            has_failed = True
            checks.append({
                "condition": f"Age on Cutoff Date ({cutoff_label})",
                "official_requirement": f"Min {gov_job.min_age} yrs, Max {effective_max} yrs (incl. {relax_years}y {category})",
                "user_provided": age_display,
                "match_status": "Failed",
                "explanation": f"Candidate age ({age_y}y {age_m}m) exceeds upper age limit ({effective_max} yrs) for {category}.",
                "source": source_ref,
            })
        else:
            checks.append({
                "condition": f"Age on Cutoff Date ({cutoff_label})",
                "official_requirement": f"Min {gov_job.min_age} yrs, Max {effective_max} yrs (incl. {relax_years}y {category})",
                "user_provided": age_display,
                "match_status": "Matched",
                "explanation": f"Age on cutoff date falls within {gov_job.min_age}-{effective_max} years limit for {category}.",
                "source": source_ref,
            })

    # 3. Gender Restriction Check (only if notification specifies gender rule)
    cond_blob = f"{gov_job.recruitment_name or ''} {gov_job.other_conditions or ''}".lower()
    user_gender = (getattr(profile, "gender", None) or "").strip() if profile else ""
    female_only = any(k in cond_blob for k in ("female candidates only", "only for female", "women only", "only for women"))
    male_only = any(k in cond_blob for k in ("male candidates only", "only for male", "unmarried male"))
    if female_only or male_only:
        req_gender = "Female" if female_only else "Male"
        rules_applied.append(f"Gender Restriction: {req_gender} Only")
        if not user_gender:
            needs_more_info = True
            checks.append({
                "condition": "Gender Requirement",
                "official_requirement": f"{req_gender} candidates only",
                "user_provided": "Not specified in profile",
                "match_status": "Missing Info",
                "explanation": f"Notification restricts eligibility to {req_gender} candidates; update Gender in Profile.",
                "source": source_ref,
            })
        elif user_gender.lower() != req_gender.lower():
            has_failed = True
            checks.append({
                "condition": "Gender Requirement",
                "official_requirement": f"{req_gender} candidates only",
                "user_provided": user_gender,
                "match_status": "Failed",
                "explanation": f"Post is restricted to {req_gender} candidates per notification.",
                "source": source_ref,
            })
        else:
            checks.append({
                "condition": "Gender Requirement",
                "official_requirement": f"{req_gender} candidates only",
                "user_provided": user_gender,
                "match_status": "Matched",
                "explanation": f"Matches {req_gender} eligibility condition.",
                "source": source_ref,
            })

    # 4. Nationality / Domicile Condition
    nat_req = getattr(gov_job, "nationality_condition", None) or "Indian Citizen"
    state_req = getattr(gov_job, "state_name", None)
    user_loc = (profile.location or "").strip() if profile else ""
    rules_applied.append(f"Nationality / Domicile: {nat_req}")
    if state_req and any(k in (gov_job.other_conditions or "").lower() for k in ("domicile", "resident of", "nativity")):
        if not user_loc:
            needs_more_info = True
            checks.append({
                "condition": "Domicile / State Residency",
                "official_requirement": f"{nat_req}; {state_req} domicile/nativity",
                "user_provided": "Location not specified",
                "match_status": "Missing Info",
                "explanation": f"Update your Location/State in Profile to check the {state_req} domicile condition.",
                "source": source_ref,
            })
        elif state_req.lower() in user_loc.lower():
            checks.append({
                "condition": "Domicile / State Residency",
                "official_requirement": f"{nat_req}; {state_req} domicile/nativity",
                "user_provided": user_loc,
                "match_status": "Matched",
                "explanation": f"Profile location ({user_loc}) aligns with {state_req} state requirement.",
                "source": source_ref,
            })
        else:
            needs_manual_verify = True
            checks.append({
                "condition": "Domicile / State Residency",
                "official_requirement": f"{nat_req}; {state_req} domicile/nativity",
                "user_provided": user_loc,
                "match_status": "Manual Verification",
                "explanation": f"Location ({user_loc}) differs from {state_req}; verify domicile exemptions.",
                "source": source_ref,
            })
    else:
        checks.append({
            "condition": "Nationality Condition",
            "official_requirement": nat_req,
            "user_provided": user_loc or "Citizenship declaration required",
            "match_status": "Matched",
            "explanation": f"Standard {nat_req} rule applies (citizenship ID verified at document check).",
            "source": source_ref,
        })

    # 5. Community / Reservation & Non-Creamy Layer (NCL) Certificates
    if category and category != "General":
        has_comm_cert = bool(profile.has_community_certificate) if profile else False
        if has_comm_cert:
            checks.append({
                "condition": "Community / Reservation Certificate",
                "official_requirement": f"Valid {category} certificate in prescribed format",
                "user_provided": "Declared available",
                "match_status": "Matched",
                "explanation": "Category certificate declared available (subject to document verification).",
                "source": source_ref,
            })
        else:
            needs_manual_verify = True
            checks.append({
                "condition": "Community / Reservation Certificate",
                "official_requirement": f"Valid {category} certificate required",
                "user_provided": "Not declared in profile",
                "match_status": "Manual Verification",
                "explanation": f"A valid {category} certificate is required to claim reservation/age relaxation.",
                "source": source_ref,
            })

        cert_blob = f"{gov_job.required_certificates or ''} {gov_job.other_conditions or ''}".lower()
        ncl_required = category in ("OBC", "BC", "MBC") and any(k in cert_blob for k in ("non-creamy", "non creamy", "ncl"))
        if ncl_required:
            has_ncl = bool(getattr(profile, "has_ncl_certificate", False)) if profile else False
            if has_ncl:
                checks.append({
                    "condition": "OBC Non-Creamy Layer (NCL)",
                    "official_requirement": "Valid Non-Creamy Layer certificate for current financial year",
                    "user_provided": "Declared available",
                    "match_status": "Matched",
                    "explanation": "Non-Creamy Layer certificate declared available.",
                    "source": source_ref,
                })
            else:
                needs_manual_verify = True
                checks.append({
                    "condition": "OBC Non-Creamy Layer (NCL)",
                    "official_requirement": "Valid OBC Non-Creamy Layer (NCL) certificate required",
                    "user_provided": "Not confirmed in profile",
                    "match_status": "Manual Verification",
                    "explanation": "Confirm valid OBC-NCL status; otherwise candidate is evaluated under General/UR norms.",
                    "source": source_ref,
                })

    # 6. Required Educational Certificates
    req_certs = gov_job.required_certificates or "Original Educational & Degree Certificates"
    has_edu_certs = bool(profile.has_educational_certificates) if profile else False
    if has_edu_certs:
        special_cert_kw = any(k in req_certs.lower() for k in ("typewriting", "shorthand", "ccc", "gate", "net", "tet", "ctet", "driving", "ncc", "experience cert"))
        if special_cert_kw:
            is_potentially_only = True
        checks.append({
            "condition": "Required Certificates",
            "official_requirement": req_certs,
            "user_provided": "Educational certificates declared available",
            "match_status": "Matched (Provisional)" if special_cert_kw else "Matched",
            "explanation": (
                f"Marksheets declared available; verify post-specific requirement ({req_certs})."
                if special_cert_kw
                else "Educational certificates declared available for verification."
            ),
            "source": source_ref,
        })
    else:
        needs_more_info = True
        checks.append({
            "condition": "Required Certificates",
            "official_requirement": req_certs,
            "user_provided": "Not confirmed",
            "match_status": "Missing Info",
            "explanation": "Confirm whether you hold required marksheets/degree certificates.",
            "source": source_ref,
        })

    # 7. Experience Requirement (only when specified in notification)
    req_exp = float(gov_job.experience_required_years or 0.0)
    user_exp = float(profile.total_experience_years or 0.0) if profile else 0.0
    if req_exp > 0:
        rules_applied.append(f"Mandatory Experience: {req_exp} years")
        if user_exp >= req_exp:
            checks.append({
                "condition": "Experience Requirement",
                "official_requirement": f"Minimum {req_exp} year(s) relevant experience",
                "user_provided": f"{user_exp} year(s)",
                "match_status": "Matched",
                "explanation": f"Declared experience ({user_exp} yrs) meets minimum ({req_exp} yrs).",
                "source": source_ref,
            })
        else:
            has_failed = True
            checks.append({
                "condition": "Experience Requirement",
                "official_requirement": f"Minimum {req_exp} year(s) relevant experience",
                "user_provided": f"{user_exp} year(s)",
                "match_status": "Failed",
                "explanation": f"Declared experience ({user_exp} yrs) is below required {req_exp} yrs.",
                "source": source_ref,
            })
    else:
        checks.append({
            "condition": "Experience Requirement",
            "official_requirement": "No prior experience mandatory (0 years)",
            "user_provided": f"{user_exp} year(s)",
            "match_status": "Matched",
            "explanation": "Freshers are eligible to apply for this post.",
            "source": source_ref,
        })

    # 8. Physical Standards (where applicable)
    phys_std = getattr(gov_job, "physical_standards", None)
    if phys_std:
        needs_manual_verify = True
        rules_applied.append(f"Physical Standards: {phys_std}")
        checks.append({
            "condition": "Physical Standards (PST / PET / Medical)",
            "official_requirement": phys_std,
            "user_provided": "Cannot be verified from resume",
            "match_status": "Manual Verification",
            "explanation": "Height, chest, vision, and endurance norms require official physical/medical measurement.",
            "source": source_ref,
        })

    # 9. Admin-configured Recruitment Rules & Additional Conditions
    for rule in gov_job.eligibility_rules:
        if rule.rule_type == "other":
            needs_manual_verify = True
            checks.append({
                "condition": f"Post Condition: {rule.rule_key}",
                "official_requirement": rule.rule_value,
                "user_provided": "Manual check required",
                "match_status": "Manual Verification",
                "explanation": rule.description or "Verify post-specific rule against the official notification.",
                "source": source_ref,
            })
        elif rule.rule_type == "experience":
            try:
                min_r_exp = float(rule.rule_value)
                if user_exp < min_r_exp:
                    has_failed = True
                    checks.append({
                        "condition": f"Rule: {rule.rule_key}",
                        "official_requirement": f"{min_r_exp} years",
                        "user_provided": f"{user_exp} years",
                        "match_status": "Failed",
                        "explanation": rule.description or "Experience rule not satisfied.",
                        "source": source_ref,
                    })
            except ValueError:
                needs_manual_verify = True

    pure_gender_texts = {"female candidates only", "only for female", "women only", "only for women", "male candidates only", "only for male"}
    if gov_job.other_conditions and gov_job.other_conditions.strip().lower() not in pure_gender_texts:
        needs_manual_verify = True
        checks.append({
            "condition": "Additional Post-Specific Conditions",
            "official_requirement": gov_job.other_conditions,
            "user_provided": "Manual check needed",
            "match_status": "Manual Verification",
            "explanation": "Additional official notification terms (typing, exam tier, medical, language) require confirmation.",
            "source": source_ref,
        })

    if getattr(gov_job, "verification_status", "Confirmed") != "Confirmed":
        is_potentially_only = True

    satisfied_conditions = [c["condition"] for c in checks if str(c["match_status"]).startswith("Matched")]
    failed_conditions = [c["condition"] for c in checks if c["match_status"] == "Failed"]
    missing_conditions = [c["condition"] for c in checks if c["match_status"] == "Missing Info"]
    manual_conditions = [c["condition"] for c in checks if c["match_status"] == "Manual Verification"]

    if has_failed:
        final_status = "Not Eligible"
        summary = f"Not eligible: {', '.join(failed_conditions)} did not meet official notification criteria."
    elif needs_more_info:
        final_status = "Needs More Information"
        summary = f"More info required: {', '.join(missing_conditions)} missing in your profile."
    elif needs_manual_verify:
        final_status = "Manual Verification Required"
        summary = f"Qualification & age match; verify {', '.join(manual_conditions)} in the official notification."
    elif is_potentially_only:
        final_status = "Potentially Eligible"
        summary = "Potentially eligible; provisional certificate or appearing-candidate terms apply."
    else:
        final_status = "Eligible"
        summary = "All checked mandatory eligibility criteria match the official notification."

    return {
        "government_job_id": gov_job.id,
        "candidate_qualification": cand_qual_display,
        "qualification_type": qualification_type,
        "qualification_match_basis": match_basis,
        "status": final_status,
        "summary_explanation": summary,
        "checks": checks,
        "satisfied_conditions": satisfied_conditions,
        "failed_conditions": failed_conditions,
        "missing_conditions": missing_conditions,
        "manual_conditions": manual_conditions,
        "rules_applied": rules_applied,
        "disclaimer": (
            "Disclaimer: Deterministic rule check based on official notification terms. "
            "Final eligibility belongs strictly to the recruiting authority."
        ),
    }
