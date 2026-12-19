import os
from uuid import uuid4

# Test ke liye alag database, taaki asli data ko kuch na ho
if os.path.exists("test_typeflow.db"):
    os.remove("test_typeflow.db")
os.environ["DATABASE_URL"] = "sqlite:///test_typeflow.db"

from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402

client = TestClient(main.app)


def new_user():
    email = f"user{uuid4().hex[:8]}@testmail.com"
    r = client.post("/api/signup", json={"name": "Test User", "email": email, "password": "Passw0rd!x"})
    assert r.status_code == 201
    return email, r.json()["token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_health():
    assert client.get("/api/health").json()["status"] == "ok"


def test_pages_and_pwa_files_load():
    for path in ["/", "/practice", "/auth", "/profile", "/leaderboard",
                 "/offline", "/sw.js", "/manifest.webmanifest"]:
        assert client.get(path).status_code == 200, path


def test_signup_login_and_me():
    email, token = new_user()
    assert client.get("/api/me", headers=auth(token)).json()["email"] == email
    ok = client.post("/api/login", json={"email": email, "password": "Passw0rd!x"})
    assert ok.status_code == 200
    bad = client.post("/api/login", json={"email": email, "password": "wrong-password"})
    assert bad.status_code == 401


def test_duplicate_email_rejected():
    email, _ = new_user()
    r = client.post("/api/signup", json={"name": "Again", "email": email, "password": "Passw0rd!x"})
    assert r.status_code == 409


def test_profile_requires_login():
    assert client.get("/api/profile").status_code == 401


def test_save_result_and_leaderboard():
    _, token = new_user()
    body = {"mode": "sprint", "option": "30", "wpm": 55, "raw": 60,
            "accuracy": 96, "consistency": 80, "duration": 30}
    r = client.post("/api/results", json=body, headers=auth(token))
    assert r.status_code == 201 and r.json()["saved"] is True

    board = client.get("/api/leaderboard", params={"mode": "sprint", "option": "30"}).json()
    assert any(row["wpm"] >= 55 for row in board)
    assert all("email" not in row for row in board)   # privacy: email kabhi leak nahi honi chahiye


def test_invalid_result_rejected():
    _, token = new_user()
    body = {"mode": "sprint", "option": "30", "wpm": 9999, "raw": 60,
            "accuracy": 96, "consistency": 80, "duration": 30}
    assert client.post("/api/results", json=body, headers=auth(token)).status_code == 422