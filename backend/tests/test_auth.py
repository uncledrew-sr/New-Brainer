import os
from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from app.main import app, db
from app.models import Base, engine, SessionLocal, UserSession, Profile


def setup_function():
    Base.metadata.create_all(bind=engine)


def test_login_creates_session_and_sets_cookie():
    client = TestClient(app)
    response = client.post("/v1/auth/login", json={"username": "alice-session"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["user_id"] == "alice-session"
    assert "token" in data
    assert "nb_session" in response.cookies


def test_session_cookie_authenticates_protected_endpoints():
    client = TestClient(app)
    login_res = client.post("/v1/auth/login", json={"username": "bob-cookie"})
    token = login_res.json()["token"]

    client.cookies.set("nb_session", token)
    me_res = client.get("/v1/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["user_id"] == "bob-cookie"
    assert me_res.json()["is_authenticated"] is True

    settings_res = client.get("/v1/settings")
    assert settings_res.status_code == 200
    assert settings_res.json()["allow_save"] is True


def test_bearer_token_authenticates_protected_endpoints():
    client = TestClient(app)
    login_res = client.post("/v1/auth/login", json={"username": "charlie-bearer"})
    token = login_res.json()["token"]

    me_res = client.get("/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["user_id"] == "charlie-bearer"


def test_logout_invalidates_session():
    client = TestClient(app)
    login_res = client.post("/v1/auth/login", json={"username": "david-logout"})
    token = login_res.json()["token"]

    # Logout with bearer
    logout_res = client.post("/v1/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert logout_res.status_code == 200
    assert logout_res.json() == {"status": "ok"}

    # Attempt to access with old token must be 401
    me_res = client.get("/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 401
    assert me_res.json()["detail"]["code"] == "authentication_required"


def test_tampered_or_invalid_token_is_rejected():
    client = TestClient(app)
    me_res = client.get("/v1/auth/me", headers={"Authorization": "Bearer not-a-real-token"})
    assert me_res.status_code == 401
    assert me_res.json()["detail"]["code"] == "authentication_required"


def test_strict_mode_without_demo_auth(monkeypatch):
    monkeypatch.setenv("ALLOW_DEMO_AUTH", "false")
    client = TestClient(app)

    # Without token -> 401
    unauth_res = client.get("/v1/settings")
    assert unauth_res.status_code == 401
    assert unauth_res.json()["detail"]["code"] == "authentication_required"

    # With login -> 200
    login_res = client.post("/v1/auth/login", json={"username": "strict-user"})
    token = login_res.json()["token"]

    auth_res = client.get("/v1/settings", headers={"Authorization": f"Bearer {token}"})
    assert auth_res.status_code == 200
    assert auth_res.json()["allow_save"] is True


def test_signup_creates_new_user_and_cookie():
    client = TestClient(app)
    signup_res = client.post("/v1/auth/signup", json={"username": "newbie-user", "email": "newbie@example.com", "password": "securepassword"})
    assert signup_res.status_code == 200, signup_res.text
    data = signup_res.json()
    assert data["user_id"] == "newbie-user"
    assert "token" in data
    assert "nb_session" in signup_res.cookies


def test_google_auth_endpoint_and_cookie():
    client = TestClient(app)
    # Test with email payload
    google_res = client.post("/v1/auth/google", json={"email": "developer@google.com", "name": "Google Dev"})
    assert google_res.status_code == 200, google_res.text
    data = google_res.json()
    assert data["user_id"] == "developer@google.com"
    assert "token" in data
    assert "nb_session" in google_res.cookies

