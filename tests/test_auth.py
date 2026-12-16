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
