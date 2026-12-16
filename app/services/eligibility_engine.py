from datetime import date
from calendar import monthrange
from app.services.matching_engine import check_qualification_match

ALL_ELIGIBILITY_STATUSES = (
    "Eligible",
    "Potentially Eligible",
    "Not Eligible",
    "Needs More Information",
    "Manual Verification Required",
)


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

    if not completed and not pursuing and profile and profile.highest_qualification:
        hq = profile.highest_qualification.strip()
        if "pursuing" in hq.lower():
            pursuing.append(hq)
        else:
            completed.append(hq)

    return completed, pursuing


def evaluate_government_eligibility(user, gov_job) -> dict:
    """
    Deterministic Python rule-based Government Eligibility Engine (Module 5).
    Never uses AI prediction as final authority; never assumes category, relaxation,
    equivalence, completed status for pursuing degrees, or certificates.

    Returns strictly one of:
      - 'Eligible'
      - 'Potentially Eligible'
      - 'Not Eligible'
      - 'Needs More Information'
      - 'Manual Verification Required'
    """
    profile = user.profile
    source_ref = f"{gov_job.source or gov_job.recruitment_board or gov_job.department} (Notification: {gov_job.notification_number})"
    checks = []

    has_failed = False
    needs_more_info = False
    needs_manual_verify = False
    is_potentially_only = False
    rules_applied = []

    # 1 & 2. Educational Qualification + Subject/Degree Stream + Pursuing vs Completed
    completed_quals, pursuing_quals = _extract_user_educations(user, profile)
    req_qual = gov_job.educational_qualification or "Not Specified in Official Notification"
    rules_applied.append(f"Educational Qualification: {req_qual}")

    if not completed_quals and not pursuing_quals:
        needs_more_info = True
        checks.append({
            "condition": "Educational Qualification & Stream",
            "official_requirement": req_qual,
            "user_provided": "Not provided in profile",
            "match_status": "Missing Info",
            "explanation": "Please enter your verified educational qualification (and whether Completed or Pursuing) in your profile.",
            "source": source_ref,
        })
    elif req_qual == "Not Specified in Official Notification":
        needs_manual_verify = True
        checks.append({
            "condition": "Educational Qualification & Stream",
            "official_requirement": req_qual,
            "user_provided": ", ".join(completed_quals or pursuing_quals),
            "match_status": "Manual Verification",
            "explanation": "Educational qualification is not structured; check the official notification PDF.",
            "source": source_ref,
        })
    else:
        matched_completed = None
        last_completed_msg = ""
        for q in completed_quals:
            ok, msg = check_qualification_match(q, req_qual)
            if ok:
                matched_completed = (q, msg)
                break
            last_completed_msg = msg

        if matched_completed:
            checks.append({
                "condition": "Educational Qualification & Stream",
                "official_requirement": req_qual,
                "user_provided": f"{matched_completed[0]} (Completed)",
                "match_status": "Matched",
                "explanation": matched_completed[1],
                "source": source_ref,
            })
        else:
            # Check if only a Pursuing qualification matches
            matched_pursuing = None
            for pq in pursuing_quals:
                ok_p, msg_p = check_qualification_match(pq, req_qual)
                if ok_p:
                    matched_pursuing = (pq, msg_p)
                    break

            combined_text = f"{req_qual} {gov_job.other_conditions or ''}".lower()
            allows_pursuing = any(k in combined_text for k in ("final year", "appearing", "pursuing"))

            if matched_pursuing:
                if allows_pursuing:
                    is_potentially_only = True
                    checks.append({
                        "condition": "Educational Qualification & Stream",
                        "official_requirement": req_qual,
                        "user_provided": f"{matched_pursuing[0]} (Pursuing)",
                        "match_status": "Matched (Provisional)",
                        "explanation": (
                            f"Your pursuing qualification ({matched_pursuing[0]}) may qualify provisionally because the "
                            "notification references appearing/final-year candidates; final result must be declared by the cutoff date."
                        ),
                        "source": source_ref,
                    })
                else:
                    has_failed = True
                    completed_str = ", ".join(completed_quals) if completed_quals else "None"
                    checks.append({
                        "condition": "Educational Qualification & Stream",
                        "official_requirement": f"{req_qual} (Completed)",
                        "user_provided": f"{matched_pursuing[0]} (Pursuing); Completed: {completed_str}",
                        "match_status": "Failed",
                        "explanation": (
                            f"Your matching qualification ({matched_pursuing[0]}) is currently Pursuing and cannot be assumed completed. "
                            f"Official notification requires completion by the cutoff date (Completed: {completed_str})."
                        ),
                        "source": source_ref,
                    })
            elif "equivalent" in req_qual.lower():
                needs_manual_verify = True
                checks.append({
                    "condition": "Educational Qualification & Stream",
                    "official_requirement": req_qual,
                    "user_provided": ", ".join(completed_quals or pursuing_quals),
                    "match_status": "Manual Verification",
                    "explanation": "The notification permits equivalent qualifications; equivalence must be confirmed by the recruiting authority.",
                    "source": source_ref,
                })
            else:
                has_failed = True
                checks.append({
                    "condition": "Educational Qualification & Stream",
                    "official_requirement": req_qual,
                    "user_provided": ", ".join(completed_quals or pursuing_quals),
                    "match_status": "Failed",
                    "explanation": last_completed_msg or f"Qualification '{', '.join(completed_quals or pursuing_quals)}' does not meet '{req_qual}'.",
                    "source": source_ref,
                })

    # 3, 4, 5, 6. Minimum/Maximum Age, Cutoff Date, Category & Category-wise Relaxation
    dob = profile.date_of_birth if profile else None
    category = profile.category.strip() if profile and profile.category and profile.category.strip() else None
    relaxations = gov_job.get_category_relaxations()
    cutoff_label = gov_job.age_cutoff_date.strftime("%d-%b-%Y") if gov_job.age_cutoff_date else "Not Specified"
    rules_applied.append(f"Age Limit: {gov_job.min_age}-{gov_job.max_age} yrs as on {cutoff_label}")

    if not dob or not category:
        needs_more_info = True
        missing_parts = []
        if not dob:
            missing_parts.append("Date of Birth")
        if not category:
            missing_parts.append("Reservation Category")
        checks.append({
            "condition": f"Age on Cutoff Date ({cutoff_label})",
            "official_requirement": f"{gov_job.min_age} to {gov_job.max_age} years (+ category relaxation if applicable)",
            "user_provided": f"Missing: {', '.join(missing_parts)}",
            "match_status": "Missing Info",
            "explanation": "Exact Date of Birth and Reservation Category are required; neither is assumed.",
            "source": source_ref,
        })
    elif not gov_job.age_cutoff_date or not gov_job.max_age or gov_job.max_age <= 0:
        needs_manual_verify = True
        checks.append({
            "condition": f"Age on Cutoff Date ({cutoff_label})",
            "official_requirement": "Age limit or cutoff date not fully specified in record",
            "user_provided": f"DOB: {dob.strftime('%d-%b-%Y')} ({category})",
            "match_status": "Manual Verification",
            "explanation": "Age cutoff date or upper age limit is not specified in this record; verify in official notification.",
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
                "official_requirement": f"Min {gov_job.min_age} yrs, Max {effective_max} yrs (incl. {relax_years} yrs {category} relaxation)",
                "user_provided": age_display,
                "match_status": "Failed",
                "explanation": f"Candidate age ({age_y} yrs) is below minimum required age ({gov_job.min_age} yrs).",
                "source": source_ref,
            })
        elif age_y > effective_max or (age_y == effective_max and (age_m > 0 or age_d > 0)):
            has_failed = True
            checks.append({
                "condition": f"Age on Cutoff Date ({cutoff_label})",
                "official_requirement": f"Min {gov_job.min_age} yrs, Max {effective_max} yrs (incl. {relax_years} yrs {category} relaxation)",
                "user_provided": age_display,
                "match_status": "Failed",
                "explanation": f"Candidate age ({age_y}y {age_m}m) exceeds upper age limit ({effective_max} yrs) for {category}.",
                "source": source_ref,
            })
        else:
            checks.append({
                "condition": f"Age on Cutoff Date ({cutoff_label})",
                "official_requirement": f"Min {gov_job.min_age} yrs, Max {effective_max} yrs (incl. {relax_years} yrs {category} relaxation)",
                "user_provided": age_display,
                "match_status": "Matched",
                "explanation": f"Age on cutoff date falls within {gov_job.min_age}-{effective_max} years limit for {category}.",
                "source": source_ref,
            })

    # 7. Nationality / Domicile Condition
    nat_req = getattr(gov_job, "nationality_condition", None) or "Indian Citizen"
    state_req = getattr(gov_job, "state_name", None)
    user_loc = (profile.location or "").strip() if profile else ""
    rules_applied.append(f"Nationality / Domicile: {nat_req}")
    if state_req and any(k in (gov_job.other_conditions or "").lower() for k in ("domicile", "resident of", "nativity")):
        if not user_loc:
            needs_more_info = True
            checks.append({
                "condition": "Domicile / State Residency",
                "official_requirement": f"{nat_req}; {state_req} domicile/nativity clause",
                "user_provided": "Location not specified in profile",
                "match_status": "Missing Info",
                "explanation": f"This recruitment includes a {state_req} domicile/nativity clause; update your location/state in Profile.",
                "source": source_ref,
            })
        elif state_req.lower() in user_loc.lower():
            checks.append({
                "condition": "Domicile / State Residency",
                "official_requirement": f"{nat_req}; {state_req} domicile/nativity clause",
                "user_provided": user_loc,
                "match_status": "Matched",
                "explanation": f"Profile location ({user_loc}) aligns with {state_req} state context (domicile proof checked at verification).",
                "source": source_ref,
            })
        else:
            needs_manual_verify = True
            checks.append({
                "condition": "Domicile / State Residency",
                "official_requirement": f"{nat_req}; {state_req} domicile/nativity clause",
                "user_provided": user_loc,
                "match_status": "Manual Verification",
                "explanation": f"Profile location ({user_loc}) differs from {state_req}; verify domicile exemptions in notification.",
                "source": source_ref,
            })
    else:
        checks.append({
            "condition": "Nationality Condition",
            "official_requirement": nat_req,
            "user_provided": user_loc or "Standard declaration required",
            "match_status": "Matched",
            "explanation": f"Standard nationality rule ({nat_req}) applies; valid citizenship ID required during verification.",
            "source": source_ref,
        })

    # 8. Community / Reservation Certificate Check
    if category and category != "General":
        has_comm_cert = bool(profile.has_community_certificate) if profile else False
        if has_comm_cert:
            checks.append({
                "condition": "Community / Reservation Certificate",
                "official_requirement": f"Valid {category} certificate in prescribed government format",
                "user_provided": "Declared available",
                "match_status": "Matched",
                "explanation": "User declared possession of category certificate (subject to document verification).",
                "source": source_ref,
            })
        else:
            needs_manual_verify = True
            checks.append({
                "condition": "Community / Reservation Certificate",
                "official_requirement": f"Valid {category} certificate required for reservation/relaxation",
                "user_provided": "Not declared in profile",
                "match_status": "Manual Verification",
                "explanation": f"To claim {category} benefits or age relaxation, a valid certificate must be verified.",
                "source": source_ref,
            })

    # 9. Educational & Required Certificates Check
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
                f"Educational marksheets declared available; verify post-specific certificates ({req_certs})."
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
            "explanation": "Confirm whether you hold all required marksheets/degree certificates.",
            "source": source_ref,
        })

    # 10. Experience Requirement Check
    req_exp = float(gov_job.experience_required_years or 0.0)
    user_exp = float(profile.total_experience_years or 0.0) if profile else 0.0
    if req_exp > 0:
        rules_applied.append(f"Experience: Minimum {req_exp} years")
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

    # 11. Physical Standards (where applicable)
    phys_std = getattr(gov_job, "physical_standards", None)
    if phys_std:
        needs_manual_verify = True
        rules_applied.append(f"Physical Standards: {phys_std}")
        checks.append({
            "condition": "Physical Standards (PST / PET / Medical)",
            "official_requirement": phys_std,
            "user_provided": "Cannot be verified from resume",
            "match_status": "Manual Verification",
            "explanation": "Physical height, chest, vision, and endurance standards require physical measurement and official medical test verification.",
            "source": source_ref,
        })

    # 12. Admin-configured Recruitment-Specific Rules & Post-specific conditions
    for rule in gov_job.eligibility_rules:
        if rule.rule_type == "other":
            needs_manual_verify = True
            checks.append({
                "condition": f"Post Condition: {rule.rule_key}",
                "official_requirement": rule.rule_value,
                "user_provided": "Requires candidate confirmation",
                "match_status": "Manual Verification",
                "explanation": rule.description or "Post-specific condition must be manually verified against the official notification.",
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

    if gov_job.other_conditions:
        needs_manual_verify = True
        checks.append({
            "condition": "Additional Post-Specific Conditions",
            "official_requirement": gov_job.other_conditions,
            "user_provided": "Manual check needed",
            "match_status": "Manual Verification",
            "explanation": "Additional notification conditions (e.g., exam tier, typing/skill test, language proficiency) require manual review of the official notification.",
            "source": source_ref,
        })

    if getattr(gov_job, "verification_status", "Confirmed") != "Confirmed":
        is_potentially_only = True

    # Partition explanations for detailed report
    satisfied_conditions = [c["condition"] for c in checks if str(c["match_status"]).startswith("Matched")]
    failed_conditions = [c["condition"] for c in checks if c["match_status"] == "Failed"]
    missing_conditions = [c["condition"] for c in checks if c["match_status"] == "Missing Info"]
    manual_conditions = [c["condition"] for c in checks if c["match_status"] == "Manual Verification"]

    # Final Deterministic Decision (Strictly one of 5 official Module 5 statuses)
    if has_failed:
        final_status = "Not Eligible"
        summary = (
            f"Not satisfied: {', '.join(failed_conditions)}. "
            "One or more mandatory official rules were not met. Final eligibility is strictly decided by the recruiting authority."
        )
    elif needs_more_info:
        final_status = "Needs More Information"
        summary = (
            f"Missing details: {', '.join(missing_conditions)}. "
            "Complete your profile (DOB, Category, Qualification, or Certificate confirmation) before eligibility can be determined."
        )
    elif needs_manual_verify:
        final_status = "Manual Verification Required"
        summary = (
            f"Core criteria checked; manual confirmation needed for: {', '.join(manual_conditions)}. "
            "Verify against the official notification PDF before applying."
        )
    elif is_potentially_only:
        final_status = "Potentially Eligible"
        summary = (
            f"Satisfied: {', '.join(satisfied_conditions)}. Provisional/post-specific certificates or appearing-candidate clauses apply; "
            "verify final conditions in the official notification."
        )
    else:
        final_status = "Eligible"
        summary = (
            f"All {len(satisfied_conditions)} deterministic eligibility rules matched ({', '.join(satisfied_conditions)}). "
            "Final verification and selection belong strictly to the recruiting authority."
        )

    return {
        "government_job_id": gov_job.id,
        "status": final_status,
        "summary_explanation": summary,
        "checks": checks,
        "satisfied_conditions": satisfied_conditions,
        "failed_conditions": failed_conditions,
        "missing_conditions": missing_conditions,
        "manual_conditions": manual_conditions,
        "rules_applied": rules_applied,
        "disclaimer": (
            "Disclaimer: Deterministic rule check based on stored official notification parameters. "
            "Does not guarantee eligibility or selection. Verify the official recruitment notification before applying."
        ),
    }
