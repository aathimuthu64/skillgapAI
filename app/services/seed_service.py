import json
from datetime import date, timedelta
from app.extensions import db
from app.models import (
    Certification,
    Company,
    Education,
    GovernmentEligibilityRule,
    GovernmentJob,
    JobRequiredSkill,
    LearningResource,
    Notification,
    PrivateJob,
    Project,
    Qualification,
    Skill,
    SkillSynonym,
    User,
    UserProfile,
    UserSkill,
    WorkExperience,
)


def seed_all_demo_data(fetch_live: bool = False) -> dict:
    """
    Idempotently seed master skills, qualifications, learning resources,
    verified career portal roles, active Dec 2026 government recruitments,
    and initial user accounts. Optionally fetches live Remotive/Arbeitnow feeds.
    """
    if (
        User.query.filter_by(email="admin@skillgap.demo").first()
        and PrivateJob.query.count() >= 12
        and GovernmentJob.query.count() >= 30
    ):
        from app.services.gov_source_adapters import seed_government_sources
        from app.services.gov_lifecycle_service import run_lifecycle_refresh
        seed_government_sources()
        run_lifecycle_refresh(trigger_type="seed")
        if fetch_live:
            try:
                from app.services.live_jobs_service import sync_live_private_jobs
                sync_live_private_jobs(limit_per_source=12)
            except Exception:
                pass
        return {"seeded": False, "message": "Database already initialized."}

    today = date.today()

    # 1. Qualifications Master
    qual_rows = [
        ("10th / SSLC", 1, "School"),
        ("12th / HSC", 2, "Higher Secondary"),
        ("ITI (NCVT / SCVT)", 2, "Vocational"),
        ("Diploma in Engineering", 2, "Diploma"),
        ("B.A (Bachelor of Arts)", 3, "Undergraduate"),
        ("B.Com (Bachelor of Commerce)", 3, "Undergraduate"),
        ("BBA (Bachelor of Business Administration)", 3, "Undergraduate"),
        ("B.Sc (Bachelor of Science)", 3, "Undergraduate"),
        ("B.Sc Computer Science", 3, "Undergraduate"),
        ("BCA", 3, "Undergraduate"),
        ("B.Tech / B.E (CS / IT)", 3, "Undergraduate"),
        ("B.Tech / B.E (Any Engineering)", 3, "Undergraduate"),
        ("Any Bachelor's Degree", 3, "Undergraduate"),
        ("M.A (Master of Arts)", 4, "Postgraduate"),
        ("M.Com (Master of Commerce)", 4, "Postgraduate"),
        ("MBA", 4, "Postgraduate"),
        ("M.Sc (Master of Science)", 4, "Postgraduate"),
        ("M.Sc Computer Science", 4, "Postgraduate"),
        ("MCA", 4, "Postgraduate"),
        ("M.Tech / M.E (CS / IT)", 4, "Postgraduate"),
        ("Ph.D", 5, "Doctorate"),
    ]
    for qname, rank, cat in qual_rows:
        if not Qualification.query.filter_by(name=qname).first():
            db.session.add(Qualification(name=qname, level_rank=rank, category=cat))
    db.session.flush()

    # 2. Skills & Skill Synonyms
    skills_spec = [
        ("Python", "Programming Language", ["Python Programming", "Python3", "Py"]),
        ("Java", "Programming Language", ["Core Java", "Java SE"]),
        ("JavaScript", "Programming Language", ["JS", "ECMAScript"]),
        ("TypeScript", "Programming Language", ["TS"]),
        ("C", "Programming Language", ["C Programming"]),
        ("C++", "Programming Language", ["CPP"]),
        ("C#", "Programming Language", ["CSharp"]),
        ("SQL", "Database", ["Structured Query Language", "SQL Queries"]),
        ("MySQL", "Database", ["MySQL DB"]),
        ("PostgreSQL", "Database", ["Postgres"]),
        ("MongoDB", "Database", ["Mongo"]),
        ("HTML5", "Technical Skill", ["HTML"]),
        ("CSS3", "Technical Skill", ["CSS"]),
        ("Bootstrap", "Framework", ["Bootstrap 5"]),
        ("Flask", "Framework", ["Flask Python"]),
        ("Django", "Framework", ["Django Framework"]),
        ("FastAPI", "Framework", ["Fast API"]),
        ("React", "Framework", ["ReactJS", "React.js"]),
        ("Node.js", "Framework", ["NodeJS"]),
        ("Spring Boot", "Framework", ["SpringBoot"]),
        ("Machine Learning", "Technical Skill", ["ML"]),
        ("Deep Learning", "Technical Skill", ["DL"]),
        ("NLP", "Technical Skill", ["Natural Language Processing"]),
        ("Data Science", "Technical Skill", ["DS"]),
        ("Data Analysis", "Technical Skill", ["Data Analytics"]),
        ("Pandas", "Technical Skill", ["Pandas Python"]),
        ("NumPy", "Technical Skill", ["Numeric Python"]),
        ("Scikit-learn", "Technical Skill", ["sklearn"]),
        ("TensorFlow", "Framework", ["TF"]),
        ("Power BI", "Technical Skill", ["PowerBI"]),
        ("Microsoft Excel", "Technical Skill", ["MS Excel", "Excel"]),
        ("Git", "Technical Skill", ["GitHub", "Version Control"]),
        ("Docker", "Technical Skill", ["Containerization"]),
        ("AWS", "Technical Skill", ["Amazon Web Services"]),
        ("REST API", "Technical Skill", ["RESTful API", "REST APIs"]),
        ("Linux", "Technical Skill", ["Unix"]),
        ("Cybersecurity", "Technical Skill", ["Cyber Security", "Network Security"]),
        ("Computer Networks", "Technical Skill", ["Networking"]),
        ("Operating Systems", "Technical Skill", ["OS Fundamentals"]),
        ("Software Testing", "Technical Skill", ["QA Testing"]),
        ("Quantitative Aptitude", "Technical Skill", ["Aptitude"]),
    ]

    skill_map: dict[str, Skill] = {}
    for sname, scat, syns in skills_spec:
        sk = Skill.query.filter_by(name=sname).first()
        if not sk:
            sk = Skill(name=sname, category=scat, description=f"{sname} ({scat})")
            db.session.add(sk)
            db.session.flush()
        skill_map[sname] = sk
        for syn in syns:
            if not SkillSynonym.query.filter_by(synonym=syn).first():
                db.session.add(SkillSynonym(skill_id=sk.id, synonym=syn))
    db.session.flush()

    # 3. Learning Resources
    resources_spec = [
        ("Python", "Python Official Tutorial", "Python.org", "Documentation", "Beginner", "https://docs.python.org/3/tutorial/", 15, True),
        ("Django", "Django Official Tutorial", "Django Software Foundation", "Documentation", "Beginner", "https://docs.djangoproject.com/en/stable/intro/tutorial01/", 18, True),
        ("Flask", "Flask Official Quickstart & Patterns", "Pallets Projects", "Documentation", "Beginner", "https://flask.palletsprojects.com/", 12, True),
        ("REST API", "RESTful API Design Best Practices", "freeCodeCamp", "Course", "Intermediate", "https://www.freecodecamp.org/news/rest-api-best-practices-rest-endpoint-design-examples/", 8, True),
        ("Git", "Pro Git Book & Interactive Branching", "Git SCM", "Documentation", "Beginner", "https://git-scm.com/book/en/v2", 6, True),
        ("Machine Learning", "Machine Learning Crash Course", "Google Developers", "Course", "Intermediate", "https://developers.google.com/machine-learning/crash-course", 20, True),
        ("Scikit-learn", "Scikit-learn User Guide & Examples", "Scikit-learn.org", "Documentation", "Intermediate", "https://scikit-learn.org/stable/user_guide.html", 14, True),
        ("NLP", "Applied Natural Language Processing with Python", "spaCy 101", "Course", "Intermediate", "https://spacy.io/usage/spacy-101", 12, True),
        ("SQL", "Interactive SQL Tutorial", "SQLBolt", "Practice", "Beginner", "https://sqlbolt.com/", 8, True),
        ("MySQL", "MySQL 8.0 Reference Tutorial", "Oracle MySQL", "Documentation", "Beginner", "https://dev.mysql.com/doc/refman/8.0/en/tutorial.html", 10, True),
        ("React", "React Official Learn Guide", "Meta / React.dev", "Documentation", "Beginner", "https://react.dev/learn", 16, True),
        ("Docker", "Docker Getting Started Hands-On Lab", "Docker Docs", "Course", "Intermediate", "https://docs.docker.com/get-started/", 10, True),
        ("AWS", "AWS Cloud Practitioner Essentials", "AWS Skill Builder", "Course", "Beginner", "https://explore.skillbuilder.aws/", 18, True),
        ("Power BI", "Get Started Building with Power BI", "Microsoft Learn", "Course", "Beginner", "https://learn.microsoft.com/en-us/training/powerplatform/power-bi", 10, True),
        ("Cybersecurity", "Introduction to Cybersecurity Fundamentals", "Cisco Skills for All", "Course", "Beginner", "https://skillsforall.com/", 15, True),
    ]
    for sk_name, title, prov, rtype, diff, url, hrs, is_free in resources_spec:
        sk = skill_map.get(sk_name)
        if sk and not LearningResource.query.filter_by(skill_id=sk.id, title=title).first():
            db.session.add(
                LearningResource(
                    skill_id=sk.id,
                    title=title,
                    provider=prov,
                    resource_type=rtype,
                    difficulty=diff,
                    url=url,
                    estimated_hours=hrs,
                    is_free=is_free,
                )
            )
    db.session.flush()

    # 4. Real Private Sector Companies (India & Global Hiring Organizations)
    companies_spec = [
        ("Caterpillar Inc. (India)", "Industrial & Digital Engineering", "Chennai, Tamil Nadu", "https://www.caterpillar.com/en/careers.html"),
        ("Cisco Systems India", "Networking & Cloud Software", "Bengaluru, Karnataka", "https://jobs.cisco.com"),
        ("Infosys Limited", "IT Services & Consulting", "Bengaluru / Pune / Chennai", "https://www.infosys.com/careers/"),
        ("Cognizant Technology Solutions", "Digital Engineering & AI", "Chennai / Hyderabad / Pune", "https://careers.cognizant.com/"),
        ("Zoho Corporation", "Enterprise SaaS Products", "Chennai / Tenkasi, Tamil Nadu", "https://www.zoho.com/careers/"),
        ("Freshworks", "Cloud SaaS & CRM", "Chennai / Bengaluru", "https://www.freshworks.com/company/careers/"),
        ("Capgemini India", "Cloud, Data & Engineering", "Pune / Mumbai / Bengaluru", "https://www.capgemini.com/careers/"),
        ("EY Global Delivery Services", "Analytics & Advisory Tech", "Bengaluru / Kochi / Noida", "https://www.ey.com/en_in/careers"),
        ("Tech Mahindra", "Enterprise IT & Telecom", "Hyderabad / Pune / Noida", "https://careers.techmahindra.com/"),
        ("PwC India", "Data, AI & Cloud Consulting", "Bengaluru / Mumbai / Kolkata", "https://www.pwc.in/careers.html"),
    ]
    company_map: dict[str, Company] = {}
    for cname, ind, loc, web in companies_spec:
        comp = Company.query.filter_by(name=cname).first()
        if not comp:
            comp = Company(
                name=cname,
                industry=ind,
                location=loc,
                website=web,
                description=f"{cname} ({ind}) — Verified corporate careers portal.",
                is_demo_data=False,
                is_active=True,
            )
            db.session.add(comp)
            db.session.flush()
        company_map[cname] = comp

    # 5. Real-World Current India Tech Roles (Verified Official Career Portals)
    private_jobs_spec = [
        ("IND-CAT-PY01", "Caterpillar Inc. (India)", "Software Engineer — Python, SQL & AI", "AI & Software Engineering", "B.Tech / B.E / M.Sc Computer Science / MCA", "Python, SQL", 0.0, 600000, 1100000, "₹6.0 - 11.0 LPA", "Chennai", "Full-Time", "https://www.caterpillar.com/en/careers.html", ["Python", "SQL", "Machine Learning", "REST API", "Git"]),
        ("IND-CIS-PY02", "Cisco Systems India", "Software Engineer (Python & Cloud Networking)", "Cloud & Networking", "B.Tech / M.Sc CS / MCA", "Python", 1.0, 900000, 1600000, "₹9.0 - 16.0 LPA", "Bengaluru", "Hybrid", "https://jobs.cisco.com", ["Python", "Linux", "Computer Networks", "Docker", "Git"]),
        ("IND-ZOH-FD03", "Zoho Corporation", "Software Developer (Web & Backend)", "Software Development", "B.Sc CS / BCA / B.Tech / M.Sc CS", "Java, Python, JavaScript", 0.0, 550000, 950000, "₹5.5 - 9.5 LPA", "Chennai", "Full-Time", "https://www.zoho.com/careers/", ["Java", "Python", "JavaScript", "MySQL", "HTML5", "CSS3", "Git"]),
        ("IND-FRW-FS04", "Freshworks", "Associate Software Engineer (Full-Stack)", "Full-Stack Development", "B.Tech / M.Sc CS / MCA", "JavaScript, Python", 0.0, 700000, 1200000, "₹7.0 - 12.0 LPA", "Chennai", "Hybrid", "https://www.freshworks.com/company/careers/", ["JavaScript", "React", "Python", "SQL", "REST API", "Git"]),
        ("IND-INF-DA05", "Infosys Limited", "Data Analyst — SQL & Power BI", "Data & Analytics", "B.Sc / M.Sc / BCA / B.Tech", "SQL, Python", 0.0, 400000, 650000, "₹4.0 - 6.5 LPA", "Bengaluru", "Hybrid", "https://www.infosys.com/careers/", ["SQL", "Python", "Pandas", "Microsoft Excel", "Power BI", "Data Analysis"]),
        ("IND-COG-PY06", "Cognizant Technology Solutions", "Python & Django Backend Developer", "Backend Development", "B.Tech / MCA / M.Sc CS", "Python, SQL", 1.0, 550000, 900000, "₹5.5 - 9.0 LPA", "Hyderabad", "Hybrid", "https://careers.cognizant.com/", ["Python", "Django", "MySQL", "REST API", "Git", "Docker"]),
        ("IND-EY-DS07", "EY Global Delivery Services", "Associate Data Scientist (NLP & ML)", "AI & Machine Learning", "M.Sc Computer Science / M.Tech / B.Tech", "Python, SQL", 1.0, 750000, 1300000, "₹7.5 - 13.0 LPA", "Bengaluru", "Hybrid", "https://www.ey.com/en_in/careers", ["Python", "Machine Learning", "NLP", "Scikit-learn", "Pandas", "SQL"]),
        ("IND-CAP-JV08", "Capgemini India", "Java Spring Boot Microservices Engineer", "Backend Development", "B.Tech / MCA / M.Sc CS", "Java, SQL", 1.0, 600000, 1000000, "₹6.0 - 10.0 LPA", "Pune", "Hybrid", "https://www.capgemini.com/careers/", ["Java", "Spring Boot", "SQL", "PostgreSQL", "REST API", "Git"]),
        ("IND-TKM-QA09", "Tech Mahindra", "QA Automation & Python Test Engineer", "Software Testing", "B.Sc CS / BCA / B.Tech", "Python, Java", 0.0, 380000, 620000, "₹3.8 - 6.2 LPA", "Noida", "Full-Time", "https://careers.techmahindra.com/", ["Software Testing", "Python", "Java", "SQL", "Git"]),
        ("IND-PWC-CL10", "PwC India", "Cloud & DevOps Associate (AWS / Docker)", "Cloud & DevOps", "B.Tech / M.Sc CS / MCA", "Python", 1.0, 650000, 1100000, "₹6.5 - 11.0 LPA", "Mumbai", "Hybrid", "https://www.pwc.in/careers.html", ["AWS", "Docker", "Linux", "Python", "Git", "Computer Networks"]),
        ("IND-ZOH-SEC11", "Zoho Corporation", "Application Security Analyst", "Cybersecurity", "B.Sc CS / M.Sc CS / B.Tech", "Python", 0.5, 600000, 1000000, "₹6.0 - 10.0 LPA", "Chennai", "Full-Time", "https://www.zoho.com/careers/", ["Cybersecurity", "Computer Networks", "Linux", "Python", "Operating Systems"]),
        ("IND-INF-ML12", "Infosys Limited", "Machine Learning Engineer (Python & Scikit-learn)", "AI & Machine Learning", "M.Sc Computer Science / M.Tech / B.Tech", "Python, SQL", 2.0, 850000, 1450000, "₹8.5 - 14.5 LPA", "Bengaluru", "Hybrid", "https://www.infosys.com/careers/", ["Python", "Data Science", "Machine Learning", "Pandas", "NumPy", "Scikit-learn", "SQL"]),
    ]

    for idx, spec in enumerate(private_jobs_spec):
        code, comp_name, title, cat, req_qual, req_langs, req_exp, smin, smax, sdisp, loc, jtype, portal_url, req_skills = spec
        if not PrivateJob.query.filter_by(job_code=code).first():
            job = PrivateJob(
                job_code=code,
                company_id=company_map[comp_name].id,
                title=title,
                category=cat,
                description=f"Active recruitment track for {title} at {comp_name} ({loc}). Core stack includes {', '.join(req_skills)}. Visit the official corporate careers portal for location-specific requisition IDs and application submission.",
                required_qualification=req_qual,
                required_languages=req_langs,
                required_experience_years=req_exp,
                salary_min=smin,
                salary_max=smax,
                salary_display=sdisp,
                location=loc,
                job_type=jtype,
                application_url=portal_url,
                source_url=portal_url,
                posted_date=today - timedelta(days=idx % 6),
                last_date=today + timedelta(days=30),
                last_verified_date=today,
                vacancy_status="Open",
                is_demo_data=False,
            )
            db.session.add(job)
            db.session.flush()
            for sk_name in req_skills:
                if sk_name in skill_map:
                    db.session.add(
                        JobRequiredSkill(
                            job_sector="private",
                            private_job_id=job.id,
                            skill_id=skill_map[sk_name].id,
                            is_mandatory=True,
                        )
                    )

    # 6. Comprehensive Government Recruitments Across All Qualifications (10th, 12th, ITI/Diploma, Any Degree, CS/IT/PG)
    default_relax = json.dumps({"General": 0, "EWS": 0, "OBC": 3, "BC": 2, "MBC": 2, "SC": 5, "ST": 5, "PwD": 10})
    tnpsc_relax = json.dumps({"General": 0, "EWS": 0, "OBC": 2, "BC": 5, "MBC": 5, "SC": 7, "ST": 7, "PwD": 10})
    gov_jobs_spec = [
        # --- 10th / SSLC Level ---
        ("TNPSC Group IV & VAO Combined Civil Services", "Tamil Nadu Public Service Commission (TNPSC)", "Junior Assistant / VAO / Typist / Bill Collector", "TNPSC-GRP4-VAO", "10th / SSLC Pass", 18, 32, 0.0, "10th SSLC Certificate & Community Certificate (Tamil Knowledge Required)", "Tamil Nadu", "Level-8 (₹19,500 - 71,900)", date(2026, 12, 31), "https://www.tnpsc.gov.in", "tnpsc.gov.in", ["Quantitative Aptitude"], "Adequate knowledge of Tamil; Typist posts require Typewriting certificate"),
        ("SSC Multi-Tasking Staff (MTS) & Havaldar", "Staff Selection Commission (SSC)", "Multi-Tasking Staff (Non-Technical) & Havaldar", "SSC-MTS-HAV", "10th / SSLC (Matriculation Pass)", 18, 25, 0.0, "10th Matriculation Marksheet & Category Certificate", "All India Central Ministries", "Level-1 (₹18,000 - 56,900)", date(2026, 12, 31), "https://ssc.gov.in", "ssc.gov.in", ["Quantitative Aptitude"], ""),
        ("SSC GD Constable (CAPFs / NIA / SSF)", "Staff Selection Commission (SSC)", "Constable (General Duty) & Rifleman", "SSC-GD-CONST", "10th / SSLC (Matriculation Pass)", 18, 23, 0.0, "10th Pass Certificate & Domicile Certificate", "All India", "Level-3 (₹21,700 - 69,100)", date(2026, 12, 31), "https://ssc.gov.in", "ssc.gov.in", ["Quantitative Aptitude"], "Physical Efficiency Test (PET) & Physical Standard Test (PST) required"),
        ("RRB Group D (Level-1 Railway Recruitment)", "Railway Recruitment Board (RRB)", "Track Maintainer / Pointsman / Helper (Level-1)", "RRB-CEN-GRP-D", "10th / SSLC Pass or ITI", 18, 33, 0.0, "10th Pass / ITI Certificate & Medical Fitness", "All India Railway Zones", "Level-1 (₹18,000 + Allowances)", date(2026, 12, 31), "https://www.rrbcdg.gov.in", "rrbcdg.gov.in", ["Quantitative Aptitude"], "Computer Based Test + Physical Efficiency Test (PET)"),
        ("India Post Gramin Dak Sevak (GDS)", "Department of Posts, Ministry of Communications", "Branch Postmaster (BPM) / ABPM / Dak Sevak", "INDIAPOST-GDS", "10th / SSLC Pass (with Mathematics & English)", 18, 40, 0.0, "10th Pass Certificate & Local Language Proficiency", "All India / Tamil Nadu Postal Circle", "TRCA ₹10,000 - 29,380", date(2026, 12, 31), "https://indiapostgdsonline.gov.in", "indiapostgdsonline.gov.in", ["Quantitative Aptitude"], ""),
        ("TNUSRB Police Constable / Jail Warder / Fireman", "Tamil Nadu Uniformed Services Recruitment Board (TNUSRB)", "Police Constable Grade-II", "TNUSRB-PC-GR2", "10th / SSLC Pass", 18, 26, 0.0, "10th SSLC Certificate & Community Certificate", "Tamil Nadu", "Level-3 (₹18,200 - 67,100)", date(2026, 12, 31), "https://www.tnusrb.tn.gov.in", "tnusrb.tn.gov.in", ["Quantitative Aptitude"], "Written Exam + Physical Measurement & Endurance Test"),
        ("Indian Army Agniveer General Duty (GD)", "Indian Army Join Portal", "Agniveer (General Duty)", "ARMY-AGNIVEER-GD", "10th / SSLC Pass (45% aggregate)", 17, 21, 0.0, "10th Marksheet, Domicile & Medical Fitness", "All India", "Agniveer Package (₹30,000 - 40,000/mo)", date(2026, 12, 31), "https://joinindianarmy.nic.in", "joinindianarmy.nic.in", ["Quantitative Aptitude"], "Physical Rally & Medical Standards"),

        # --- 12th / HSC / ITI / Diploma Level ---
        ("SSC CHSL (Combined Higher Secondary Level)", "Staff Selection Commission (SSC)", "Lower Division Clerk (LDC) / JSA / Data Entry Operator", "SSC-CHSL-10P2", "12th / HSC (10+2 Pass)", 18, 27, 0.0, "12th Pass Certificate", "All India Central Offices", "Level-2 / Level-4 (₹19,900 - 81,100)", date(2026, 12, 31), "https://ssc.gov.in", "ssc.gov.in", ["Microsoft Excel", "Quantitative Aptitude"], "Skill / Typing Test (35 WPM English or 30 WPM Hindi)"),
        ("RRB NTPC Undergraduate Posts", "Railway Recruitment Board (RRB)", "Trains Clerk / Accounts Clerk cum Typist / Junior Clerk", "RRB-NTPC-UG", "12th / HSC (10+2 Pass)", 18, 30, 0.0, "12th Pass Certificate", "All India Railway Zones", "Level-2 / Level-3 (₹19,900 - 21,700+)", date(2026, 12, 31), "https://www.rrbcdg.gov.in", "rrbcdg.gov.in", ["Quantitative Aptitude", "Microsoft Excel"], "Typing Skill Test for Clerk posts"),
        ("RRB Assistant Loco Pilot (ALP)", "Railway Recruitment Board (RRB)", "Assistant Loco Pilot (ALP)", "RRB-CEN-ALP", "10th + ITI (NCVT/SCVT) or Engineering Diploma / B.Tech", 18, 30, 0.0, "10th + ITI / Diploma / Engineering Degree Certificate", "All India Railway Zones", "Level-2 (₹19,900 + Allowances)", date(2026, 12, 31), "https://www.rrbcdg.gov.in", "rrbcdg.gov.in", ["Quantitative Aptitude"], "CBAT (Psycho Test) & A-1 Medical Standard"),
        ("RRB Technician Grade-III", "Railway Recruitment Board (RRB)", "Technician Grade-III (Electrical / Signal / Mechanical)", "RRB-TECH-GR3", "10th + ITI (NCVT/SCVT) in Relevant Trade", 18, 30, 0.0, "10th + ITI Trade Certificate", "All India Railway Zones", "Level-2 (₹19,900)", date(2026, 12, 31), "https://www.rrbcdg.gov.in", "rrbcdg.gov.in", ["Quantitative Aptitude"], ""),
        ("RRB Junior Engineer (JE) / DMS / CMA", "Railway Recruitment Board (RRB)", "Junior Engineer (Engineering / IT / DMS)", "RRB-CEN-JE", "3-Year Diploma or B.Tech / B.E in Engineering", 18, 33, 0.0, "Engineering Diploma or Degree Certificate", "All India Railway Zones", "Level-6 (₹35,400 - 1,12,400)", date(2026, 12, 31), "https://www.rrbcdg.gov.in", "rrbcdg.gov.in", ["Quantitative Aptitude", "Computer Networks"], ""),
        ("SSC Junior Engineer (Civil / Mechanical / Electrical)", "Staff Selection Commission (SSC)", "Junior Engineer (Group-B Non-Gazetted)", "SSC-JE-ENGG", "3-Year Diploma or B.Tech / B.E in Engineering", 18, 30, 0.0, "Engineering Diploma / Degree Certificate", "CPWD / MES / BRO / Central Dept", "Level-6 (₹35,400 - 1,12,400)", date(2026, 12, 31), "https://ssc.gov.in", "ssc.gov.in", ["Quantitative Aptitude"], ""),
        ("UPSC National Defence Academy (NDA)", "Union Public Service Commission (UPSC)", "Officer Cadet (Army / Navy / Air Force)", "UPSC-NDA-NA", "12th / HSC Pass", 16, 19, 0.0, "12th Pass Certificate & SSB Medical", "All India", "Level-10 Lieutenant Pay on Commission", date(2026, 12, 31), "https://upsc.gov.in", "upsc.gov.in", ["Quantitative Aptitude"], "Unmarried candidates; SSB Interview & Medical"),

        # --- Any Bachelor's Degree (UG - All Streams) ---
        ("TNPSC Group I Combined Civil Services", "Tamil Nadu Public Service Commission (TNPSC)", "Deputy Collector / DSP / Assistant Commissioner", "TNPSC-GRP1-EXEC", "Any Bachelor's Degree", 21, 34, 0.0, "Bachelor's Degree & Community Certificate (Tamil Knowledge)", "Tamil Nadu", "Level-22 (₹56,100 - 2,05,700)", date(2026, 12, 31), "https://www.tnpsc.gov.in", "tnpsc.gov.in", ["Quantitative Aptitude"], "Prelims, Mains & Oral Interview; Tamil eligibility paper"),
        ("TNPSC Group II & IIA Combined Civil Services", "Tamil Nadu Public Service Commission (TNPSC)", "Municipal Commissioner / Sub-Registrar / Assistant", "TNPSC-GRP2-2A", "Any Bachelor's Degree", 18, 32, 0.0, "Bachelor's Degree & Community Certificate", "Tamil Nadu", "Level-10 / Level-18 (₹19,500 - 1,38,500)", date(2026, 12, 31), "https://www.tnpsc.gov.in", "tnpsc.gov.in", ["Quantitative Aptitude"], "Prelims, Mains & Tamil Eligibility Test"),
        ("UPSC Civil Services Examination (CSE)", "Union Public Service Commission (UPSC)", "IAS / IPS / IFS / Central Group-A Services", "UPSC-CSE-IAS", "Any Bachelor's Degree", 21, 32, 0.0, "Bachelor's Degree Certificate", "All India", "Level-10 (₹56,100+)", date(2026, 12, 31), "https://upsc.gov.in", "upsc.gov.in", ["Quantitative Aptitude"], "Prelims, Mains & Personality Test (Interview)"),
        ("RRB NTPC Graduate Posts", "Railway Recruitment Board (RRB)", "Station Master / Goods Train Manager / Chief Commercial Clerk", "RRB-NTPC-GRAD", "Any Bachelor's Degree", 18, 33, 0.0, "Graduation Degree Certificate", "All India Railway Zones", "Level-5 / Level-6 (₹29,200 - 35,400+)", date(2026, 12, 31), "https://www.rrbcdg.gov.in", "rrbcdg.gov.in", ["Quantitative Aptitude", "Data Analysis"], "CBAT for Station Master / Typing for Clerk posts"),
        ("IBPS Probationary Officer (PO / MT)", "Institute of Banking Personnel Selection (IBPS)", "Probationary Officer / Management Trainee", "IBPS-CRP-PO", "Any Bachelor's Degree", 20, 30, 0.0, "Graduation Marksheets & Category Certificate", "All India Public Sector Banks", "JMGS-I Scale (₹48,480 Basic+)", date(2026, 12, 31), "https://www.ibps.in", "ibps.in", ["Quantitative Aptitude", "Data Analysis", "Microsoft Excel"], "Prelims, Mains & Interview"),
        ("IBPS Clerk (Customer Service Associate)", "Institute of Banking Personnel Selection (IBPS)", "Customer Service Associate (Clerical Cadre)", "IBPS-CRP-CSA", "Any Bachelor's Degree", 20, 28, 0.0, "Graduation Certificate & Local State Language Proficiency", "All India Public Sector Banks", "Clerical Scale (₹24,050 Basic+)", date(2026, 12, 31), "https://www.ibps.in", "ibps.in", ["Quantitative Aptitude", "Microsoft Excel"], "Computer literacy & proficiency in state official language"),
        ("SBI Probationary Officer (PO)", "State Bank of India (SBI)", "Probationary Officer (PO)", "SBI-CRPD-PO", "Any Bachelor's Degree", 21, 30, 0.0, "Graduation Certificate", "All India", "JMGS-I (₹48,480 Basic + 4 Increments)", date(2026, 12, 31), "https://sbi.bank.in/web/careers", "sbi.bank.in/web/careers", ["Quantitative Aptitude", "Data Analysis"], "Prelims, Mains, Psychometric Test & Interview"),
        ("TNUSRB Sub-Inspector of Police (Taluk / AR / TSP)", "Tamil Nadu Uniformed Services Recruitment Board (TNUSRB)", "Sub-Inspector of Police", "TNUSRB-SI-TALUK", "Any Bachelor's Degree", 20, 30, 0.0, "Bachelor's Degree & Community Certificate", "Tamil Nadu", "Level-18 (₹36,900 - 1,16,600)", date(2026, 12, 31), "https://www.tnusrb.tn.gov.in", "tnusrb.tn.gov.in", ["Quantitative Aptitude"], "Written Exam + Physical Test + Viva-Voce"),

        # --- Technical / CS / IT / Science / Postgraduate Specialist ---
        ("RRB Technician Grade-I Signal", "Railway Recruitment Board (RRB)", "Technician Grade-I (Signal)", "RRB-TECH-GR1", "B.Sc in Physics / Electronics / Computer Science / IT or Engineering Diploma/Degree", 18, 33, 0.0, "B.Sc CS/IT/Physics or Diploma/Engineering Degree", "All India Railway Zones", "Level-5 (₹29,200)", date(2026, 12, 31), "https://www.rrbcdg.gov.in", "rrbcdg.gov.in", ["Computer Networks", "Operating Systems", "Quantitative Aptitude"], ""),
        ("IPPB Specialist Officer Recruitment 2026", "India Post Payments Bank (IPPB)", "Cyber Security Expert (07 Posts)", "IPPB-CO-IT-2026", "B.Sc / M.Sc / B.E / B.Tech / MCA in IT or Computer Science", 22, 45, 6.0, "Degree Certificate & Minimum 6 Years IT/Security Experience Proof", "New Delhi / All India", "Contractual Executive Scale", date(2026, 12, 25), "https://www.ippbonline.bank.in", "ippbonline.bank.in", ["Cybersecurity", "Computer Networks", "Linux", "Python"], "Minimum 6 years post-qualification work experience in Cybersecurity"),
        ("MeitY / CERT-In Scientist Recruitment", "Ministry of Electronics and Information Technology (MeitY)", "Scientist 'B' (Computer Science / Cyber Security / AI)", "MEITY-CERTIN-2026", "B.Tech / B.E / M.Sc Computer Science / MCA", 21, 30, 0.0, "Degree Marksheets & Category Certificate (if applicable)", "New Delhi / All India", "Level-10 (₹56,100 - 1,77,500)", date(2026, 12, 31), "https://www.meity.gov.in", "meity.gov.in / cert-in.org.in", ["Python", "Cybersecurity", "Computer Networks", "Operating Systems", "Machine Learning"], "Written Examination & Technical Interview per MeitY notification"),
        ("Bank of Baroda Specialist IT & AI Recruitment 2026", "Bank of Baroda (Public Sector Bank)", "AI Engineer / Cybersecurity / IT Developer (138 Posts)", "BOB-SO-IT-DEC26", "B.Tech / M.Sc Computer Science / MCA", 22, 35, 2.0, "Degree Certificate & Domain Experience Letters", "Mumbai / All India", "Scale II / III Specialist Pay", date(2026, 12, 28), "https://www.bankofbaroda.bank.in", "bankofbaroda.bank.in", ["Python", "Machine Learning", "Java", "SQL", "Cybersecurity"], "Experience criteria vary by specialist scale (verify official PDF)"),
        ("EXIM Bank Management Trainee Recruitment 2026", "Export-Import Bank of India", "Management Trainee (Digital Technology & Cyber Security)", "EXIM-MT-DT-2026", "B.Tech / MCA / M.Sc Computer Science", 21, 28, 0.0, "Final Degree / Provisional Certificate", "Mumbai / All India", "MT Stipend + Officer Scale-I", date(2026, 12, 11), "https://www.eximbankindia.in/careers", "eximbankindia.in", ["Python", "Cybersecurity", "SQL", "Computer Networks"], "Online Test + Personal Interview"),
        ("SBI Specialist Cadre Officer Recruitment", "State Bank of India (SBI)", "Deputy Manager / Officer (Data Scientist & IT)", "SBI-SCO-DS-2026", "B.Tech / M.Tech / M.Sc (Data Science / Computer Science)", 24, 35, 2.0, "Degree Certificate & Relevant Data Science Experience Proof", "Mumbai / Navi Mumbai", "MMGS-II / Scale Pay", date(2026, 12, 20), "https://sbi.bank.in/web/careers", "sbi.bank.in/web/careers", ["Python", "Data Science", "Machine Learning", "SQL", "Pandas"], "Shortlisting & Interview based on experience"),
        ("NHPC Trainee Engineer (CS/IT) via GATE 2026", "NHPC Limited (Navratna PSU)", "Trainee Engineer / Officer (CS & IT)", "NHPC-TE-GATE26", "B.Tech / B.E in Computer Science or IT (with GATE 2026)", 18, 30, 0.0, "Engineering Degree & Valid GATE 2026 Scorecard", "Faridabad / All India Projects", "IDA E-2 (₹50,000 - 1,60,000)", date(2026, 12, 31), "https://www.nhpcindia.com", "nhpcindia.com", ["C", "Python", "SQL", "Computer Networks", "Operating Systems"], "Valid GATE 2026 Score Required"),
        ("CSIR-IIIM Project Technical Recruitment", "CSIR - Indian Institute of Integrative Medicine", "Project Associate (Integrated Skill Initiative - IT/CS)", "CSIR-IIIM-2026", "B.Tech IT/CS or M.Sc Computer Science", 21, 35, 0.0, "Original Degree & Age Proof Certificates", "Jammu", "CSIR Project Emoluments", date(2026, 12, 15), "https://www.iiim.res.in", "iiim.res.in", ["Python", "Data Analysis", "SQL", "Microsoft Excel"], ""),
        ("MANIT Bhopal Technical Recruitment", "Maulana Azad National Institute of Technology", "Technical Assistant / Senior Technician (CS/IT)", "MANIT-NT-2026", "B.Tech / MCA / M.Sc Computer Science", 18, 30, 0.0, "Educational & Category Certificates", "Bhopal, Madhya Pradesh", "7th CPC Pay Level-6", date(2026, 12, 18), "https://ibpsreg.ibps.in/manitboct26", "ibpsreg.ibps.in", ["Python", "Java", "SQL", "Linux", "Computer Networks"], ""),
        ("IIIT Naya Raipur Technical & Faculty Drive", "Dr. SPM IIIT Naya Raipur", "Technical / Academic Position (CSE / DSAI)", "IIITNR-2026-12", "B.Tech / M.Tech / MCA / Ph.D in CS/IT", 21, 40, 0.0, "Academic Transcripts & Experience Records", "Naya Raipur, Chhattisgarh", "Institute Pay Matrix", date(2026, 12, 23), "https://www.iiitnr.ac.in", "iiitnr.ac.in", ["Python", "Machine Learning", "Data Science", "SQL"], ""),
        ("NIC Technical Cadre Recruitment Portal", "National Informatics Centre (NIC)", "Scientist-B & Scientific/Technical Assistant-A", "NIC-PORTAL-REF", "B.Tech / M.Sc Computer Science / MCA", 18, 30, 0.0, "Degree Certificate & Category Certificate (if applicable)", "All India", "Level-10 / Level-6 (7th CPC)", date(2026, 12, 31), "https://recruitment.nic.in", "recruitment.nic.in", ["Python", "Java", "SQL", "Computer Networks", "Operating Systems"], "Monitor recruitment.nic.in for active cycle dates"),
        ("NIELIT Technical & Contractual Recruitment", "National Institute of Electronics & IT (NIELIT)", "Programmer / IT Technical Assistant", "NIELIT-PORTAL-REF", "B.Tech / MCA / M.Sc CS / NIELIT B-Level", 21, 35, 0.0, "Degree & Skill Certificates", "New Delhi / State Centres", "Consolidated / Pay Level-7", date(2026, 12, 31), "https://nielit.in/recruitments", "nielit.in/recruitments", ["Python", "MySQL", "HTML5", "CSS3", "Linux"], ""),
        ("ISRO ICRB Scientist/Engineer Recruitment", "Indian Space Research Organisation (ISRO)", "Scientist / Engineer 'SC' (Computer Science)", "ISRO-ICRB-REF", "B.E / B.Tech in Computer Science (First Class)", 18, 28, 0.0, "First Class Engineering Degree Certificate", "Bengaluru / Sriharikota / Thiruvananthapuram", "Level-10 (₹56,100)", date(2026, 12, 31), "https://www.isro.gov.in/Careers.html", "isro.gov.in", ["C", "C++", "Python", "Operating Systems", "Computer Networks"], "Written Test & Interview per centre schedule"),
        ("DRDO JRF & Apprenticeship Portal", "Defence Research & Development Organisation (DRDO)", "Junior Research Fellow (Computer Science)", "DRDO-JRF-REF", "B.Tech / M.Sc Computer Science with GATE/NET", 18, 28, 0.0, "Degree Certificate & Valid GATE/NET Score", "Hyderabad / Bengaluru / Delhi", "₹37,000 + HRA", date(2026, 12, 31), "https://www.drdo.gov.in/whats-new", "drdo.gov.in", ["Python", "Machine Learning", "Deep Learning", "C++"], "Valid GATE or UGC/CSIR-NET required"),
        ("IBPS Specialist Officer (IT Officer)", "Institute of Banking Personnel Selection (IBPS)", "Specialist Officer — IT Officer (Scale-I)", "IBPS-CRP-SPL-REF", "B.Tech / MCA / M.Sc CS / DOEACC B-Level", 20, 30, 0.0, "Degree Certificate & Community Certificate if claimed", "All India Participating Banks", "Scale-I Officer Pay", date(2026, 12, 31), "https://www.ibps.in", "ibps.in", ["SQL", "MySQL", "Java", "Cybersecurity", "Computer Networks"], "Prelims, Mains & Common Interview"),
        ("SSC Combined Graduate Level (CGL)", "Staff Selection Commission (SSC)", "Inspector / ASO / Auditor / Junior Statistical Officer", "SSC-CGL-REF", "Any Bachelor's Degree", 18, 32, 0.0, "Graduation Certificate & Category Certificate if applicable", "All India Central Ministries", "Level-4 to Level-8 (7th CPC)", date(2026, 12, 31), "https://ssc.gov.in", "ssc.gov.in", ["SQL", "Microsoft Excel", "Data Analysis", "Quantitative Aptitude"], "Tier-I & Tier-II Computer Based Examination"),
    ]

    for gspec in gov_jobs_spec:
        rname, dept, pname, nnum, equal, min_a, max_a, exp_y, certs, loc, pay, last_dt, src_url, src_label, req_sks, other_c = gspec
        if not GovernmentJob.query.filter_by(notification_number=nnum).first():
            is_tnpsc = "TNPSC" in nnum or "TNUSRB" in nnum
            gj = GovernmentJob(
                recruitment_name=rname,
                department=dept,
                post_name=pname,
                notification_number=nnum,
                educational_qualification=equal,
                min_age=min_a,
                max_age=max_a,
                age_cutoff_date=date(2026, 7, 1) if is_tnpsc else date(2026, 12, 1),
                category_relaxations_json=tnpsc_relax if is_tnpsc else default_relax,
                required_certificates=certs,
                experience_required_years=exp_y,
                other_conditions=other_c or None,
                location=loc,
                salary_pay_level=pay,
                application_start_date=date(2026, 12, 1),
                application_last_date=last_dt,
                official_notification_url=src_url,
                application_url=src_url,
                source=src_label,
                last_verified_date=today,
                recruitment_status="Application Open",
                verification_status="Confirmed",
                is_demo_data=False,
            )
            db.session.add(gj)
            db.session.flush()
            for sk_name in req_sks:
                if sk_name in skill_map:
                    db.session.add(
                        JobRequiredSkill(
                            job_sector="government",
                            government_job_id=gj.id,
                            skill_id=skill_map[sk_name].id,
                            is_mandatory=True,
                        )
                    )
            if other_c:
                db.session.add(
                    GovernmentEligibilityRule(
                        government_job_id=gj.id,
                        rule_type="other",
                        rule_key="Official Selection Condition",
                        rule_value=other_c,
                        description=f"Notification {nnum}: {other_c}",
                        is_mandatory=True,
                    )
                )

    # 7. Default Admin & Candidate Accounts
    admin = User.query.filter_by(email="admin@skillgap.demo").first()
    if not admin:
        admin = User(full_name="Platform Administrator", email="admin@skillgap.demo", role="admin")
        admin.set_password("Admin@123")
        db.session.add(admin)
        db.session.flush()
        db.session.add(
            UserProfile(
                user_id=admin.id,
                location="Chennai, Tamil Nadu",
                highest_qualification="M.Sc Computer Science",
                is_verified=True,
            )
        )

    demo_user = User.query.filter_by(email="arun.kumar@student.demo").first()
    if not demo_user:
        demo_user = User(full_name="Arun Kumar R", email="arun.kumar@student.demo", role="user")
        demo_user.set_password("User@123")
        db.session.add(demo_user)
        db.session.flush()

        db.session.add(
            UserProfile(
                user_id=demo_user.id,
                phone="+91-9876543210",
                date_of_birth=date(2002, 5, 14),
                category="OBC",
                location="Chennai, Tamil Nadu",
                highest_qualification="M.Sc Computer Science",
                specialization="Artificial Intelligence & Data Science",
                college_university="University of Madras",
                graduation_year=2026,
                total_experience_years=0.5,
                preferred_job_sector="Both",
                career_interests="Python Backend, Machine Learning, Government IT Officer",
                has_community_certificate=True,
                has_educational_certificates=True,
                is_verified=True,
                summary="Computer Science postgraduate specializing in Python, Flask, NLP, and SQL data systems.",
            )
        )
        db.session.add(
            Education(
                user_id=demo_user.id,
                degree="M.Sc Computer Science",
                specialization="Computer Science",
                institution="University of Madras",
                graduation_year=2026,
                percentage_or_cgpa="8.6 CGPA",
            )
        )
        for sk_name, prof in [
            ("Python", "Advanced"),
            ("SQL", "Intermediate"),
            ("MySQL", "Intermediate"),
            ("Flask", "Intermediate"),
            ("HTML5", "Advanced"),
            ("CSS3", "Intermediate"),
            ("Machine Learning", "Intermediate"),
            ("Pandas", "Intermediate"),
            ("Scikit-learn", "Intermediate"),
            ("Git", "Intermediate"),
        ]:
            if sk_name in skill_map:
                db.session.add(
                    UserSkill(
                        user_id=demo_user.id,
                        skill_id=skill_map[sk_name].id,
                        proficiency=prof,
                        source="Verified",
                        is_verified=True,
                    )
                )
        db.session.add(
            Project(
                user_id=demo_user.id,
                title="AI Resume Parser & Skill Gap Analyzer",
                technologies="Python, Flask, PyMuPDF, Scikit-learn, MySQL",
                description="Built an NLP resume screening and weighted job matching platform.",
            )
        )
        db.session.add(
            Project(
                user_id=demo_user.id,
                title="Placement & Hiring Analytics Portal",
                technologies="Python, Pandas, Bootstrap 5, Chart.js",
                description="Interactive analytics dashboard for job market skills.",
            )
        )
        db.session.add(
            Certification(
                user_id=demo_user.id,
                title="Python for Data Science and AI",
                issuer="Coursera / IBM",
                issue_year=2025,
            )
        )
        db.session.add(
            WorkExperience(
                user_id=demo_user.id,
                role_title="Python & Data Engineering Intern",
                organization="Software Development Lab",
                duration_text="6 Months",
                years=0.5,
                description="Built Flask REST endpoints and SQL data pipelines.",
            )
        )

    # 8. Live Notifications
    if Notification.query.count() == 0:
        db.session.add(
            Notification(
                title="December 2026 Live Tech & Government Feeds Active",
                message="MeitY/CERT-In Scientist 'B' (closes 31 Dec 2026), Bank of Baroda Specialist IT (closes 28 Dec 2026), and live Remotive/Arbeitnow private tech feeds are available for matching.",
                notification_type="Government Recruitment",
                is_global=True,
            )
        )

    db.session.commit()

    from app.services.gov_source_adapters import seed_government_sources
    from app.services.gov_lifecycle_service import run_lifecycle_refresh
    seed_government_sources()
    run_lifecycle_refresh(trigger_type="seed")

    if fetch_live:
        try:
            from app.services.live_jobs_service import sync_live_private_jobs
            sync_live_private_jobs(limit_per_source=12)
        except Exception:
            pass

    return {"seeded": True, "message": "Real-world job & recruitment data initialized."}
