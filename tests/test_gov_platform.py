from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch
import requests
from app.extensions import db
from app.models import (
    Education,
    GovernmentJob,
    GovernmentJobRevision,
    GovernmentSource,
    GovernmentSyncLog,
    User,
    UserProfile,
)
from app.services.eligibility_engine import evaluate_government_eligibility
from app.services.gov_lifecycle_service import (
    compute_lifecycle_status,
    run_lifecycle_refresh,
    today_ist,
    upsert_government_notification,
)
from app.services.gov_source_adapters import get_adapter_for_source


def _make_gov_job(nnum: str, start_offset: int, last_offset: int, **kwargs) -> GovernmentJob:
    ref = today_ist()
    gj = GovernmentJob(
        recruitment_name=kwargs.get("recruitment_name", f"Recruitment {nnum}"),
        department=kwargs.get("department", "Central Recruitment Authority"),
        post_name=kwargs.get("post_name", f"Officer {nnum}"),
        notification_number=nnum,
        recruitment_board=kwargs.get("recruitment_board", "SSC"),
        exam_category=kwargs.get("exam_category", "SSC"),
        job_type=kwargs.get("job_type", "Non-Technical"),
        educational_qualification=kwargs.get("educational_qualification", "Any Bachelor's Degree"),
        min_age=kwargs.get("min_age", 18),
        max_age=kwargs.get("max_age", 30),
        age_cutoff_date=kwargs.get("age_cutoff_date", date(ref.year, 8, 1)),
        category_relaxations_json='{"General": 0, "OBC": 3, "SC": 5, "ST": 5}',
        required_certificates=kwargs.get("required_certificates", "Degree Marksheets"),
        experience_required_years=kwargs.get("experience_required_years", 0.0),
        other_conditions=kwargs.get("other_conditions"),
        location=kwargs.get("location", "All India"),
        state_name=kwargs.get("state_name", "All India"),
        salary_pay_level=kwargs.get("salary_pay_level"),
        total_vacancies=kwargs.get("total_vacancies"),
        vacancies_display=kwargs.get("vacancies_display", "Not Specified in Official Notification"),
        application_start_date=ref + timedelta(days=start_offset),
        application_last_date=ref + timedelta(days=last_offset),
        exam_date=kwargs.get("exam_date"),
        official_notification_url=kwargs.get("official_notification_url", "https://ssc.gov.in"),
        application_url=kwargs.get("application_url", "https://ssc.gov.in"),
        source=kwargs.get("source", "ssc.gov.in"),
        last_verified_date=ref,
        last_verified_at=datetime.now(timezone.utc).replace(tzinfo=None),
        verification_status=kwargs.get("verification_status", "Confirmed"),
        recruitment_status=kwargs.get("recruitment_status", "Application Open"),
        is_demo_data=False,
    )
    db.session.add(gj)
    db.session.flush()
    return gj


def test_scenarios_1_to_7_lifecycle_and_exam_tracker(app, client):
    ref = today_ist()
    # 1. Newly announced -> Upcoming (starts in 10 days)
    upcoming = _make_gov_job("TEST-UPCOMING-01", start_offset=10, last_offset=40, recruitment_name="Upcoming SSC Notice")
    # 2. Currently open (starts -5 days, ends +12 days)
    opened = _make_gov_job("TEST-OPEN-02", start_offset=-5, last_offset=12, recruitment_name="Open RRB Drive")
    # 3. Expired deadline -> auto-archived (ended -3 days ago)
    expired = _make_gov_job("TEST-EXPIRED-03", start_offset=-30, last_offset=-3, recruitment_name="Expired Drive 03")
    # 7. Notification without published exam date
    no_exam_dt = _make_gov_job("TEST-NOEXAM-07", start_offset=-2, last_offset=15, exam_date=None, recruitment_name="No Exam Date Notice")
    db.session.commit()

    summary = run_lifecycle_refresh(trigger_type="test", ref_date=ref)
    assert summary["archived"] >= 1

    db.session.refresh(upcoming)
    db.session.refresh(opened)
    db.session.refresh(expired)
    assert upcoming.recruitment_status == "Upcoming" and upcoming.is_archived is False
    assert opened.recruitment_status == "Application Open" and opened.is_archived is False
    assert expired.recruitment_status == "Application Closed" and expired.is_archived is True

    # Verify expired disappeared from Active Jobs and moved into Archived Jobs
    resp_active = client.get("/jobs/government?view=active")
    assert b"Expired Drive 03" not in resp_active.data
    resp_arch = client.get("/jobs/government?view=archived")
    assert b"Expired Drive 03" in resp_arch.data

    # 4. Revised deadline extends expired notification back into Active Jobs & logs audit revision
    client.post("/auth/login", data={"email": "admin@skillgap.demo", "password": "Admin@123"})
    new_dl = (ref + timedelta(days=20)).strftime("%Y-%m-%d")
    client.post(
        "/admin/government-jobs",
        data={
            "action": "update_lifecycle",
            "job_id": expired.id,
            "new_last_date": new_dl,
            "revision_note": "Official Corrigendum Deadline Extension",
        },
    )
    db.session.refresh(expired)
    assert expired.is_archived is False
    assert expired.recruitment_status == "Application Open"
    assert GovernmentJobRevision.query.filter_by(government_job_id=expired.id, changed_field="application_last_date").first() is not None

    # 5. Postponed examination stays visible & status preserved by lifecycle refresh
    client.post(
        "/admin/government-jobs",
        data={
            "action": "update_lifecycle",
            "job_id": opened.id,
            "new_status": "Postponed",
            "revision_note": "Exam postponed per official board notice",
        },
    )
    run_lifecycle_refresh(trigger_type="test", ref_date=ref)
    db.session.refresh(opened)
    assert opened.recruitment_status == "Postponed"
    assert opened.is_archived is False

    # 6. Cancelled recruitment is automatically archived
    client.post(
        "/admin/government-jobs",
        data={
            "action": "update_lifecycle",
            "job_id": upcoming.id,
            "new_status": "Cancelled",
            "revision_note": "Notification withdrawn officially",
        },
    )
    db.session.refresh(upcoming)
    assert upcoming.recruitment_status == "Cancelled"
    assert upcoming.is_archived is True

    # 7. Exam tracker never guesses missing exam dates
    resp_exams = client.get("/jobs/government/exams")
    assert resp_exams.status_code == 200
    assert b"No Exam Date Notice" in resp_exams.data
    assert b"Not Specified in Official Notification" in resp_exams.data


def test_scenarios_8_to_11_candidate_eligibility_cases(app):
    job = _make_gov_job(
        "TEST-ELIG-RULE-08",
        start_offset=-2,
        last_offset=14,
        educational_qualification="Any Bachelor's Degree",
        min_age=20,
        max_age=30,
        age_cutoff_date=date(today_ist().year, 7, 1),
    )
    db.session.commit()

    # 8. Meets all eligibility conditions -> Eligible
    u8 = User(full_name="Eligible Graduate", email="elig8@test.com", role="user")
    u8.set_password("Pass@123")
    db.session.add(u8)
    db.session.flush()
    db.session.add(UserProfile(user_id=u8.id, date_of_birth=date(today_ist().year - 24, 5, 1), category="General", has_educational_certificates=True, location="Chennai, Tamil Nadu"))
    db.session.add(Education(user_id=u8.id, degree="B.Sc", specialization="Mathematics", status="Completed"))
    db.session.commit()
    assert evaluate_government_eligibility(u8, job)["status"] == "Eligible"

    # 9. Fails age condition -> Not Eligible
    u9 = User(full_name="Overage User", email="over9@test.com", role="user")
    u9.set_password("Pass@123")
    db.session.add(u9)
    db.session.flush()
    db.session.add(UserProfile(user_id=u9.id, date_of_birth=date(today_ist().year - 38, 1, 1), category="General", has_educational_certificates=True))
    db.session.add(Education(user_id=u9.id, degree="B.A", specialization="History", status="Completed"))
    db.session.commit()
    res9 = evaluate_government_eligibility(u9, job)
    assert res9["status"] == "Not Eligible"
    assert any("Age on Cutoff Date" in c for c in res9["failed_conditions"])

    # 10. Ongoing / Pursuing qualification -> never assumed completed!
    u10_p = User(full_name="Pursuing Student", email="pursue10@test.com", role="user")
    u10_p.set_password("Pass@123")
    db.session.add(u10_p)
    db.session.flush()
    db.session.add(UserProfile(user_id=u10_p.id, date_of_birth=date(today_ist().year - 21, 5, 1), category="General", has_educational_certificates=True))
    db.session.add(Education(user_id=u10_p.id, degree="12th / HSC", status="Completed"))
    db.session.add(Education(user_id=u10_p.id, degree="B.Tech", specialization="Computer Science", status="Pursuing"))
    db.session.commit()
    res10 = evaluate_government_eligibility(u10_p, job)
    assert res10["status"] == "Not Eligible"
    assert any("Pursuing" in chk["explanation"] for chk in res10["checks"])

    # 11. Category missing -> Needs More Information
    u11 = User(full_name="No Category", email="nocat11@test.com", role="user")
    u11.set_password("Pass@123")
    db.session.add(u11)
    db.session.flush()
    db.session.add(UserProfile(user_id=u11.id, date_of_birth=date(today_ist().year - 24, 5, 1), category="", has_educational_certificates=True))
    db.session.add(Education(user_id=u11.id, degree="B.Sc", status="Completed"))
    db.session.commit()
    assert evaluate_government_eligibility(u11, job)["status"] == "Needs More Information"


def test_scenario_12_compare_multiple_gov_jobs(app, client):
    j1 = _make_gov_job(
        "COMP-J1",
        start_offset=-1,
        last_offset=10,
        recruitment_name="Compare Notice Alpha",
        total_vacancies=250,
        vacancies_display="250 Posts",
        salary_pay_level="Level-7 (₹44,900)",
        application_fee="₹100",
    )
    j2 = _make_gov_job(
        "COMP-J2",
        start_offset=-1,
        last_offset=25,
        recruitment_name="Compare Notice Beta",
        total_vacancies=None,
        vacancies_display="Not Specified in Official Notification",
        salary_pay_level=None,
        application_fee=None,
    )
    db.session.commit()

    client.post("/auth/login", data={"email": "arun.kumar@student.demo", "password": "User@123"})
    resp = client.get(f"/jobs/government/compare?job_ids={j1.id}&job_ids={j2.id}")
    assert resp.status_code == 200
    assert b"Compare Notice Alpha" in resp.data
    assert b"Compare Notice Beta" in resp.data
    assert b"Not Specified in Official Notification" in resp.data
    assert b"Differs" in resp.data


def test_scenarios_13_and_14_unavailable_source_and_duplicate_conflict(app):
    # 13. Unavailable official source must NOT invent data and logs Unavailable status
    src = GovernmentSource.query.filter_by(short_code="SSC").first()
    assert src is not None
    adapter = get_adapter_for_source(src)
    with patch.object(adapter.session, "get", side_effect=requests.RequestException("Connection timed out")):
        res = adapter.fetch_and_sync(trigger_type="test")
    assert res["status"] == "Unavailable"
    assert res["discovered"] == 0
    latest_log = GovernmentSyncLog.query.filter_by(source_id=src.id).order_by(GovernmentSyncLog.id.desc()).first()
    assert latest_log.status == "Unavailable"

    # 14. Duplicate notification from different pages + conflicting date detection
    ref = today_ist()
    payload1 = {
        "notification_number": "DUP-CONFLICT-2026",
        "recruitment_name": "Duplicate Authority Test Notice",
        "department": "Central Testing Board",
        "post_name": "Assistant Tester",
        "educational_qualification": "Any Bachelor's Degree",
        "application_start_date": ref,
        "application_last_date": ref + timedelta(days=15),
        "official_notification_url": "https://board.gov.in/page1",
        "application_url": "https://board.gov.in/apply",
        "source": "board.gov.in/page1",
        "verification_status": "Confirmed",
    }
    outcome1 = upsert_government_notification(payload1, source_org=src)
    db.session.commit()
    assert outcome1 == "discovered"
    assert GovernmentJob.query.filter_by(notification_number="DUP-CONFLICT-2026").count() == 1

    # Second ingest of SAME notification number from page 2 with identical date -> duplicate updated, no second row
    payload2 = dict(payload1)
    payload2["official_notification_url"] = "https://board.gov.in/page2"
    payload2["source"] = "board.gov.in/page2"
    outcome2 = upsert_government_notification(payload2, source_org=src)
    db.session.commit()
    assert outcome2 == "duplicate"
    assert GovernmentJob.query.filter_by(notification_number="DUP-CONFLICT-2026").count() == 1

    # Third ingest with conflicting closing date from page 2 -> flagged Conflicting, never silently overwritten
    payload3 = dict(payload2)
    payload3["application_last_date"] = ref + timedelta(days=25)
    outcome3 = upsert_government_notification(payload3, source_org=src)
    db.session.commit()
    assert outcome3 == "conflict"
    rec = GovernmentJob.query.filter_by(notification_number="DUP-CONFLICT-2026").first()
    assert rec.verification_status == "Conflicting"
    assert GovernmentJob.query.filter_by(notification_number="DUP-CONFLICT-2026").count() == 1
