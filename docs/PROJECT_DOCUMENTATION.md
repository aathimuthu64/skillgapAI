# Project Documentation — AI-Based Skill Gap Analyzer and Job Eligibility Recommendation System

## 1. Abstract
Graduating students and early-career professionals often face difficulty identifying exact technical skill deficiencies for private-sector roles and verifying multi-condition eligibility criteria in government recruitment notifications. This project presents an **AI-Based Skill Gap Analyzer and Job Eligibility Recommendation System** built using Python, Flask, SQLAlchemy, MySQL, Scikit-learn, PyMuPDF, python-docx, Bootstrap 5, Chart.js, and ReportLab. Users upload resumes in PDF or DOCX format; the system extracts academic qualifications, programming languages, technical skills (with NLP synonym normalization), projects, certifications, and experience without fabricating missing fields. For private-sector roles, a configurable weighted scoring model combined with TF-IDF cosine similarity ranks opportunities while enforcing mandatory requirements separately. For government posts, a transparent deterministic rule engine verifies qualification, age on notification cutoff dates, category relaxations, and certificate declarations. The platform further delivers interactive skill gap charts, a What-If skill improvement simulator, personalized career roadmaps (with optional Gemini API enhancement and local rule-based fallback), side-by-side job comparisons, progress tracking, and downloadable PDF reports.

---

## 2. Existing System vs. Proposed System

| Dimension | Existing System | Proposed System |
| :--- | :--- | :--- |
| **Resume Evaluation** | Manual reading or opaque ATS keyword filtering with no feedback to candidates. | Automated PDF/DOCX extraction with synonym normalization and interactive user verification. |
| **Private vs. Government Jobs** | Separate portals; users manually cross-check complex government age/category rules. | Unified dual-sector platform with weighted private matching and a deterministic government rule engine. |
| **Skill Gap Clarity** | Job portals rarely tell candidates *which* skills are missing or how to learn them. | Visual Chart.js skill gap breakdown paired with curated learning resources and project suggestions. |
| **Explainability** | Black-box match scores without reason. | Criterion-by-criterion breakdown, official source URLs, last-verified dates, and rule explanations. |
| **Career Planning** | Static listings with no improvement simulation. | What-If Skill Simulator, Job Comparison (up to 3 roles), Career Progress Tracker, and PDF Export. |

---

## 3. Project Architecture Diagram

```mermaid
flowchart TD
    U["Candidate / Administrator Browser (Bootstrap 5 + Chart.js)"] -->|"HTTPS / Forms / REST"| FL["Flask App & Blueprints (Auth, User, Resume, Jobs, Admin, API)"]
    FL -->|"PDF / DOCX"| RP["Resume Parser (PyMuPDF & python-docx)"]
    RP -->|"Raw Text"| SE["NLP Skill Extractor & Synonym Normalizer"]
    FL --> PM["Private Job Matching Engine (Weighted + TF-IDF Cosine Similarity)"]
    FL --> GE["Deterministic Government Eligibility Engine"]
    FL --> SG["Skill Gap & What-If Simulator"]
    FL --> AI["AI Career Recommender (Local Rule Engine + Optional Gemini API)"]
    FL --> PDF["ReportLab PDF Generator"]
    FL <-->|"SQLAlchemy ORM"| DB[("MySQL 8.0 / SQLite Database")]
```

---

## 4. Database ER Diagram

```mermaid
erDiagram
    USERS ||--o| USER_PROFILES : has
    USERS ||--o{ RESUMES : uploads
    USERS ||--o{ USER_SKILLS : possesses
    USERS ||--o{ JOB_MATCHES : receives
    USERS ||--o{ ELIGIBILITY_RESULTS : checks
    USERS ||--o{ SKILL_GAP_REPORTS : tracks
    USERS ||--o{ SAVED_JOBS : bookmarks
    SKILLS ||--o{ SKILL_SYNONYMS : maps
    SKILLS ||--o{ USER_SKILLS : referenced_in
    SKILLS ||--o{ LEARNING_RESOURCES : taught_by
    COMPANIES ||--o{ PRIVATE_JOBS : posts
    PRIVATE_JOBS ||--o{ JOB_REQUIRED_SKILLS : requires
    GOVERNMENT_JOBS ||--o{ JOB_REQUIRED_SKILLS : requires
    GOVERNMENT_JOBS ||--o{ GOVERNMENT_ELIGIBILITY_RULES : enforces
```

---

## 5. Module Descriptions

1. **Authentication & RBAC Module (`auth.py`, `decorators.py`)**: Handles candidate registration, Werkzeug password hashing, Flask-Login session management, CSRF protection, and `@admin_required` isolation.
2. **Resume Analyzer Module (`resume_parser.py`, `skill_extractor.py`)**: Validates file extension, 5 MB limit, and binary magic bytes (`%PDF`, `PK\x03\x04`), extracts text via PyMuPDF / python-docx, normalizes synonyms using database-backed mappings, and allows user correction of missing/extracted fields.
3. **Private Job Matching Engine (`matching_engine.py`)**: Computes configurable weighted scores (Education 25%, Languages 30%, Technical Skills 25%, Projects/Experience 15%, Certifications 5%) alongside TF-IDF cosine similarity while blocking failed mandatory qualifications from achieving high-match categories.
4. **Deterministic Government Eligibility Engine (`eligibility_engine.py`)**: Pure Python rule engine checking qualification, exact age on cutoff date, category relaxation, certificates, experience, and admin-defined rules without AI hallucination.
5. **Skill Gap & What-If Simulator (`skill_gap_service.py`)**: Calculates skill match percentage, prepares Chart.js data, maps missing skills to learning resources, and lets candidates preview score gains before confirming profile updates.
6. **AI Career Roadmap Module (`recommender.py`)**: Suggests target career tracks, languages, technical skills, practice projects, and an 8-week learning plan with optional Gemini API integration and local fallback.
7. **Admin Management Console (`admin.py`)**: Full CRUD for private jobs, government notifications, eligibility rules, companies, skills, synonyms, qualifications, global alerts, and user accounts with audit logging.
8. **Reporting & Progress Module (`report_service.py`, `user.py`)**: Tracks historical skill match trends and exports formatted ReportLab PDF career reports.

---

## 6. Software and Hardware Requirements

### Software Requirements
- **Operating System**: Windows 10/11 (64-bit), Linux, or macOS
- **Language & Runtime**: Python 3.10+ (tested on Python 3.13.1)
- **Web Framework**: Flask 3.1.3, Flask-SQLAlchemy, Flask-Migrate, Flask-Login, Flask-WTF
- **Database**: MySQL 8.0+ (with PyMySQL / mysql-connector-python) or SQLite for zero-config local dev
- **AI / NLP & Parsing**: Scikit-learn, PyMuPDF, python-docx, ReportLab, optional `google-generativeai`
- **IDE & Browser**: VS Code, Chrome / Edge / Firefox

### Hardware Requirements (Minimum)
- **Processor**: Intel Core i3 / AMD Ryzen 3 or higher
- **RAM**: 4 GB (8 GB recommended)
- **Storage**: 1 GB free disk space

---

## 7. Future Enhancements
- Integration with verified public RSS/API job feeds approved by administrators.
- Multilingual resume parsing (regional language support) and OCR support for scanned image PDFs.
- Interactive mock interview question generator tailored to each user's missing skills.
- Automated email/SMS digest alerts for newly added high-match vacancies.

---

## 8. Conclusion
The **AI-Based Skill Gap Analyzer and Job Eligibility Recommendation System** demonstrates how explainable NLP, weighted multi-criteria matching, and deterministic rule engines can work together in a single full-stack platform. By separating probabilistic private-sector matching from strict deterministic government rule verification—and giving candidates actionable upskilling plans—the system serves as a practical, transparent career readiness assistant.
