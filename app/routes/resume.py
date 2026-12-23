import logging
import os
from datetime import datetime, timezone
from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from werkzeug.utils import secure_filename
from app.extensions import db
from app.models import (
    Certification,
    Education,
    GovernmentJob,
    PrivateJob,
    Project,
    Resume,
    Skill,
    UserProfile,
    UserSkill,
    WorkExperience,
)
from app.services.confidence_engine import evaluate_extraction_confidence
from app.services.eligibility_engine import evaluate_government_eligibility
from app.services.matching_engine import evaluate_private_job_match
from app.services.resume_parser import parse_resume
from app.services.skill_extractor import SKILL_CATEGORIES, SkillExtractor
from app.utils.validators import generate_safe_stored_filename, validate_resume_file

logger = logging.getLogger(__name__)
resume_bp = Blueprint("resume", __name__, url_prefix="/resume")


def _strip_nul_bytes(value):
    """Remove NUL (0x00) characters recursively so PostgreSQL TEXT/JSON inserts never crash."""
    if isinstance(value, str):
        return value.replace("\x00", "")
    if isinstance(value, list):
        return [_strip_nul_bytes(v) for v in value]
    if isinstance(value, dict):
        return {k: _strip_nul_bytes(v) for k, v in value.items()}
    return value


@resume_bp.route("/upload", methods=["GET", "POST"])
@login_required
def upload():
    if request.method == "POST":
        uploaded = request.files.get("resume_file")
        max_bytes = current_app.config.get("MAX_CONTENT_LENGTH", 5 * 1024 * 1024)
        is_valid, ext, error_msg = validate_resume_file(uploaded, max_bytes=max_bytes)

        if not is_valid:
            flash(error_msg, "danger")
            return redirect(url_for("resume.upload"))

        upload_folder = current_app.config["UPLOAD_FOLDER"]
        os.makedirs(upload_folder, exist_ok=True)
        stored_name = generate_safe_stored_filename(current_user.id, uploaded.filename, fallback_ext=ext)
        save_path = os.path.join(upload_folder, stored_name)
        uploaded.save(save_path)
        file_size = os.path.getsize(save_path)

        try:
            extractor = SkillExtractor.from_database()
            parsed = parse_resume(save_path, ext, skill_extractor=extractor)
        except Exception as exc:
            logger.exception("Resume parsing failed for user %s (%s)", current_user.id, uploaded.filename)
            if os.path.exists(save_path):
                os.remove(save_path)
            flash(f"Could not extract text from the uploaded file: {exc}", "danger")
            return redirect(url_for("resume.upload"))

        raw_text = _strip_nul_bytes(parsed.pop("raw_text", ""))
        parsed = _strip_nul_bytes(parsed)
        orig_clean = secure_filename((uploaded.filename or "").strip())
        if not orig_clean or "." not in orig_clean:
            orig_clean = f"resume.{ext}"

        try:
            resume_rec = Resume(
                user_id=current_user.id,
                original_filename=orig_clean[:255],
                stored_filename=stored_name,
                file_type=ext.upper(),
                file_size_bytes=file_size,
                extracted_text=raw_text,
                is_active=True,
            )
            resume_rec.set_extracted_data(parsed)
            db.session.add(resume_rec)
            db.session.commit()
        except Exception as exc:
            db.session.rollback()
            logger.exception("Failed saving resume record for user %s", current_user.id)
            if os.path.exists(save_path):
                try:
                    os.remove(save_path)
                except OSError:
                    pass
            flash(f"Unable to save analyzed resume: {exc}", "danger")
            return redirect(url_for("resume.upload"))

        flash("Resume uploaded and analyzed! Review extraction confidence and verify skills below.", "success")
        return redirect(url_for("resume.results", resume_id=resume_rec.id))

    existing_resumes = Resume.query.filter_by(user_id=current_user.id).order_by(Resume.uploaded_at.desc()).all()
    return render_template("resume/upload.html", existing_resumes=existing_resumes)


def _normalize_extracted_for_view(extracted: dict) -> dict:
    """Ensure backward compatibility with older stored Resume JSON payloads."""
    data = dict(extracted or {})
    data.setdefault("programming_languages", [])
    data.setdefault("frameworks", [])
    data.setdefault("database_skills", [])
    data.setdefault("technical_skills", [])
    data.setdefault("soft_skills", [])
    data.setdefault("domain_skills", [])
    data.setdefault("all_skills", [])
    data.setdefault("matched_synonyms", [])
    data.setdefault("skill_details", [])
    data.setdefault("skill_records", [])
    data.setdefault("languages", [])
    data.setdefault("missing_fields", [])

    # Backfill skill_records if viewing legacy extracted JSON
    if not data["skill_records"] and (data["all_skills"] or data["soft_skills"]):
        records = []
        for s in data["programming_languages"]:
            records.append({"original": s, "normalized": s, "category": "Programming Language", "source": "Directly mentioned in resume", "evidence": "Skills section", "confidence": "High Confidence", "status": "Pending Verification", "is_certificate_only": False})
        for s in data["frameworks"]:
            records.append({"original": s, "normalized": s, "category": "Framework", "source": "Directly mentioned in resume", "evidence": "Skills section", "confidence": "High Confidence", "status": "Pending Verification", "is_certificate_only": False})
        for s in data["database_skills"]:
            records.append({"original": s, "normalized": s, "category": "Database", "source": "Directly mentioned in resume", "evidence": "Skills section", "confidence": "High Confidence", "status": "Pending Verification", "is_certificate_only": False})
        for s in data["technical_skills"]:
            records.append({"original": s, "normalized": s, "category": "Technical Skill", "source": "Directly mentioned in resume", "evidence": "Skills section", "confidence": "High Confidence", "status": "Pending Verification", "is_certificate_only": False})
        for s in data["soft_skills"]:
            records.append({"original": s, "normalized": s, "category": "Soft Skill", "source": "Directly mentioned in resume", "evidence": "Skills/Summary", "confidence": "Medium Confidence", "status": "Pending Verification", "is_certificate_only": False})
        data["skill_records"] = records

    edus = []
    for item in data.get("educational_qualifications") or []:
        if isinstance(item, dict):
            edus.append({
                "degree": item.get("degree") or item.get("canonical_degree") or "",
                "canonical_degree": item.get("canonical_degree") or item.get("degree") or "",
                "institution": item.get("institution") or "",
                "start_year": item.get("start_year"),
                "end_year": item.get("end_year"),
                "percentage_or_cgpa": item.get("percentage_or_cgpa") or "",
                "status": item.get("status") or "Completed",
            })
    data["educational_qualifications"] = edus

    projs = []
    for item in data.get("projects") or []:
        if isinstance(item, dict):
            projs.append(item)
        else:
            projs.append({"title": str(item), "description": None, "technologies": [], "project_type": "Academic"})
    data["projects"] = projs

    certs = []
    for item in data.get("certifications") or []:
        if isinstance(item, dict):
            certs.append(item)
        else:
            certs.append({"name": str(item), "issuer": None, "training_type": "Certification", "date_or_duration": None})
    data["certifications"] = certs

    exps = []
    for item in data.get("work_experience") or []:
        if isinstance(item, dict):
            exps.append(item)
        else:
            exps.append({"role_title": str(item)})
    data["work_experience"] = exps
    if not exps and not data.get("experience_status"):
        data["experience_status"] = "Not mentioned in resume"

    if not data.get("confidence"):
        sections_present = {
            "header_banner": bool(data.get("full_name")),
            "personal_details": bool(data.get("date_of_birth") or data.get("address")),
            "contact": bool(data.get("email") or data.get("phone")),
            "education": bool(edus),
            "skills": bool(data.get("all_skills")),
            "projects": bool(projs),
            "certifications": bool(certs),
            "experience": bool(exps),
            "languages": bool(data.get("languages")),
        }
        data["confidence"] = evaluate_extraction_confidence(data, sections_present, ocr_used=bool(data.get("ocr_used")))

    return data


@resume_bp.route("/results")
@resume_bp.route("/results/<int:resume_id>", methods=["GET", "POST"])
@login_required
def results(resume_id=None):
    if resume_id is None:
        latest = Resume.query.filter_by(user_id=current_user.id).order_by(Resume.uploaded_at.desc()).first()
        if not latest:
            flash("Please upload a resume first to view analysis results.", "info")
            return redirect(url_for("resume.upload"))
        return redirect(url_for("resume.results", resume_id=latest.id))

    resume_rec = Resume.query.filter_by(id=resume_id, user_id=current_user.id).first_or_404()
    extracted = _normalize_extracted_for_view(resume_rec.get_extracted_data())
    verified_state = resume_rec.get_verified_data()

    if request.method == "POST":
        # 1. Collect interactive Skill Verification table rows (preserving original extracted_json untouched!)
        names = request.form.getlist("skill_name[]")
        cats = request.form.getlist("skill_category[]")
        statuses = request.form.getlist("skill_status[]")
        sources = request.form.getlist("skill_source[]")
        evidences = request.form.getlist("skill_evidence[]")
        confs = request.form.getlist("skill_confidence[]")
        originals = request.form.getlist("skill_original[]")
        delete_flags = set(request.form.getlist("skill_delete_idx"))

        extractor = SkillExtractor.from_database()
        reviewed_skills: list[dict] = []
        seen_names: dict[str, int] = {}

        for idx, raw_name in enumerate(names):
            if str(idx) in delete_flags:
                continue
            clean_name = (raw_name or "").strip()
            if not clean_name:
                continue
            cat = cats[idx] if idx < len(cats) and cats[idx] in SKILL_CATEGORIES else "Technical Skill"
            status = statuses[idx] if idx < len(statuses) and statuses[idx] in {"Verified", "Pending Verification", "Rejected"} else "Pending Verification"
            src = sources[idx] if idx < len(sources) else "Directly mentioned in resume"
            ev = evidences[idx] if idx < len(evidences) else ""
            cf = confs[idx] if idx < len(confs) else "Medium Confidence"
            orig = originals[idx] if idx < len(originals) else clean_name

            key = clean_name.lower()
            entry = {
                "original": orig,
                "normalized": clean_name,
                "category": cat,
                "status": status,
                "source": src,
                "evidence": ev,
                "confidence": cf,
            }
            # Remove duplicate skills, preferring Verified > Pending > Rejected
            prio = {"Verified": 3, "Pending Verification": 2, "Rejected": 1}
            if key in seen_names:
                existing_idx = seen_names[key]
                if prio.get(status, 0) > prio.get(reviewed_skills[existing_idx]["status"], 0):
                    reviewed_skills[existing_idx] = entry
            else:
                seen_names[key] = len(reviewed_skills)
                reviewed_skills.append(entry)

        # Optional "Add Missing Skill" inline entry
        new_sk_name = (request.form.get("new_skill_name") or "").strip()
        new_sk_cat = request.form.get("new_skill_category") or "Technical Skill"
        if new_sk_name:
            for tok in [t.strip() for t in new_sk_name.split(",") if t.strip()]:
                norm = extractor.normalize_skill(tok)
                canon_n = norm[0] if norm else tok
                canon_c = new_sk_cat if new_sk_cat in SKILL_CATEGORIES else (norm[1] if norm else "Technical Skill")
                if canon_n.lower() not in seen_names:
                    seen_names[canon_n.lower()] = len(reviewed_skills)
                    reviewed_skills.append({
                        "original": tok,
                        "normalized": canon_n,
                        "category": canon_c,
                        "status": "Verified",
                        "source": "Added manually by candidate",
                        "evidence": "Manual user entry during skill verification",
                        "confidence": "High Confidence",
                    })

        # 2. Check field-level rejection decisions for low-confidence fields
        rejected_fields = {
            fname
            for fname in extracted.get("confidence", {}).get("fields", {}).keys()
            if request.form.get(f"field_decision_{fname}") == "reject"
        }

        profile = current_user.profile
        if not profile:
            profile = UserProfile(user_id=current_user.id)
            db.session.add(profile)

        if "Full Name" not in rejected_fields:
            full_name = (request.form.get("full_name") or "").strip()
            if full_name:
                current_user.full_name = full_name

        if "Phone Number" not in rejected_fields:
            phone_val = (request.form.get("phone") or "").strip()
            if phone_val:
                profile.phone = phone_val

        if "Date of Birth" not in rejected_fields:
            dob_str = (request.form.get("date_of_birth") or "").strip()
            if dob_str:
                try:
                    profile.date_of_birth = datetime.strptime(dob_str, "%Y-%m-%d").date()
                except ValueError:
                    pass

        profile.address = (request.form.get("address") or "").strip() or profile.address
        profile.location = (request.form.get("location") or "").strip() or profile.location
        profile.linkedin_url = (request.form.get("linkedin_profile") or "").strip() or profile.linkedin_url
        profile.github_url = (request.form.get("github_profile") or "").strip() or profile.github_url
        if "Human Languages" not in rejected_fields:
            langs_val = (request.form.get("languages_csv") or "").strip()
            if langs_val:
                profile.languages_known = langs_val

        if "Education" not in rejected_fields:
            qual_val = (request.form.get("highest_qualification") or "").strip()
            if qual_val:
                profile.highest_qualification = qual_val
            col_val = (request.form.get("college_university") or "").strip()
            if col_val:
                profile.college_university = col_val
            gy_str = (request.form.get("graduation_year") or "").strip()
            if gy_str.isdigit():
                profile.graduation_year = int(gy_str)

            edu_lines = [ln.strip() for ln in (request.form.get("education_lines") or "").splitlines() if ln.strip()]
            if edu_lines:
                Education.query.filter_by(user_id=current_user.id).delete()
                for eline in edu_lines:
                    parts = [p.strip() for p in eline.split("|")]
                    deg = parts[0] if len(parts) > 0 else ""
                    inst = parts[1] if len(parts) > 1 else None
                    yr_part = parts[2] if len(parts) > 2 else ""
                    score = parts[3] if len(parts) > 3 else None
                    status = parts[4] if len(parts) > 4 else "Completed"
                    s_yr, e_yr = None, None
                    if "-" in yr_part or "–" in yr_part:
                        y_tokens = [y.strip() for y in yr_part.replace("–", "-").split("-")]
                        s_yr = int(y_tokens[0]) if y_tokens[0].isdigit() else None
                        e_yr = int(y_tokens[1]) if len(y_tokens) > 1 and y_tokens[1].isdigit() else None
                    elif yr_part.isdigit():
                        e_yr = int(yr_part)
                    if deg:
                        db.session.add(
                            Education(
                                user_id=current_user.id,
                                degree=deg[:150],
                                institution=inst[:200] if inst else None,
                                start_year=s_yr,
                                graduation_year=e_yr,
                                percentage_or_cgpa=score[:30] if score else None,
                                status=status[:30] if status else "Completed",
                                is_verified=True,
                            )
                        )

        if "Work Experience" not in rejected_fields:
            try:
                profile.total_experience_years = max(0.0, float(request.form.get("experience_years") or 0.0))
            except ValueError:
                pass
            exp_lines = [
                ln.strip()
                for ln in (request.form.get("experience_text") or "").splitlines()
                if ln.strip() and ln.strip().lower() != "not mentioned in resume"
            ]
            if exp_lines or request.form.get("experience_text") is not None:
                WorkExperience.query.filter_by(user_id=current_user.id).delete()
                for e_line in exp_lines:
                    db.session.add(
                        WorkExperience(
                            user_id=current_user.id,
                            role_title=e_line[:180],
                            years=profile.total_experience_years,
                        )
                    )

        profile.category = request.form.get("category") or profile.category or "General"
        if request.form.get("gender") is not None:
            profile.gender = (request.form.get("gender") or "").strip() or None
        if "has_ncl_certificate" in request.form:
            profile.has_ncl_certificate = True
        profile.is_verified = True

        # 3. ONLY approved ('Verified') skills enter the verified UserSkill profile!
        approved_skills = [s for s in reviewed_skills if s["status"] == "Verified"]
        if request.form.get("replace_skills") == "1":
            UserSkill.query.filter_by(user_id=current_user.id).delete()

        for sk_item in approved_skills:
            skill_obj = Skill.query.filter(Skill.name.ilike(sk_item["normalized"])).first()
            if not skill_obj:
                skill_obj = Skill(name=sk_item["normalized"], category=sk_item["category"], is_active=True)
                db.session.add(skill_obj)
                db.session.flush()
            else:
                # Allow user category override if skill is not locked by core jobs
                if sk_item["category"] in SKILL_CATEGORIES and skill_obj.category == "Technical Skill" and sk_item["category"] != "Technical Skill":
                    skill_obj.category = sk_item["category"]

            existing_us = UserSkill.query.filter_by(user_id=current_user.id, skill_id=skill_obj.id).first()
            if existing_us:
                existing_us.is_verified = True
                existing_us.verification_status = "Verified"
                existing_us.source = sk_item["source"][:80]
                existing_us.evidence_text = (sk_item["evidence"] or "")[:300]
                existing_us.confidence_level = (sk_item["confidence"] or "High").replace(" Confidence", "")
            else:
                db.session.add(
                    UserSkill(
                        user_id=current_user.id,
                        skill_id=skill_obj.id,
                        proficiency="Intermediate",
                        source=sk_item["source"][:80],
                        is_verified=True,
                        verification_status="Verified",
                        evidence_text=(sk_item["evidence"] or "")[:300],
                        confidence_level=(sk_item["confidence"] or "High").replace(" Confidence", ""),
                    )
                )

        # 4. Sync projects & certifications (unless explicitly rejected)
        if "Projects" not in rejected_fields:
            proj_lines = [ln.strip() for ln in (request.form.get("projects_text") or "").splitlines() if ln.strip()]
            Project.query.filter_by(user_id=current_user.id).delete()
            for p_line in proj_lines:
                parts = [p.strip() for p in p_line.split("|")]
                db.session.add(
                    Project(
                        user_id=current_user.id,
                        title=parts[0][:200],
                        project_type=parts[1][:40] if len(parts) > 1 and parts[1] else "Academic",
                        technologies=parts[2][:255] if len(parts) > 2 else None,
                        description=parts[3] if len(parts) > 3 else None,
                    )
                )

        if "Certifications" not in rejected_fields:
            cert_lines = [ln.strip() for ln in (request.form.get("certifications_text") or "").splitlines() if ln.strip()]
            Certification.query.filter_by(user_id=current_user.id).delete()
            for c_line in cert_lines:
                parts = [p.strip() for p in c_line.split("|")]
                db.session.add(
                    Certification(
                        user_id=current_user.id,
                        title=parts[0][:200],
                        issuer=parts[1][:180] if len(parts) > 1 and parts[1] else None,
                        training_type=parts[2][:80] if len(parts) > 2 and parts[2] else "Certification",
                        duration_or_date=parts[3][:100] if len(parts) > 3 and parts[3] else None,
                    )
                )

        # Persist user's verified review snapshot separately from immutable extracted_json
        resume_rec.set_verified_data({
            "reviewed_at": datetime.now(timezone.utc).isoformat(),
            "skills": reviewed_skills,
            "rejected_fields": sorted(rejected_fields),
            "full_name": current_user.full_name,
            "highest_qualification": profile.highest_qualification,
        })
        db.session.commit()

        action_btn = request.form.get("save_action", "save_stay")
        flash(
            f"Saved {len(approved_skills)} Verified skill(s) to your profile "
            f"({sum(1 for s in reviewed_skills if s['status'] == 'Pending Verification')} pending, "
            f"{sum(1 for s in reviewed_skills if s['status'] == 'Rejected')} rejected).",
            "success",
        )
        if action_btn == "save_and_match":
            return redirect(url_for("resume.job_analysis"))
        return redirect(url_for("resume.results", resume_id=resume_rec.id))

    skill_review_list = verified_state.get("skills") or extracted.get("skill_records", [])
    all_db_skills = Skill.query.filter_by(is_active=True).order_by(Skill.name).all()
    return render_template(
        "resume/results.html",
        resume=resume_rec,
        extracted=extracted,
        verified_state=verified_state,
        skill_review_list=skill_review_list,
        skill_categories=SKILL_CATEGORIES,
        all_db_skills=all_db_skills,
    )


@resume_bp.route("/job-analysis")
@login_required
def job_analysis():
    """
    Post-resume dual-section results page keeping Private Job Matching
    and Government Job Eligibility completely separated.
    """
    # 1. Private Job Matching (7-factor ordered evaluation)
    open_private = PrivateJob.query.filter_by(vacancy_status="Open").order_by(PrivateJob.posted_date.desc()).all()
    weights = current_app.config.get("MATCH_WEIGHTS")
    private_results = []
    for pjob in open_private:
        res = evaluate_private_job_match(current_user, pjob, weights=weights)
        private_results.append({"job": pjob, "res": res})
    private_results.sort(key=lambda x: x["res"]["match_score"], reverse=True)

    # 2. Government Job Eligibility (strictly educational qual + official rules only)
    active_gov = (
        GovernmentJob.query.filter_by(is_archived=False, verification_status="Confirmed")
        .order_by(GovernmentJob.application_last_date.asc())
        .all()
    )
    gov_eligible = []
    gov_potentially = []
    gov_not_eligible = []
    for gjob in active_gov:
        ev = evaluate_government_eligibility(current_user, gjob)
        entry = {"job": gjob, "elig": ev}
        if ev["status"] == "Eligible":
            gov_eligible.append(entry)
        elif ev["status"] in ("Potentially Eligible", "Manual Verification Required", "Needs More Information"):
            gov_potentially.append(entry)
        else:
            gov_not_eligible.append(entry)

    latest_resume = Resume.query.filter_by(user_id=current_user.id).order_by(Resume.uploaded_at.desc()).first()
    return render_template(
        "resume/job_analysis.html",
        latest_resume=latest_resume,
        private_results=private_results,
        gov_eligible=gov_eligible,
        gov_potentially=gov_potentially,
        gov_not_eligible=gov_not_eligible,
    )


@resume_bp.route("/delete/<int:resume_id>", methods=["POST"])
@login_required
def delete(resume_id):
    resume_rec = Resume.query.filter_by(id=resume_id, user_id=current_user.id).first_or_404()
    file_path = os.path.join(current_app.config["UPLOAD_FOLDER"], resume_rec.stored_filename)
    if os.path.exists(file_path):
        try:
            os.remove(file_path)
        except OSError:
            pass
    db.session.delete(resume_rec)
    db.session.commit()
    flash("Resume deleted permanently from storage and database.", "info")
    return redirect(url_for("resume.upload"))
