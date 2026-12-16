# AI-Based Skill Gap Analyzer and Job Eligibility Recommendation System

**M.Sc Computer Science Final-Year Project**

A full-stack, responsive Flask + SQLAlchemy + MySQL web application that extracts candidate details and normalized technical skills from PDF/DOCX resumes, evaluates private-sector compatibility using a weighted + TF-IDF Cosine Similarity engine, checks government recruitment eligibility using a deterministic Python rule engine, visualizes skill gaps with Chart.js, simulates What-If skill improvements, generates AI career roadmaps, and exports ReportLab PDF reports.

---

## Key Features

- **NLP Resume Analyzer (PDF & DOCX)**: Real text extraction via **PyMuPDF** and **python-docx** with synonym normalization (`Python Programming → Python`, `JS → JavaScript`, `Structured Query Language → SQL`, `Machine Learning → ML`) and a verification screen where missing details are requested rather than invented.
- **Private Job Matching Engine**: Configurable weighted scoring (Education 25%, Programming Languages 30%, Technical Skills 25%, Projects & Experience 15%, Certifications 5%) + Scikit-learn **TF-IDF Cosine Similarity**, with strict enforcement of mandatory qualifications.
- **Deterministic Government Eligibility Engine**: Rule-based evaluation (no AI guesses) checking qualification, exact age on notification cutoff date, category relaxation, community/educational certificates, and admin-configured rules. Outputs `Potentially Eligible`, `Not Eligible`, `More Information Required`, or `Manual Verification Required`.
- **Skill Gap Analyzer & What-If Simulator**: Interactive Chart.js visualizations, missing-skill learning resources, and safe What-If simulation requiring explicit user confirmation before updating the verified profile.
- **AI Career Roadmap**: Hybrid Google Gemini API (optional, server-side only) with a complete local rule-based fallback.
- **Side-by-Side Job Comparison, Career Progress Tracker & PDF Reports**: Compare 2–3 jobs, track readiness trends over time, and download ReportLab PDF career reports.
- **Role-Based Admin Console**: Manage private jobs, government notifications, eligibility rules, companies, skills, synonyms, qualifications, global notifications, and user accounts.

---

## Project Structure

```text
skill_gap_analyzer/
├── app/
│   ├── __init__.py
│   ├── extensions.py
│   ├── models/          # SQLAlchemy ORM models (23 normalized tables)
│   ├── routes/          # Flask Blueprints (main, auth, user, resume, jobs, admin, api)
│   ├── services/        # Resume parser, NLP skill extractor, matching, eligibility, PDF, seed
│   ├── ai/              # Career roadmap recommender (Gemini optional + local fallback)
│   ├── utils/           # RBAC decorators & file/input validators
│   ├── templates/       # 28+ responsive Bootstrap 5 Jinja2 pages
│   └── static/          # CSS, JS helpers
├── database/
│   └── schema.sql       # Full MySQL 8.0 DDL schema
├── docs/
│   └── PROJECT_DOCUMENTATION.md
├── migrations/          # Flask-Migrate Alembic migrations
├── sample_resumes/      # Ready-to-test sample PDF & DOCX resumes
├── tests/               # Pytest automated test suite
├── config.py
├── run.py
├── seed.py
├── requirements.txt
└── .env.example
```

---

## Setup & Installation (Windows / VS Code)

### 1. Open Project in VS Code
Open the folder:
```text
C:\Users\HP\Desktop\skill_gap_analyzer
```

### 2. Activate Virtual Environment (or Create One)
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env`:
```powershell
Copy-Item .env.example .env
```

- **Zero-config local run (SQLite fallback)**: Works out-of-the-box using `DATABASE_URL=sqlite:///skill_gap_dev.db`.
- **MySQL 8.0 Setup (Production / Project Submission)**:
  1. Start MySQL Server (MySQL Installer or XAMPP).
  2. Run the schema script in MySQL Workbench or CLI:
     ```sql
     SOURCE C:/Users/HP/Desktop/skill_gap_analyzer/database/schema.sql;
     ```
  3. Update `.env`:
     ```env
     DATABASE_URL=mysql+pymysql://root:YOUR_MYSQL_PASSWORD@localhost:3306/skill_gap_db
     ```
  4. Apply migrations and seed demo data:
     ```powershell
     $env:FLASK_APP="run.py"
     flask db upgrade
     python seed.py
     ```
- **Optional Gemini API**: Set `GEMINI_API_KEY=your_key` inside `.env`. If blank, the local rule-based recommender runs automatically.

---

## Running the Application

```powershell
.\.venv\Scripts\python.exe run.py
```
Open your browser to: **http://127.0.0.1:5000**

### Demo Credentials
- **Candidate Account**: `arun.kumar@student.demo` / `User@123`
- **Administrator Account**: `admin@skillgap.demo` / `Admin@123`

> **Demo Data Disclaimer**: Pre-seeded companies, 20 private job roles, and 15 government notifications are explicitly labeled **DEMO DATA** for academic demonstration.

---

## Running Automated Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
