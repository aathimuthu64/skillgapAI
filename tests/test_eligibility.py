from datetime import date
from app.extensions import db
from app.models import GovernmentJob, User, UserProfile
from app.services.eligibility_engine import evaluate_government_eligibility


def test_government_eligibility_deterministic_states(app):
    # 1. Candidate (OBC, DOB 2002-05-14, M.Sc CS, 0.5 yr exp) vs CSIR-IIIM-2026 (no extra other_conditions)
    demo_user = User.query.filter_by(email="arun.kumar@student.demo").first()
    csir_job = GovernmentJob.query.filter_by(notification_number="CSIR-IIIM-2026").first()
    res_ok = evaluate_government_eligibility(demo_user, csir_job)
    assert res_ok["status"] == "Eligible"

    # 2. Same candidate vs MeitY / CERT-In Scientist 'B' (has Written Exam & Interview condition) -> Manual Verification Required
    meity_job = GovernmentJob.query.filter_by(notification_number="MEITY-CERTIN-2026").first()
    res_manual = evaluate_government_eligibility(demo_user, meity_job)
    assert res_manual["status"] == "Manual Verification Required"

    # 3. User missing DOB and Qualification -> More Information Required
    u_incomplete = User(full_name="Incomplete User", email="inc@test.com", role="user")
    u_incomplete.set_password("Pass@123")
    db.session.add(u_incomplete)
    db.session.flush()
    db.session.add(UserProfile(user_id=u_incomplete.id, category=None, date_of_birth=None))
    db.session.commit()
    res_more = evaluate_government_eligibility(u_incomplete, csir_job)
    assert res_more["status"] == "Needs More Information"

    # 4. Overage General candidate -> Not Eligible
    u_overage = User(full_name="Senior Candidate", email="old@test.com", role="user")
    u_overage.set_password("Pass@123")
    db.session.add(u_overage)
    db.session.flush()
    db.session.add(
        UserProfile(
            user_id=u_overage.id,
            date_of_birth=date(1985, 1, 1),
            category="General",
            highest_qualification="M.Sc Computer Science",
            has_educational_certificates=True,
        )
    )
    db.session.commit()
    res_fail = evaluate_government_eligibility(u_overage, csir_job)
    assert res_fail["status"] == "Not Eligible"


def test_qualification_levels_10th_12th_bcom_eligibility(app):
    # 10th pass user -> eligible for SSC MTS (10th), NOT eligible for SSC CHSL (12th) or TNPSC Group 2 (Degree)
    u10 = User(full_name="Tenth Student", email="tenth@test.com", role="user")
    u10.set_password("Pass@123")
    db.session.add(u10)
    db.session.flush()
    db.session.add(
        UserProfile(
            user_id=u10.id,
            date_of_birth=date(2005, 6, 1),
            category="General",
            highest_qualification="10th / SSLC",
            has_educational_certificates=True,
        )
    )
    db.session.commit()

    ssc_mts = GovernmentJob.query.filter_by(notification_number="SSC-MTS-HAV").first()
    ssc_chsl = GovernmentJob.query.filter_by(notification_number="SSC-CHSL-10P2").first()
    tnpsc_g2 = GovernmentJob.query.filter_by(notification_number="TNPSC-GRP2-2A").first()
    meity = GovernmentJob.query.filter_by(notification_number="MEITY-CERTIN-2026").first()

    assert evaluate_government_eligibility(u10, ssc_mts)["status"] == "Eligible"
    assert evaluate_government_eligibility(u10, ssc_chsl)["status"] == "Not Eligible"
    assert evaluate_government_eligibility(u10, tnpsc_g2)["status"] == "Not Eligible"

    # 12th pass user -> eligible for SSC MTS (10th) and SSC CHSL (Manual verify due to typing), NOT TNPSC Group 2
    u12 = User(full_name="Twelfth Student", email="twelfth@test.com", role="user")
    u12.set_password("Pass@123")
    db.session.add(u12)
    db.session.flush()
    db.session.add(
        UserProfile(
            user_id=u12.id,
            date_of_birth=date(2004, 6, 1),
            category="General",
            highest_qualification="12th / HSC",
            has_educational_certificates=True,
        )
    )
    db.session.commit()

    assert evaluate_government_eligibility(u12, ssc_mts)["status"] == "Eligible"
    assert evaluate_government_eligibility(u12, ssc_chsl)["status"] == "Manual Verification Required"
    assert evaluate_government_eligibility(u12, tnpsc_g2)["status"] == "Not Eligible"

    # B.Com graduate -> eligible for Any Degree (TNPSC Group 2 -> Manual verify due to Prelims/Mains), NOT MeitY CS Scientist
    ubcom = User(full_name="BCom Graduate", email="bcom@test.com", role="user")
    ubcom.set_password("Pass@123")
    db.session.add(ubcom)
    db.session.flush()
    db.session.add(
        UserProfile(
            user_id=ubcom.id,
            date_of_birth=date(2001, 6, 1),
            category="BC",
            highest_qualification="B.Com (Bachelor of Commerce)",
            has_community_certificate=True,
            has_educational_certificates=True,
        )
    )
    db.session.commit()

    assert evaluate_government_eligibility(ubcom, tnpsc_g2)["status"] == "Manual Verification Required"
    assert evaluate_government_eligibility(ubcom, meity)["status"] == "Not Eligible"


def test_gov_hierarchy_phd_specific_subjects_diploma_gender_and_ncl(app):
    from datetime import timedelta
    from app.models import Education
    from app.services.gov_lifecycle_service import today_ist

    ref = today_ist()

    def _gj(nnum, qual, **kw):
        j = GovernmentJob(
            recruitment_name=kw.get("name", f"Rec {nnum}"),
            department="Test Authority",
            post_name=f"Post {nnum}",
            notification_number=nnum,
            educational_qualification=qual,
            min_age=18,
            max_age=40,
            age_cutoff_date=date(ref.year, 7, 1),
            category_relaxations_json='{"General": 0, "OBC": 3, "SC": 5}',
            required_certificates=kw.get("certs", "Degree Certificate"),
            other_conditions=kw.get("other"),
            experience_required_years=0.0,
            location="All India",
            application_start_date=ref - timedelta(days=1),
            application_last_date=ref + timedelta(days=15),
            official_notification_url="https://ssc.gov.in",
            application_url="https://ssc.gov.in",
            source="ssc.gov.in",
            last_verified_date=ref,
            verification_status="Confirmed",
            recruitment_status="Application Open",
        )
        db.session.add(j)
        db.session.flush()
        return j

    j_phd = _gj("HIER-PHD", "Ph.D in Computer Science")
    j_pg_math = _gj("HIER-PG-MATH", "M.Sc Mathematics")
    j_ug_cs = _gj("HIER-UG-CS", "B.Sc Computer Science")
    j_ug_any = _gj("HIER-UG-ANY", "Any Bachelor's Degree")
    j_diploma = _gj("HIER-DIP-MECH", "Diploma in Mechanical Engineering")
    j_10th = _gj("HIER-10TH", "10th / SSLC Pass")
    j_women = _gj("HIER-WOMEN", "Any Bachelor's Degree", other="Female candidates only")
    j_ncl = _gj("HIER-NCL", "Any Bachelor's Degree", certs="Degree & OBC Non-Creamy Layer (NCL) Certificate")
    db.session.commit()

    # PhD CS candidate (also holds PG CS & UG CS, NO Mechanical Diploma, ZERO programming skills)
    u_phd = User(full_name="Dr Scholar", email="phd@test.com", role="user")
    u_phd.set_password("Pass@123")
    db.session.add(u_phd)
    db.session.flush()
    db.session.add(
        UserProfile(
            user_id=u_phd.id,
            date_of_birth=date(ref.year - 28, 1, 1),
            category="General",
            gender="Male",
            has_educational_certificates=True,
        )
    )
    db.session.add(Education(user_id=u_phd.id, degree="Ph.D", specialization="Computer Science", status="Completed"))
    db.session.add(Education(user_id=u_phd.id, degree="M.Sc", specialization="Computer Science", status="Completed"))
    db.session.add(Education(user_id=u_phd.id, degree="B.Sc", specialization="Computer Science", status="Completed"))
    db.session.commit()

    assert evaluate_government_eligibility(u_phd, j_phd)["status"] == "Eligible"
    assert evaluate_government_eligibility(u_phd, j_ug_cs)["status"] == "Eligible"
    assert evaluate_government_eligibility(u_phd, j_ug_any)["status"] == "Eligible"
    assert evaluate_government_eligibility(u_phd, j_10th)["status"] == "Eligible"
    # Specific PG Math must reject CS PhD/M.Sc; independent Diploma Mechanical must reject without Diploma
    assert evaluate_government_eligibility(u_phd, j_pg_math)["status"] == "Not Eligible"
    assert evaluate_government_eligibility(u_phd, j_diploma)["status"] == "Not Eligible"
    # Gender restriction
    assert evaluate_government_eligibility(u_phd, j_women)["status"] == "Not Eligible"

    # Candidate with OBC without NCL -> Manual Verification Required on NCL notification
    u_obc = User(full_name="OBC Candidate", email="obcncl@test.com", role="user")
    u_obc.set_password("Pass@123")
    db.session.add(u_obc)
    db.session.flush()
    db.session.add(
        UserProfile(
            user_id=u_obc.id,
            date_of_birth=date(ref.year - 24, 1, 1),
            category="OBC",
            gender="Female",
            has_community_certificate=True,
            has_ncl_certificate=False,
            has_educational_certificates=True,
        )
    )
    db.session.add(Education(user_id=u_obc.id, degree="B.A", specialization="History", status="Completed"))
    db.session.commit()

    assert evaluate_government_eligibility(u_obc, j_women)["status"] == "Eligible"
    assert evaluate_government_eligibility(u_obc, j_ncl)["status"] == "Manual Verification Required"


def test_eleven_qualification_categories_classification(app):
    from app.services.eligibility_engine import QUALIFICATION_TYPES, classify_government_qualification

    samples = {
        "10th / SSLC Pass": "Any 10th Pass",
        "12th / HSC (10+2 Pass)": "Any 12th Pass",
        "Any Diploma / 3-Year Diploma": "Any Diploma",
        "Diploma in Mechanical Engineering": "Specific Diploma",
        "Any Bachelor's Degree": "Any Undergraduate Degree",
        "B.Sc Computer Science": "Specific Undergraduate Degree",
        "Any Postgraduate Degree": "Any Postgraduate Degree",
        "M.Sc Mathematics": "Specific Postgraduate Degree",
        "Ph.D in Computer Science": "PhD",
        "ITI (NCVT/SCVT) in Electrician": "ITI / Professional / Technical Qualifications",
        "Equivalent recognized qualification approved by UGC": "Equivalent Qualifications",
    }
    observed_categories = set()
    for text, expected_cat in samples.items():
        actual = classify_government_qualification(text)
        assert actual == expected_cat, f"Expected {expected_cat} for {text!r}, got {actual!r}"
        observed_categories.add(actual)

    assert observed_categories == set(QUALIFICATION_TYPES)


def test_any_degree_any_pg_specific_degree_and_lower_hierarchy(app):
    from datetime import timedelta
    from app.models import Education
    from app.services.gov_lifecycle_service import today_ist

    ref = today_ist()

    def _make_job(nnum, qual, max_age=35):
        j = GovernmentJob(
            recruitment_name=f"Notice {nnum}",
            department="Official Commission",
            post_name=f"Officer {nnum}",
            notification_number=nnum,
            educational_qualification=qual,
            min_age=18,
            max_age=max_age,
            age_cutoff_date=date(ref.year, 7, 1),
            category_relaxations_json='{"General": 0, "OBC": 3, "SC": 5}',
            required_certificates="Degree Certificate",
            experience_required_years=0.0,
            location="All India",
            application_start_date=ref - timedelta(days=2),
            application_last_date=ref + timedelta(days=20),
            official_notification_url="https://upsc.gov.in",
            application_url="https://upsc.gov.in",
            source="upsc.gov.in",
            last_verified_date=ref,
            verification_status="Confirmed",
            recruitment_status="Application Open",
        )
        db.session.add(j)
        db.session.flush()
        return j

    j_any_ug = _make_job("RULE-A-ANY-UG", "Any Bachelor's Degree")
    j_any_pg = _make_job("RULE-B-ANY-PG", "Any Postgraduate Degree")
    j_spec_pg_math = _make_job("RULE-C-MSC-MATH", "M.Sc Mathematics")
    j_any_dip = _make_job("RULE-DIP-ANY", "Any Diploma")
    j_spec_dip = _make_job("RULE-DIP-MECH", "Diploma in Mechanical Engineering")
    j_12th = _make_job("RULE-D-12TH", "12th / HSC Pass")
    j_10th = _make_job("RULE-D-10TH", "10th / SSLC Pass")
    j_any_ug_young = _make_job("RULE-F-AGE", "Any Bachelor's Degree", max_age=21)
    db.session.commit()

    def _make_cand(idx, degree, spec="", age_years=25):
        u = User(full_name=f"Cand {idx}", email=f"cand{idx}@test.com", role="user")
        u.set_password("Pass@123")
        db.session.add(u)
        db.session.flush()
        db.session.add(
            UserProfile(
                user_id=u.id,
                date_of_birth=date(ref.year - age_years, 1, 1),
                category="General",
                has_educational_certificates=True,
            )
        )
        db.session.add(Education(user_id=u.id, degree=degree, specialization=spec, status="Completed"))
        db.session.commit()
        return u

    # Rule A: ALL diverse Bachelor's degrees satisfy Any Bachelor's Degree
    ug_degrees = [
        ("B.Sc", "Computer Science"),
        ("B.A", "English"),
        ("B.Com", ""),
        ("BBA", ""),
        ("BCA", ""),
        ("B.E", "Electronics"),
        ("B.Tech", "Information Technology"),
    ]
    for i, (deg, spec) in enumerate(ug_degrees, start=1):
        cand = _make_cand(f"ug_{i}", deg, spec)
        res = evaluate_government_eligibility(cand, j_any_ug)
        assert res["status"] == "Eligible", f"UG {deg} {spec} failed Any Degree: {res}"
        assert res["qualification_type"] == "Any Undergraduate Degree"
        assert "Any Undergraduate Degree" in res["qualification_match_basis"]
        # Rule F: same candidate fails if max_age violated
        age_res = evaluate_government_eligibility(cand, j_any_ug_young)
        assert age_res["status"] == "Not Eligible"

    # Rule B: ALL diverse PG degrees satisfy Any Postgraduate Degree
    pg_degrees = [
        ("M.Sc", "Computer Science"),
        ("M.Sc", "Mathematics"),
        ("M.A", "English"),
        ("M.Com", ""),
        ("MBA", "Finance"),
        ("MCA", ""),
    ]
    for i, (deg, spec) in enumerate(pg_degrees, start=1):
        cand = _make_cand(f"pg_{i}", deg, spec)
        res_pg = evaluate_government_eligibility(cand, j_any_pg)
        assert res_pg["status"] == "Eligible", f"PG {deg} {spec} failed Any PG: {res_pg}"
        assert res_pg["qualification_type"] == "Any Postgraduate Degree"
        assert "Any Postgraduate Degree" in res_pg["qualification_match_basis"]

        # Rule D: PG candidate also matches lower open levels (Any UG, 12th, 10th)
        res_ug = evaluate_government_eligibility(cand, j_any_ug)
        res_12 = evaluate_government_eligibility(cand, j_12th)
        res_10 = evaluate_government_eligibility(cand, j_10th)
        assert res_ug["status"] == "Eligible"
        assert "Lower Qualification Hierarchy" in res_ug["qualification_match_basis"]
        assert res_12["status"] == "Eligible"
        assert res_10["status"] == "Eligible"

        # Rule C: Specific degree M.Sc Mathematics accepts ONLY M.Sc Mathematics, rejects M.Sc CS / MBA / MA
        res_math = evaluate_government_eligibility(cand, j_spec_pg_math)
        if deg == "M.Sc" and spec == "Mathematics":
            assert res_math["status"] == "Eligible"
            assert "Specific Postgraduate Degree" in res_math["qualification_match_basis"]
        else:
            assert res_math["status"] == "Not Eligible"

    # Any Diploma vs Specific Diploma
    cand_dip = _make_cand("dip_ece", "Diploma", "Electronics and Communication Engineering")
    res_any_dip = evaluate_government_eligibility(cand_dip, j_any_dip)
    res_mech_dip = evaluate_government_eligibility(cand_dip, j_spec_dip)
    assert res_any_dip["status"] == "Eligible"
    assert "Any Diploma" in res_any_dip["qualification_match_basis"]
    assert res_mech_dip["status"] == "Not Eligible"
