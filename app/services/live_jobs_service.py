import html
import re
from datetime import date, datetime, timezone
import requests
from app.extensions import db
from app.models import Company, JobRequiredSkill, PrivateJob, Skill
from app.services.skill_extractor import SkillExtractor

TAG_RE = re.compile(r"<[^>]+>")


def _clean_html(raw: str, max_len: int = 1200) -> str:
    if not raw:
        return ""
    text = html.unescape(TAG_RE.sub(" ", raw))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_len]


def _infer_qualification(title: str, desc: str) -> str:
    combined = f"{title} {desc}".lower()
    if any(k in combined for k in ["phd", "ph.d", "research scientist"]):
        return "M.Sc / M.Tech / Ph.D in Computer Science or Related Field"
    if any(k in combined for k in ["master", "m.sc", "m.tech", "mca", "ml ", "machine learning", "data scientist"]):
        return "B.Tech / B.Sc / M.Sc / MCA in Computer Science or IT"
    return "B.Tech / B.E / B.Sc / BCA / M.Sc in Computer Science or Equivalent"


def _infer_experience(title: str, desc: str) -> float:
    combined = f"{title} {desc}".lower()
    if any(k in combined for k in ["intern", "trainee", "fresher", "entry level", "graduate", "junior"]):
        return 0.0
    m = re.search(r"(\d+)\s*\+?\s*years?\s+(?:of\s+)?experience", combined)
    if m:
        return min(float(m.group(1)), 10.0)
    if "senior" in combined or "lead" in combined or "staff" in combined:
        return 4.0
    return 1.0


def _infer_category(title: str, raw_cat: str) -> str:
    t = title.lower()
    if any(k in t for k in ["data", "analyst", "bi ", "analytics"]):
        return "Data & Analytics"
    if any(k in t for k in ["ai", "ml", "machine learning", "nlp"]):
        return "AI & Machine Learning"
    if any(k in t for k in ["devops", "cloud", "sre", "platform", "kubernetes"]):
        return "Cloud & DevOps"
    if any(k in t for k in ["security", "cyber"]):
        return "Cybersecurity"
    if any(k in t for k in ["frontend", "react", "ui"]):
        return "Frontend Development"
    if any(k in t for k in ["full stack", "fullstack"]):
        return "Full-Stack Development"
    return raw_cat or "Software Engineering"


def _ensure_skill(name: str, category: str = "Technical Skill") -> Skill:
    sk = Skill.query.filter(Skill.name.ilike(name)).first()
    if not sk:
        sk = Skill(name=name, category=category, description=f"{name} ({category})", is_active=True)
        db.session.add(sk)
        db.session.flush()
    return sk


def _upsert_live_job(
    job_code: str,
    company_name: str,
    title: str,
    description: str,
    location: str,
    job_type: str,
    salary_display: str,
    application_url: str,
    source_url: str,
    posted_date: date,
    category: str,
    extractor: SkillExtractor,
    extra_tags: list[str] | None = None,
) -> bool:
    if PrivateJob.query.filter_by(job_code=job_code).first():
        return False

    comp = Company.query.filter(Company.name.ilike(company_name)).first()
    if not comp:
        comp = Company(
            name=company_name[:180],
            industry=category,
            location=location[:150],
            website=source_url[:255],
            description=f"{company_name} — Live hiring organization.",
            is_demo_data=False,
            is_active=True,
        )
        db.session.add(comp)
        db.session.flush()

    text_for_skills = f"{title} {description} {' '.join(extra_tags or [])}"
    extracted = extractor.extract_skills(text_for_skills)
    langs = extracted["programming_languages"]
    all_skills = extracted["all_skills"]
    if not all_skills:
        all_skills = ["Python", "SQL", "Git"] if "data" in title.lower() else ["Python", "JavaScript", "Git"]

    job = PrivateJob(
        job_code=job_code,
        company_id=comp.id,
        title=title[:180],
        category=category[:100],
        description=description or f"Current opening for {title} at {company_name}.",
        required_qualification=_infer_qualification(title, description),
        required_languages=", ".join(langs) if langs else "Python / JavaScript / SQL",
        required_experience_years=_infer_experience(title, description),
        salary_min=None,
        salary_max=None,
        salary_display=(salary_display or "Competitive / Disclosed on Portal")[:100],
        location=location[:150] or "Remote",
        job_type=job_type if job_type in {"Full-Time", "Part-Time", "Internship", "Contract", "Remote", "Hybrid"} else "Full-Time",
        application_url=application_url[:500],
        source_url=source_url[:500],
        posted_date=posted_date,
        last_date=None,
        last_verified_date=date.today(),
        vacancy_status="Open",
        is_demo_data=False,
    )
    db.session.add(job)
    db.session.flush()

    for sk_name in all_skills[:10]:
        sk = _ensure_skill(sk_name)
        db.session.add(
            JobRequiredSkill(
                job_sector="private",
                private_job_id=job.id,
                skill_id=sk.id,
                is_mandatory=True,
            )
        )
    return True


def sync_live_private_jobs(limit_per_source: int = 12) -> dict:
    """
    Fetch real, active private-sector tech jobs from public JSON job feeds
    (Remotive & Arbeitnow) and store/update them in the database.
    """
    extractor = SkillExtractor.from_database()
    added_count = 0
    sources_used = []
    errors = []

    for rem_cat in ("software-dev", "data"):
        try:
            resp = requests.get(
                f"https://remotive.com/api/remote-jobs?category={rem_cat}&limit={limit_per_source}",
                timeout=12,
            )
            if resp.status_code == 200:
                payload = resp.json()
                sources_used.append(f"Remotive ({rem_cat})")
                for item in payload.get("jobs", [])[:limit_per_source]:
                    jid = f"REM-{item.get('id')}"
                    pub_raw = (item.get("publication_date") or "")[:10]
                    try:
                        pub_date = datetime.strptime(pub_raw, "%Y-%m-%d").date()
                    except ValueError:
                        pub_date = date.today()
                    clean_desc = _clean_html(item.get("description", ""))
                    if _upsert_live_job(
                        job_code=jid,
                        company_name=item.get("company_name") or "Hiring Partner",
                        title=item.get("title") or "Software Engineer",
                        description=clean_desc,
                        location=item.get("candidate_required_location") or "Remote / Worldwide",
                        job_type="Remote",
                        salary_display=item.get("salary") or "Competitive (See Official Listing)",
                        application_url=item.get("url") or "https://remotive.com",
                        source_url=item.get("url") or "https://remotive.com",
                        posted_date=pub_date,
                        category=_infer_category(item.get("title", ""), item.get("category", "")),
                        extractor=extractor,
                        extra_tags=item.get("tags") or [],
                    ):
                        added_count += 1
        except Exception as exc:
            errors.append(f"Remotive ({rem_cat}): {exc}")

    try:
        resp = requests.get("https://www.arbeitnow.com/api/job-board-api", timeout=12)
        if resp.status_code == 200:
            payload = resp.json()
            sources_used.append("Arbeitnow")
            tech_keywords = ("python", "developer", "engineer", "data", "software", "backend", "frontend", "ai", "ml", "cloud", "java", "devops", "analyst")
            matched_items = [
                it for it in payload.get("data", [])
                if any(k in (it.get("title", "") + " " + " ".join(it.get("tags") or [])).lower() for k in tech_keywords)
            ]
            for item in matched_items[:limit_per_source]:
                slug = (item.get("slug") or "")[-28:]
                jid = f"ARB-{slug}"
                ts = item.get("created_at")
                try:
                    pub_date = datetime.fromtimestamp(int(ts), tz=timezone.utc).date() if ts else date.today()
                    if pub_date > date.today():
                        pub_date = date.today()
                except Exception:
                    pub_date = date.today()
                clean_desc = _clean_html(item.get("description", ""))
                loc = item.get("location") or ("Remote" if item.get("remote") else "Europe / Hybrid")
                jtype = "Remote" if item.get("remote") else "Full-Time"
                if _upsert_live_job(
                    job_code=jid,
                    company_name=item.get("company_name") or "Tech Employer",
                    title=item.get("title") or "Software Engineer",
                    description=clean_desc,
                    location=loc,
                    job_type=jtype,
                    salary_display="Competitive (Verified on Portal)",
                    application_url=item.get("url") or "https://www.arbeitnow.com",
                    source_url=item.get("url") or "https://www.arbeitnow.com",
                    posted_date=pub_date,
                    category=_infer_category(item.get("title", ""), "Software Engineering"),
                    extractor=extractor,
                    extra_tags=item.get("tags") or [],
                ):
                    added_count += 1
    except Exception as exc:
        errors.append(f"Arbeitnow: {exc}")

    db.session.commit()
    return {
        "added": added_count,
        "sources": sources_used,
        "errors": errors,
    }
