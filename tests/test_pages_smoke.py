def test_all_public_pages_render(client):
    for path in ["/", "/about", "/features", "/contact", "/auth/login", "/auth/register", "/jobs/private", "/jobs/government", "/jobs/private/1", "/jobs/government/1"]:
        resp = client.get(path)
        assert resp.status_code == 200, f"Public page {path} failed with {resp.status_code}"


def test_all_user_pages_render(client):
    client.post("/auth/login", data={"email": "arun.kumar@student.demo", "password": "User@123"})
    user_paths = [
        "/dashboard",
        "/profile",
        "/resume/upload",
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
