from typing import Any


CONFIDENCE_METHODOLOGY = (
    "Confidence levels (High / Medium / Low) and numerical estimates (0–100) are computed "
    "deterministically from five observable signals: Text Clarity (20%), Section Heading Detection (25%), "
    "Pattern Reliability (25%), Contextual Evidence (15%), and Data Validation (15%). "
    "These are structured heuristic estimates to guide review, not guaranteed extraction accuracy."
)


def _score_to_level(score: int, force_low: bool = False) -> str:
    if force_low or score < 55:
        return "Low Confidence"
    if score >= 80:
        return "High Confidence"
    return "Medium Confidence"


def _badge_color(level: str) -> str:
    if level == "High Confidence":
        return "success"
    if level == "Medium Confidence":
        return "warning"
    return "danger"


def _build_field_assessment(
    field_name: str,
    extracted_value: Any,
    has_section_heading: bool,
    pattern_reliable: bool,
    has_context_evidence: bool,
    validation_passed: bool,
    ocr_used: bool,
    source_text: str = "",
    force_low: bool = False,
    custom_note: str = "",
) -> dict:
    if not extracted_value:
        return {
            "field": field_name,
            "value_display": "Not detected",
            "score": 0,
            "level": "Low Confidence",
            "color": "danger",
            "needs_review": True,
            "source_text": source_text or "No matching text found in resume.",
            "explanation": custom_note or "Field not detected in resume; manual entry or confirmation required.",
            "factors": [],
        }

    factors = []
    score = 0

    # 1. Text Clarity (20)
    if not ocr_used:
        score += 20
        factors.append("Digital PDF/DOCX text (+20)")
    else:
        score += 8
        factors.append("OCR-extracted text (+8)")

    # 2. Section Heading Detection (25)
    if has_section_heading:
        score += 25
        factors.append("Explicit section/banner context (+25)")
    else:
        score += 10
        factors.append("Fallback scan without section heading (+10)")

    # 3. Pattern Reliability (25)
    if pattern_reliable:
        score += 25
        factors.append("Strict pattern/dictionary match (+25)")
    else:
        score += 10
        factors.append("Heuristic match (+10)")

    # 4. Contextual Evidence (15)
    if has_context_evidence:
        score += 15
        factors.append("Corroborating metadata/evidence (+15)")
    else:
        score += 5
        factors.append("Limited surrounding context (+5)")

    # 5. Data Validation (15)
    if validation_passed:
        score += 15
        factors.append("Passed format validation (+15)")
    else:
        score += 0
        factors.append("Needs format validation (+0)")

    level = _score_to_level(score, force_low=force_low or ocr_used)
    needs_review = level == "Low Confidence"

    return {
        "field": field_name,
        "value_display": extracted_value,
        "score": score,
        "level": level,
        "color": _badge_color(level),
        "needs_review": needs_review,
        "source_text": source_text or "Extracted from structured resume content.",
        "explanation": custom_note or "; ".join(factors),
        "factors": factors,
    }


def evaluate_extraction_confidence(parsed: dict, sections_present: dict[str, bool], ocr_used: bool = False) -> dict:
    """
    Evaluate field-level extraction confidence across all 12 core resume fields
    and produce a prioritized `review_required` list for Low Confidence & Pending items.
    """
    fields: dict[str, dict] = {}

    # 1. Full Name
    name_val = parsed.get("full_name")
    fields["Full Name"] = _build_field_assessment(
        field_name="Full Name",
        extracted_value=name_val,
        has_section_heading=sections_present.get("header_banner", False) or sections_present.get("personal_details", False),
        pattern_reliable=bool(name_val and 2 <= len(name_val.split()) <= 4),
        has_context_evidence=bool(parsed.get("email") or parsed.get("phone")),
        validation_passed=bool(name_val and all(c.isalpha() or c in " ." for c in name_val)),
        ocr_used=ocr_used,
        source_text=parsed.get("_evidence", {}).get("full_name", name_val or ""),
    )

    # 2. Email
    email_val = parsed.get("email")
    fields["Email"] = _build_field_assessment(
        field_name="Email",
        extracted_value=email_val,
        has_section_heading=sections_present.get("contact", False) or sections_present.get("header_banner", False),
        pattern_reliable=bool(email_val and "@" in email_val),
        has_context_evidence=sections_present.get("contact", False),
        validation_passed=bool(email_val and "." in email_val.split("@")[-1]),
        ocr_used=ocr_used,
        source_text=parsed.get("_evidence", {}).get("email", email_val or ""),
    )

    # 3. Phone Number
    phone_val = parsed.get("phone")
    phone_digits = "".join(ch for ch in (phone_val or "") if ch.isdigit())
    fields["Phone Number"] = _build_field_assessment(
        field_name="Phone Number",
        extracted_value=phone_val,
        has_section_heading=sections_present.get("contact", False) or sections_present.get("personal_details", False),
        pattern_reliable=10 <= len(phone_digits) <= 13,
        has_context_evidence=sections_present.get("contact", False),
        validation_passed=10 <= len(phone_digits) <= 13,
        ocr_used=ocr_used,
        source_text=parsed.get("_evidence", {}).get("phone", phone_val or ""),
    )

    # 4. Date of Birth
    dob_val = parsed.get("date_of_birth")
    fields["Date of Birth"] = _build_field_assessment(
        field_name="Date of Birth",
        extracted_value=dob_val,
        has_section_heading=sections_present.get("personal_details", False) or sections_present.get("contact", False),
        pattern_reliable=bool(dob_val and len(dob_val) == 10 and dob_val[4] == "-"),
        has_context_evidence=sections_present.get("personal_details", False),
        validation_passed=bool(dob_val and len(dob_val) == 10),
        ocr_used=ocr_used,
        source_text=parsed.get("_evidence", {}).get("date_of_birth", dob_val or ""),
    )

    # 5. Education
    edus = parsed.get("educational_qualifications") or []
    edu_summary = ", ".join(f"{e['degree']} ({e.get('status', 'Completed')})" for e in edus) if edus else None
    has_edu_evidence = any(e.get("institution") or e.get("end_year") for e in edus)
    fields["Education"] = _build_field_assessment(
        field_name="Education",
        extracted_value=edu_summary,
        has_section_heading=sections_present.get("education", False),
        pattern_reliable=bool(edus),
        has_context_evidence=has_edu_evidence,
        validation_passed=all(bool(e.get("degree")) for e in edus),
        ocr_used=ocr_used,
        source_text=" | ".join(e.get("institution") or e.get("degree", "") for e in edus[:3]),
    )

    # 6. Programming Languages
    plangs = parsed.get("programming_languages") or []
    skill_records = parsed.get("skill_records") or []
    plang_recs = [r for r in skill_records if r["category"] == "Programming Language" and not r.get("is_certificate_only")]
    plang_direct = any(r["source"] == "Directly mentioned in resume" for r in plang_recs)
    fields["Programming Languages"] = _build_field_assessment(
        field_name="Programming Languages",
        extracted_value=", ".join(plangs) if plangs else None,
        has_section_heading=sections_present.get("skills", False) or sections_present.get("programming_languages", False),
        pattern_reliable=bool(plangs),
        has_context_evidence=plang_direct,
        validation_passed=bool(plangs),
        ocr_used=ocr_used,
        source_text=" | ".join(r["evidence"] for r in plang_recs[:2]),
        force_low=bool(plangs and not plang_direct and not sections_present.get("skills", False)),
    )

    # 7. Technical Skills (includes Frameworks, Databases, Technical & Domain Skills)
    tech_all = sorted(set(
        (parsed.get("frameworks") or [])
        + (parsed.get("database_skills") or [])
        + (parsed.get("technical_skills") or [])
        + (parsed.get("domain_skills") or [])
    ))
    tech_recs = [
        r for r in skill_records
        if r["category"] in {"Framework", "Database", "Technical Skill", "Domain-Specific Skill"} and not r.get("is_certificate_only")
    ]
    tech_direct = any(r["source"] == "Directly mentioned in resume" for r in tech_recs)
    cert_only_candidates = [r for r in skill_records if r.get("is_certificate_only")]
    fields["Technical Skills"] = _build_field_assessment(
        field_name="Technical Skills",
        extracted_value=", ".join(tech_all) if tech_all else None,
        has_section_heading=sections_present.get("skills", False) or sections_present.get("technical_skills", False),
        pattern_reliable=bool(tech_all),
        has_context_evidence=tech_direct,
        validation_passed=bool(tech_all),
        ocr_used=ocr_used,
        source_text=" | ".join(r["evidence"] for r in tech_recs[:2]),
        force_low=bool(tech_all and not tech_direct and not sections_present.get("skills", False)),
        custom_note=(
            f"{len(cert_only_candidates)} certificate-only topic(s) held for manual review."
            if cert_only_candidates and not tech_all
            else ""
        ),
    )

    # 8. Soft Skills
    soft = parsed.get("soft_skills") or []
    soft_recs = [r for r in skill_records if r["category"] == "Soft Skill"]
    soft_direct = any(r["source"] == "Directly mentioned in resume" for r in soft_recs)
    fields["Soft Skills"] = _build_field_assessment(
        field_name="Soft Skills",
        extracted_value=", ".join(soft) if soft else None,
        has_section_heading=sections_present.get("skills", False) or sections_present.get("soft_skills", False),
        pattern_reliable=bool(soft),
        has_context_evidence=soft_direct,
        validation_passed=bool(soft),
        ocr_used=ocr_used,
        source_text=" | ".join(r["evidence"] for r in soft_recs[:2]),
        force_low=bool(soft and not soft_direct),
    )

    # 9. Projects
    projs = parsed.get("projects") or []
    proj_summary = "; ".join(p["title"] for p in projs) if projs else None
    fields["Projects"] = _build_field_assessment(
        field_name="Projects",
        extracted_value=proj_summary,
        has_section_heading=sections_present.get("projects", False),
        pattern_reliable=bool(projs and all(p.get("title") for p in projs)),
        has_context_evidence=any(p.get("description") or p.get("technologies") for p in projs),
        validation_passed=bool(projs),
        ocr_used=ocr_used,
        source_text=proj_summary or "",
    )

    # 10. Certifications
    certs = parsed.get("certifications") or []
    cert_summary = "; ".join(c["name"] for c in certs) if certs else None
    fields["Certifications"] = _build_field_assessment(
        field_name="Certifications",
        extracted_value=cert_summary,
        has_section_heading=sections_present.get("certifications", False),
        pattern_reliable=bool(certs),
        has_context_evidence=any(c.get("issuer") or c.get("date_or_duration") for c in certs),
        validation_passed=bool(certs),
        ocr_used=ocr_used,
        source_text=cert_summary or "",
    )

    # 11. Work Experience
    exps = parsed.get("work_experience") or []
    if exps:
        exp_summary = "; ".join(e.get("role_title", "") for e in exps)
        fields["Work Experience"] = _build_field_assessment(
            field_name="Work Experience",
            extracted_value=exp_summary,
            has_section_heading=sections_present.get("experience", False),
            pattern_reliable=True,
            has_context_evidence=parsed.get("experience_years", 0.0) > 0,
            validation_passed=bool(exp_summary),
            ocr_used=ocr_used,
            source_text=exp_summary,
        )
    else:
        fields["Work Experience"] = {
            "field": "Work Experience",
            "value_display": "Not mentioned in resume",
            "score": 65 if not sections_present.get("experience", False) else 35,
            "level": "Medium Confidence" if not sections_present.get("experience", False) else "Low Confidence",
            "color": "warning" if not sections_present.get("experience", False) else "danger",
            "needs_review": sections_present.get("experience", False),
            "source_text": "No Work Experience section detected in resume.",
            "explanation": "No explicit work experience found; defaulting to 0 years (Fresher) unless you add experience.",
            "factors": ["Absent optional section (+65 baseline)"],
        }

    # 12. Human Languages
    langs = parsed.get("languages") or []
    fields["Human Languages"] = _build_field_assessment(
        field_name="Human Languages",
        extracted_value=", ".join(langs) if langs else None,
        has_section_heading=sections_present.get("languages", False),
        pattern_reliable=bool(langs),
        has_context_evidence=sections_present.get("languages", False),
        validation_passed=bool(langs),
        ocr_used=ocr_used,
        source_text=", ".join(langs),
    )

    # Build Review Required list: Low Confidence fields + certificate-only/inferred skills
    review_required = []
    for fname, info in fields.items():
        if info["needs_review"]:
            review_required.append({
                "type": "field",
                "name": fname,
                "value": info["value_display"],
                "level": info["level"],
                "color": info["color"],
                "source_text": info["source_text"],
                "reason": info["explanation"],
            })

    for sr in skill_records:
        if sr["confidence"] == "Low Confidence" or sr.get("is_certificate_only") or sr["source"] == "Inferred from contextual information":
            review_required.append({
                "type": "skill",
                "name": f"Skill Candidate: {sr['normalized']}",
                "value": f"{sr['normalized']} ({sr['category']})",
                "level": sr["confidence"],
                "color": _badge_color(sr["confidence"]),
                "source_text": sr["evidence"],
                "reason": (
                    "Found only in certificate/training title — approve only if you have practical skill."
                    if sr.get("is_certificate_only")
                    else f"Source: {sr['source']} — confirm whether to include in verified profile."
                ),
            })

    high_cnt = sum(1 for v in fields.values() if v["level"] == "High Confidence")
    med_cnt = sum(1 for v in fields.values() if v["level"] == "Medium Confidence")
    low_cnt = sum(1 for v in fields.values() if v["level"] == "Low Confidence")

    return {
        "methodology": CONFIDENCE_METHODOLOGY,
        "summary_counts": {"high": high_cnt, "medium": med_cnt, "low": low_cnt},
        "fields": fields,
        "review_required": review_required,
    }
