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


def test_google_oauth_id_token_login(monkeypatch):
    client = TestClient(app)
    from google.oauth2 import id_token as google_id_token
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client-id.apps.googleusercontent.com")

    def fake_verify(token, req, audience):
        assert audience == "test-client-id.apps.googleusercontent.com"
        if token == "valid-google-jwt":
            return {"email": "User.Test@gmail.com", "email_verified": True, "sub": "123456"}
        if token == "unverified-jwt":
            return {"email": "unverified@gmail.com", "email_verified": False}
        raise ValueError("Invalid token")

    monkeypatch.setattr(google_id_token, "verify_oauth2_token", fake_verify)

    cfg = client.get("/v1/auth/config")
    assert cfg.status_code == 200
    assert cfg.json()["google_client_id"] == "test-client-id.apps.googleusercontent.com"

    bad = client.post("/v1/auth/google", json={"id_token": "bad-google-jwt-12345"})
    assert bad.status_code == 401

    unverified = client.post("/v1/auth/google", json={"id_token": "unverified-jwt"})
    assert unverified.status_code == 401

    ok = client.post("/v1/auth/google", json={"id_token": "valid-google-jwt"})
    assert ok.status_code == 200
    data = ok.json()
    assert data["user_id"] == "user.test@gmail.com"
    me = client.get("/v1/auth/me", headers={"Authorization": f"Bearer {data['token']}"})
    assert me.status_code == 200
    assert me.json()["user_id"] == "user.test@gmail.com"
    assert me.json()["is_authenticated"] is True
