def test_rbac_blocks_normal_user_from_admin(client):
    client.post("/auth/login", data={"email": "arun.kumar@student.demo", "password": "User@123"})
    resp = client.get("/admin/dashboard")
    assert resp.status_code == 403

    # Admin can access
    client.get("/auth/logout")
    client.post("/auth/login", data={"email": "admin@skillgap.demo", "password": "Admin@123"})
    admin_resp = client.get("/admin/dashboard")
    assert admin_resp.status_code == 200
    assert b"Administrator Analytics Dashboard" in admin_resp.data


def test_pdf_report_download(client):
    client.post("/auth/login", data={"email": "arun.kumar@student.demo", "password": "User@123"})
    resp = client.get("/reports/download-pdf")
    assert resp.status_code == 200
    assert resp.mimetype == "application/pdf"
    assert resp.data.startswith(b"%PDF")
