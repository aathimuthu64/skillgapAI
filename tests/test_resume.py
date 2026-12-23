import io
import os
import tempfile
import pymupdf
from app.services.resume_parser import extract_text_from_docx, extract_text_from_pdf, parse_resume
from app.services.skill_extractor import SkillExtractor
from tests.conftest import make_sample_docx_bytes, make_sample_pdf_bytes


def _make_two_column_pdf_bytes() -> bytes:
    """Create a realistic two-column PDF with faux-bold duplicate headings to test layout parsing."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)

    # Top banner with faux-bold duplicate name
    for dx in (0.0, 0.4):
        page.insert_text((238 + dx, 45), "PRIYA SUNDARAM", fontsize=24)
    page.insert_text((240, 75), "COMPUTER SCIENCE GRADUATE", fontsize=12)

    # Left column (x ~ 45..195)
    for dx in (0.0, 0.3):
        page.insert_text((45 + dx, 180), "CONTACT", fontsize=13)
    page.insert_text((45, 205), "Phone: +91 9876543210", fontsize=10)
    page.insert_text((45, 222), "Email: priya.s@example.com", fontsize=10)
    page.insert_text((45, 239), "LinkedIn Profile: Priya S", fontsize=10)
    page.insert_text((45, 256), "GitHub Profile: priyasundaram99", fontsize=10)

    for dx in (0.0, 0.3):
        page.insert_text((45 + dx, 300), "PERSONAL DETAILS", fontsize=13)
    page.insert_text((45, 325), "Date of Birth: 14.05.2004", fontsize=10)
    page.insert_text((45, 342), "Address: 12 Gandhi Road,", fontsize=10)
    page.insert_text((45, 355), "Madurai - 625001, Tamil Nadu, India", fontsize=10)

    page.insert_text((45, 400), "LANGUAGES", fontsize=13)
    page.insert_text((45, 422), "Tamil", fontsize=10)
    page.insert_text((45, 439), "English", fontsize=10)

    page.insert_text((45, 480), "SKILLS", fontsize=13)
    page.insert_text((45, 502), "MS Office (Word, Excel, PowerPoint)", fontsize=9.5)
    page.insert_text((45, 520), "C, C++, Python", fontsize=10)
    page.insert_text((45, 538), "Problem Solving", fontsize=10)
    page.insert_text((45, 556), "Time Management", fontsize=10)

    # Right column (x ~ 240..540)
    page.insert_text((240, 180), "EDUCATION", fontsize=13)
    page.insert_text((240, 205), "M.Sc. Computer Science (Present)", fontsize=10.5)
    page.insert_text((240, 220), "Madurai Kamaraj College, 2025-2027 | Pursuing", fontsize=10)
    page.insert_text((240, 248), "Bachelor of Computer Science", fontsize=10.5)
    page.insert_text((240, 263), "Madurai Kamaraj College, 2022-2025 | 78%", fontsize=10)
    page.insert_text((240, 290), "HSC (12th)", fontsize=10.5)
    page.insert_text((240, 305), "Model Higher Secondary School, 2020-2022 | 85%", fontsize=10)

    page.insert_text((240, 350), "PROJECTS", fontsize=13)
    page.insert_text((240, 375), "Smart Traffic IoT Monitor", fontsize=10.5)
    page.insert_text((240, 390), "UG Final-Year IoT-based project", fontsize=10)

    page.insert_text((240, 440), "CERTIFICATES & TRAINING", fontsize=13)
    page.insert_text((240, 465), "Power BI Essentials Workshop, Tech Institute (6-8 August 2025)", fontsize=10)
    page.insert_text((240, 495), "Python Industrial Training, CodeLab (10-25 June 2026)", fontsize=10)

    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_pdf_and_docx_extraction_and_skill_synonyms(app):
    sample_text = (
        "Meena Krishnan\n"
        "meena.k@example.com | +91 9876543211\n"
        "Education\n"
        "M.Sc Computer Science, Anna University, 2026\n"
        "Skills\n"
        "Python Programming, JS, Structured Query Language, Machine Learning, Flask\n"
        "Projects\n"
        "• Automated Resume Screener\n"
        "Certifications\n"
        "• AWS Cloud Practitioner\n"
    )
    with tempfile.TemporaryDirectory() as tmp:
        pdf_path = os.path.join(tmp, "resume.pdf")
        with open(pdf_path, "wb") as f:
            f.write(make_sample_pdf_bytes(sample_text))

        raw_pdf = extract_text_from_pdf(pdf_path)
        assert "Python Programming" in raw_pdf

        parsed_pdf = parse_resume(pdf_path, "pdf", SkillExtractor.from_database())
        assert parsed_pdf["email"] == "meena.k@example.com"
        assert parsed_pdf["highest_qualification"] == "M.Sc"
        assert "Python" in parsed_pdf["all_skills"]
        assert "JavaScript" in parsed_pdf["all_skills"]
        assert "SQL" in parsed_pdf["all_skills"]
        assert "Machine Learning" in parsed_pdf["all_skills"]

        docx_path = os.path.join(tmp, "resume.docx")
        with open(docx_path, "wb") as f:
            f.write(make_sample_docx_bytes(sample_text.splitlines()))

        raw_docx = extract_text_from_docx(docx_path)
        assert "Anna University" in raw_docx
        parsed_docx = parse_resume(docx_path, "docx", SkillExtractor.from_database())
        assert "Python" in parsed_docx["all_skills"]


def test_two_column_layout_and_strict_classification(app):
    with tempfile.TemporaryDirectory() as tmp:
        pdf_path = os.path.join(tmp, "two_col.pdf")
        with open(pdf_path, "wb") as f:
            f.write(_make_two_column_pdf_bytes())

        parsed = parse_resume(pdf_path, "pdf", SkillExtractor.from_database())
        assert parsed["full_name"] == "Priya Sundaram"
        assert parsed["date_of_birth"] == "2004-05-14"
        assert "Madurai" in (parsed["address"] or "")
        assert parsed["github_profile"] == "priyasundaram99"
        assert len(parsed["educational_qualifications"]) == 3
        assert parsed["educational_qualifications"][0]["status"] == "Pursuing"
        assert parsed["educational_qualifications"][1]["status"] == "Completed"
        assert "Python" in parsed["programming_languages"]
        assert "Git" not in parsed["all_skills"]
        assert "Power BI" not in parsed["all_skills"]
        assert "MS Office" in parsed["technical_skills"]
        assert "Problem Solving" in parsed["soft_skills"]
        assert parsed["languages"] == ["Tamil", "English"]
        assert len(parsed["projects"]) == 1
        assert parsed["projects"][0]["title"] == "Smart Traffic IoT Monitor"
        assert len(parsed["certifications"]) == 2
        assert parsed["work_experience"] == []
        assert parsed["experience_status"] == "Not mentioned in resume"


def test_original_uploaded_resume_if_present(app):
    orig_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "uploads", "user_3_bf52f0337495.pdf")
    if not os.path.exists(orig_path):
        return
    parsed = parse_resume(orig_path, "pdf", SkillExtractor.from_database())
    assert parsed["full_name"] == "Aathimuthu V"
    assert len(parsed["educational_qualifications"]) == 3
    assert parsed["programming_languages"] == ["C", "C++", "Python"]
    assert "Git" not in parsed["all_skills"]
    assert "Power BI" not in parsed["all_skills"]
    assert "Problem Solving" in parsed["soft_skills"]
    assert parsed["languages"] == ["Tamil", "English"]
    assert len(parsed["projects"]) == 1
    assert parsed["projects"][0]["title"] == "Automatic Speed Reduction System for Two-Wheelers"
    assert len(parsed["certifications"]) == 4
    assert parsed["work_experience"] == []
    assert parsed["experience_status"] == "Not mentioned in resume"


def test_resume_upload_and_invalid_file_rejection(client):
    client.post("/auth/login", data={"email": "arun.kumar@student.demo", "password": "User@123"})

    bad_ext = client.post(
        "/resume/upload",
        data={"resume_file": (io.BytesIO(b"hello world"), "notes.txt")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert b"Unsupported file type" in bad_ext.data

    spoofed = client.post(
        "/resume/upload",
        data={"resume_file": (io.BytesIO(b"NOT_A_REAL_PDF"), "fake.pdf")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert b"Invalid PDF file signature" in spoofed.data

    pdf_bytes = make_sample_pdf_bytes("Arun Kumar\narun@example.com\nM.Sc Computer Science\nSkills: Python, MySQL, Flask")
    ok = client.post(
        "/resume/upload",
        data={"resume_file": (io.BytesIO(pdf_bytes), "arun_resume.pdf")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert ok.status_code == 200
    assert b"Skill Classification &amp; Verification" in ok.data
    assert b"Extraction Confidence Summary" in ok.data


def test_diverse_profiles_commerce_and_diploma(app):
    # 1. Commerce / Accounting DOCX resume (non-CS domain)
    commerce_lines = [
        "Karthik Subramanian",
        "Contact",
        "Email: karthik.bcom@example.com",
        "Phone: +91 9842100112",
        "Education",
        "B.Com, Loyola College, 2021-2024 | 79%",
        "Skills",
        "Tally, Accounting, GST, MS Office (Word, Excel, PowerPoint), Communication",
        "Work Experience",
        "Junior Accounts Executive at ABC Traders - 1.5 years",
        "Languages",
        "Tamil, English, Hindi",
    ]
    with tempfile.TemporaryDirectory() as tmp:
        docx_path = os.path.join(tmp, "commerce.docx")
        with open(docx_path, "wb") as f:
            f.write(make_sample_docx_bytes(commerce_lines))

        parsed = parse_resume(docx_path, "docx", SkillExtractor.from_database())
        assert parsed["full_name"] == "Karthik Subramanian"
        assert parsed["educational_qualifications"][0]["canonical_degree"] == "B.Com"
        assert "Tally" in parsed["domain_skills"]
        assert "Accounting" in parsed["domain_skills"]
        assert "Communication" in parsed["soft_skills"]
        assert parsed["experience_years"] == 1.5
        assert parsed["languages"] == ["Tamil", "English", "Hindi"]
        assert "confidence" in parsed
        assert len(parsed["confidence"]["fields"]) == 12

    # 2. Diploma Engineering resume
    diploma_text = (
        "Suresh Babu\n"
        "Contact\n"
        "suresh.dip@example.com\n"
        "9876501234\n"
        "Education\n"
        "Diploma in Mechanical Engineering, State Polytechnic, 2019-2022\n"
        "Skills\n"
        "AutoCAD, Project Management, Teamwork\n"
        "Work Experience\n"
        "CAD Technician, Precision Works (2 years)\n"
    )
    with tempfile.TemporaryDirectory() as tmp:
        pdf_path = os.path.join(tmp, "diploma.pdf")
        with open(pdf_path, "wb") as f:
            f.write(make_sample_pdf_bytes(diploma_text))
        parsed_dip = parse_resume(pdf_path, "pdf", SkillExtractor.from_database())
        assert parsed_dip["educational_qualifications"][0]["canonical_degree"] == "Diploma"
        assert "AutoCAD" in parsed_dip["domain_skills"]
        assert parsed_dip["experience_years"] == 2.0


def test_skill_verification_workflow_and_matching_isolation(client, app):
    from app.models import PrivateJob, Resume, User
    from app.services.matching_engine import evaluate_private_job_match

    # Register fresh candidate so verified profile starts clean
    client.post(
        "/auth/register",
        data={
            "full_name": "Kavya Menon",
            "email": "kavya@test.demo",
            "password": "Password123",
            "confirm_password": "Password123",
        },
    )

    with tempfile.TemporaryDirectory() as tmp:
        pdf_path = os.path.join(tmp, "kavya.pdf")
        with open(pdf_path, "wb") as f:
            f.write(_make_two_column_pdf_bytes())
        with open(pdf_path, "rb") as f:
            client.post(
                "/resume/upload",
                data={"resume_file": (f, "kavya_resume.pdf")},
                content_type="multipart/form-data",
                follow_redirects=True,
            )

    user = User.query.filter_by(email="kavya@test.demo").first()
    res_rec = Resume.query.filter_by(user_id=user.id).first()
    orig_data = res_rec.get_extracted_data()
    records = orig_data["skill_records"]

    # Confirm certificate-only Power BI is flagged in review_required and NOT auto-verified
    pbi = [r for r in records if r["normalized"] == "Power BI"]
    assert pbi and pbi[0]["source"] == "Found in certification or training"
    assert pbi[0]["confidence"] == "Low Confidence"

    # Submit verification: Verify Python, Reject C++, leave Power BI Pending Verification, Add Flask manually
    form_data = {
        "full_name": "Kavya Menon",
        "phone": "+91 9876543210",
        "highest_qualification": "B.Sc Computer Science",
        "college_university": "Madurai Kamaraj College",
        "graduation_year": "2025",
        "experience_years": "0",
        "category": "General",
        "replace_skills": "1",
        "new_skill_name": "Flask",
        "new_skill_category": "Framework",
        "skill_name[]": [r["normalized"] for r in records],
        "skill_category[]": [r["category"] for r in records],
        "skill_source[]": [r["source"] for r in records],
        "skill_evidence[]": [r["evidence"] for r in records],
        "skill_confidence[]": [r["confidence"] for r in records],
        "skill_original[]": [r["original"] for r in records],
        "skill_status[]": [
            "Verified" if r["normalized"] == "Python"
            else ("Rejected" if r["normalized"] == "C++" else "Pending Verification")
            for r in records
        ],
    }
    post_resp = client.post(f"/resume/results/{res_rec.id}", data=form_data, follow_redirects=True)
    assert post_resp.status_code == 200

    verified_names = set(user.get_verified_skill_names())
    assert "Python" in verified_names
    assert "Flask" in verified_names
    assert "C++" not in verified_names
    assert "Power BI" not in verified_names

    # Original extracted_json remains untouched while verified_json records review choices
    assert res_rec.get_verified_data().get("skills")
    assert "Power BI" not in orig_data["technical_skills"]

    # Matching engine uses ONLY verified skills (Python, Flask)
    job = PrivateJob.query.filter_by(job_code="IND-CAT-PY01").first()
    match = evaluate_private_job_match(user, job)
    assert "Python" in match["matched_skills"]
    assert "Power BI" not in match["matched_skills"]


def test_mobile_resume_upload_unicode_extensionless_and_schema_sync(client, app):
    from app.models import Resume, User
    from app.routes.resume import _strip_nul_bytes
    from app.services.schema_sync import sync_missing_columns

    # New user registers directly (simulating mobile user registering fresh on Render)
    reg = client.post(
        "/auth/register",
        data={
            "full_name": "Mobile Tester",
            "email": "mobile.tester@demo.com",
            "password": "Password123",
            "confirm_password": "Password123",
        },
        follow_redirects=True,
    )
    assert reg.status_code == 200

    pdf_bytes = make_sample_pdf_bytes("Mobile Tester\nmobile@example.com\nB.Sc Computer Science\nSkills: Python, SQL")

    # 1. Unicode filename whose ASCII part becomes just 'pdf' under secure_filename
    r1 = client.post(
        "/resume/upload",
        data={"resume_file": (io.BytesIO(pdf_bytes), "ஆதிமுத்து.pdf")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert r1.status_code == 200
    assert b"Skill Classification &amp; Verification" in r1.data

    # 2. Android content-URI filename with no extension ('document') but valid %PDF magic bytes
    r2 = client.post(
        "/resume/upload",
        data={"resume_file": (io.BytesIO(pdf_bytes), "document")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert r2.status_code == 200
    assert b"Skill Classification &amp; Verification" in r2.data

    user = User.query.filter_by(email="mobile.tester@demo.com").first()
    assert Resume.query.filter_by(user_id=user.id).count() == 2

    # 3. Verify NUL-byte stripping & schema sync idempotency
    cleaned = _strip_nul_bytes({"text": "hello\x00world", "nested": ["a\x00b"]})
    assert cleaned == {"text": "helloworld", "nested": ["ab"]}
    assert sync_missing_columns() == 0
