def test_all_public_pages_render(client):
    for path in ["/", "/about", "/features", "/contact", "/auth/login", "/auth/register", "/jobs/private", "/jobs/government", "/jobs/private/1", "/jobs/government/1"]:
        resp = client.get(path)
        assert resp.status_code == 200, f"Public page {path} failed with {resp.status_code}"
    home_html = client.get("/").get_data(as_text=True)
    assert "bottom-left-dock" not in home_html

    health = client.get("/health")
    assert health.status_code == 200
    assert health.get_json()["status"] == "ok"

    from config import normalize_database_url
    assert normalize_database_url("postgres://u:p@ep-abc.neon.tech/neondb") == "postgresql://u:p@ep-abc.neon.tech/neondb?sslmode=require"
    assert normalize_database_url("postgresql://u:p@db.xyz.supabase.co:5432/postgres") == "postgresql://u:p@db.xyz.supabase.co:5432/postgres?sslmode=require"


def test_all_user_pages_render(client):
    client.post("/auth/login", data={"email": "arun.kumar@student.demo", "password": "User@123"})
    user_paths = [
        "/dashboard",
        "/profile",
        "/resume/upload",
        "/resume/job-analysis",
        "/jobs/private",
        "/jobs/government",
        "/jobs/government/exams",
        "/jobs/private/1",
        "/jobs/government/1",
        "/jobs/private/matches",
        "/jobs/government/eligibility",
        "/jobs/government/exams",
        "/jobs/government/compare",
        "/jobs/government/dashboard",
        "/jobs/skill-gap",
        "/career/roadmap",
        "/jobs/compare",
        "/saved-jobs",
        "/progress",
        "/reports",
    ]
    for path in user_paths:
        resp = client.get(path)
        assert resp.status_code == 200, f"User page {path} failed with {resp.status_code}"

    # Verify Skill Gap & Roadmap show only Private jobs and post-login bottom dock/sidebar stays intact
    sg_html = client.get("/jobs/skill-gap").get_data(as_text=True)
    assert "Target Private Role" in sg_html
    assert "Or Target Government Post" not in sg_html
    assert client.get("/jobs/skill-gap/government/1").status_code == 302

    rm_html = client.get("/career/roadmap").get_data(as_text=True)
    assert "Government IT & Technical Officer" not in rm_html

    dash_html = client.get("/dashboard").get_data(as_text=True)
    assert "sidebar-bottom" in dash_html and "Logout" in dash_html

    home_auth_html = client.get("/").get_data(as_text=True)
    assert "bottom-left-dock" in home_auth_html and "Logout" in home_auth_html


def test_all_admin_pages_render(client):
    client.post("/auth/login", data={"email": "admin@skillgap.demo", "password": "Admin@123"})
    admin_paths = [
        "/admin/dashboard",
        "/admin/private-jobs",
        "/admin/government-jobs",
        "/admin/gov-sources",
        "/admin/companies",
        "/admin/skills",
        "/admin/notifications",
        "/admin/users",
    ]
    for path in admin_paths:
        resp = client.get(path)
        assert resp.status_code == 200, f"Admin page {path} failed with {resp.status_code}"
