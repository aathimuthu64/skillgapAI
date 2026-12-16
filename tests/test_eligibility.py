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
