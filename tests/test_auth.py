from app.models import User


def test_password_hashing(app):
    u = User(full_name="Test Student", email="hash@test.com", role="user")
    u.set_password("SecretPass123")
    assert u.password_hash != "SecretPass123"
    assert u.check_password("SecretPass123") is True
    assert u.check_password("WrongPass") is False


def test_user_registration_and_login(client, app):
    resp = client.post(
        "/auth/register",
        data={
            "full_name": "Divya Nair",
            "email": "divya@student.demo",
            "password": "Password123",
            "confirm_password": "Password123",
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"Account created successfully" in resp.data

    # Logout and login again
    client.get("/auth/logout", follow_redirects=True)
    login_resp = client.post(
        "/auth/login",
        data={"email": "divya@student.demo", "password": "Password123"},
        follow_redirects=True,
    )
    assert login_resp.status_code == 200
    assert b"Welcome, Divya Nair" in login_resp.data


def test_invalid_login_rejected(client):
    resp = client.post(
        "/auth/login",
        data={"email": "arun.kumar@student.demo", "password": "WrongPassword"},
        follow_redirects=True,
    )
    assert b"Invalid email or password" in resp.data


def test_mobile_proxy_csrf_login_and_graceful_token_recovery(app):
    import re
    from config import TestingConfig
    from app import create_app

    class CsrfProxyConfig(TestingConfig):
        WTF_CSRF_ENABLED = True

    csrf_app = create_app(CsrfProxyConfig)
    csrf_app.config["SQLALCHEMY_DATABASE_URI"] = app.config["SQLALCHEMY_DATABASE_URI"]
    with csrf_app.app_context():
        from app.extensions import db
        from app.services.seed_service import seed_all_demo_data

        db.create_all()
        seed_all_demo_data(fetch_live=False)

    mobile_headers = {
        "User-Agent": "Mozilla/5.0 (Linux; Android 14; Mobile) Chrome/130.0.0.0 Mobile Safari/537.36",
        "X-Forwarded-Proto": "https",
        "X-Forwarded-Host": "skillgapai.onrender.com",
    }
    tc = csrf_app.test_client()

    # 1. Missing CSRF token recovers cleanly instead of failing with raw 400
    bad_post = tc.post(
        "/auth/login",
        data={"email": "arun.kumar@student.demo", "password": "User@123"},
        headers=mobile_headers,
        follow_redirects=True,
    )
    assert bad_post.status_code == 200
    assert b"Security token" in bad_post.data or b"Session expired" in bad_post.data

    # 2. Valid CSRF token behind HTTPS proxy + mobile Referer logs in smoothly to Dashboard
    get_page = tc.get("/auth/login", headers=mobile_headers)
    m = re.search(rb'name="csrf_token"[^>]*value="([^"]+)"', get_page.data)
    assert m is not None
    token = m.group(1).decode("utf-8")

    ok_post = tc.post(
        "/auth/login",
        data={"csrf_token": token, "email": "arun.kumar@student.demo", "password": "User@123"},
        headers={**mobile_headers, "Referer": "https://skillgapai.onrender.com/auth/login"},
        follow_redirects=True,
    )
    assert ok_post.status_code == 200
    assert b"Welcome" in ok_post.data
