from starlette.websockets import WebSocketDisconnect
import os
import pytest
from datetime import datetime, timedelta, timezone
from uuid import uuid4

# Test ke liye alag database, taaki asli data ko kuch na ho
if os.path.exists("test_typeflow.db"):
    os.remove("test_typeflow.db")
os.environ["DATABASE_URL"] = "sqlite:///test_typeflow.db"

from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402

import re  # noqa: E402
from sqlalchemy import select, update  # noqa: E402

client = TestClient(main.app)

@pytest.fixture(autouse=True)
def reset_limits():
    main.limiter.hits.clear()   # every test starts with a clean limiter

@pytest.fixture(autouse=True)
def mail_outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(
        main, "send_email",
        lambda to, subject, text_body, html_body: sent.append({"to": to, "subject": subject, "text": text_body}),
    )
    return sent


def token_from(mail):
    return re.search(r"#t=([\w-]+)", mail["text"]).group(1)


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
    for path in ["/", "/practice", "/auth", "/profile", "/leaderboard", "/settings", "/friends",
                 "/offline", "/sw.js", "/forgot", "/reset", "/verify","/admin", "/manifest.webmanifest"]:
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





def test_update_name():
    _, token = new_user()
    r = client.patch("/api/me", json={"name": "New Name"}, headers=auth(token))
    assert r.status_code == 200 and r.json()["name"] == "New Name"


def test_change_password():
    email, token = new_user()
    wrong = client.post("/api/change-password",
                        json={"current_password": "wrong-pass", "new_password": "NewPassw0rd!"},
                        headers=auth(token))
    assert wrong.status_code == 400
    ok = client.post("/api/change-password",
                     json={"current_password": "Passw0rd!x", "new_password": "NewPassw0rd!"},
                     headers=auth(token))
    assert ok.status_code == 200
    old = client.post("/api/login", json={"email": email, "password": "Passw0rd!x"})
    assert old.status_code == 401
    new = client.post("/api/login", json={"email": email, "password": "NewPassw0rd!"})
    assert new.status_code == 200


def test_delete_account_removes_user_and_scores():
    email, token = new_user()
    body = {"mode": "sprint", "option": "30", "wpm": 40, "raw": 45,
            "accuracy": 95, "consistency": 70, "duration": 30}
    client.post("/api/results", json=body, headers=auth(token))

    wrong = client.post("/api/delete-account", json={"password": "wrong-pass"}, headers=auth(token))
    assert wrong.status_code == 400

    ok = client.post("/api/delete-account", json={"password": "Passw0rd!x"}, headers=auth(token))
    assert ok.status_code == 200
    assert client.get("/api/me", headers=auth(token)).status_code == 401
    assert client.post("/api/login", json={"email": email, "password": "Passw0rd!x"}).status_code == 401


def test_login_is_rate_limited():
    email, _ = new_user()
    for _ in range(5):
        r = client.post("/api/login", json={"email": email, "password": "wrong-password"})
        assert r.status_code == 401
    blocked = client.post("/api/login", json={"email": email, "password": "wrong-password"})
    assert blocked.status_code == 429
    assert "retry-after" in blocked.headers


def test_signup_is_rate_limited():
    for _ in range(10):
        new_user()
    r = client.post("/api/signup", json={"name": "Spam", "email": "spam@testmail.com", "password": "Passw0rd!x"})
    assert r.status_code == 429


def test_security_headers_present():
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"







def test_leaderboard_period_filter():
    _, token_new = new_user()
    _, token_old = new_user()
    body = {"mode": "goal", "option": "10", "raw": 90,
            "accuracy": 97, "consistency": 80, "duration": 20}
    client.post("/api/results", json={**body, "wpm": 77}, headers=auth(token_new))
    client.post("/api/results", json={**body, "wpm": 99}, headers=auth(token_old))

    # make the 99 wpm result look 40 days old
    old_date = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=40)
    with main.SessionLocal() as db:
        db.execute(update(main.Result).where(main.Result.wpm == 99).values(created_at=old_date))
        db.commit()

    def board(period):
        r = client.get("/api/leaderboard", params={"mode": "goal", "option": "10", "period": period})
        assert r.status_code == 200
        return [row["wpm"] for row in r.json()]

    assert 99 in board("all")
    assert 99 not in board("month")
    assert 99 not in board("week")
    assert 77 in board("week")
    assert client.get("/api/leaderboard", params={"period": "year"}).status_code == 422



def test_longest_streak_helper():
    from types import SimpleNamespace as NS
    base = datetime(2026, 1, 1, 12)
    rows = [NS(created_at=base + timedelta(days=d)) for d in (0, 1, 2, 5, 6)]
    assert main.longest_streak(rows) == 3
    assert main.longest_streak([]) == 0


def test_badges_in_profile():
    _, token = new_user()
    first = client.get("/api/profile", headers=auth(token)).json()
    assert len(first["badges"]) == 14
    assert not any(b["earned"] for b in first["badges"])

    body = {"mode": "sprint", "option": "30", "wpm": 55, "raw": 60,
            "accuracy": 100, "consistency": 80, "duration": 30}
    client.post("/api/results", json=body, headers=auth(token))
    client.post("/api/results", json={**body, "mode": "code", "option": "short"}, headers=auth(token))
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    client.post("/api/results", json={**body, "mode": "daily", "option": today}, headers=auth(token))

    profile = client.get("/api/profile", headers=auth(token)).json()
    earned = {b["id"] for b in profile["badges"] if b["earned"]}
    assert {"first_steps", "speed_30", "speed_50", "sharp", "pythonista", "daily"} <= earned
    assert "speed_80" not in earned
    assert "streak_3" not in earned





def test_code_languages_and_polyglot_badge():
    _, token = new_user()
    base = {"mode": "code", "raw": 60, "accuracy": 96, "consistency": 80, "duration": 30, "wpm": 40}
    for opt in ("short", "js-short", "sql-medium"):
        r = client.post("/api/results", json={**base, "option": opt}, headers=auth(token))
        assert r.status_code == 201
        badges = client.get("/api/profile", headers=auth(token)).json()["badges"]
    earned = {b["id"] for b in badges if b["earned"]}
    assert {"pythonista", "polyglot"} <= earned
    board = client.get("/api/leaderboard", params={"mode": "code", "option": "js-short"}).json()
    assert any(row["wpm"] == 40 for row in board)



def test_friend_flow_and_friends_leaderboard():
    email_a, tok_a = new_user()
    email_b, tok_b = new_user()
    _, tok_c = new_user()
    body = {"mode": "sprint", "option": "60", "raw": 90, "accuracy": 97, "consistency": 80, "duration": 60}
    client.post("/api/results", json={**body, "wpm": 61}, headers=auth(tok_a))
    client.post("/api/results", json={**body, "wpm": 62}, headers=auth(tok_b))
    client.post("/api/results", json={**body, "wpm": 63}, headers=auth(tok_c))

    r = client.post("/api/friends/request", json={"email": email_b}, headers=auth(tok_a))
    assert r.status_code == 200
    mine = client.get("/api/friends", headers=auth(tok_a)).json()
    assert len(mine["outgoing"]) == 1 and mine["friends"] == []

    incoming = client.get("/api/friends", headers=auth(tok_b)).json()["incoming"]
    assert len(incoming) == 1
    fid = incoming[0]["id"]
    # the sender cannot accept their own request
    assert client.post(f"/api/friends/{fid}/accept", headers=auth(tok_a)).status_code == 404
    assert client.post(f"/api/friends/{fid}/accept", headers=auth(tok_b)).status_code == 200
    assert len(client.get("/api/friends", headers=auth(tok_a)).json()["friends"]) == 1

    params = {"mode": "sprint", "option": "60", "scope": "friends"}
    board = client.get("/api/leaderboard", params=params, headers=auth(tok_a)).json()
    wpms = [row["wpm"] for row in board]
    assert 61 in wpms and 62 in wpms and 63 not in wpms

    assert client.get("/api/leaderboard", params=params).status_code == 401   # needs login

    assert client.delete(f"/api/friends/{fid}", headers=auth(tok_a)).status_code == 200
    assert client.get("/api/friends", headers=auth(tok_a)).json()["friends"] == []


def test_unknown_email_is_silent_and_delete_account_cleans_friendships():
    _, tok_a = new_user()
    email_b, tok_b = new_user()
    unknown = client.post("/api/friends/request", json={"email": "nobody@testmail.com"}, headers=auth(tok_a))
    assert unknown.status_code == 200      # same answer as a real email
    assert client.get("/api/friends", headers=auth(tok_a)).json()["outgoing"] == []

    client.post("/api/friends/request", json={"email": email_b}, headers=auth(tok_a))
    done = client.post("/api/delete-account", json={"password": "Passw0rd!x"}, headers=auth(tok_a))
    assert done.status_code == 200
    assert client.get("/api/friends", headers=auth(tok_b)).json()["incoming"] == []


def test_race_rejects_bad_token():
    with TestClient(main.app) as tc:
        with tc.websocket_connect("/ws/race") as ws:
            ws.send_json({"type": "auth", "token": "not-a-token"})
            with pytest.raises(WebSocketDisconnect):
                ws.receive_json()

def _until(ws, pred):
    for _ in range(100):
        m = ws.receive_json()
        if pred(m):
            return m
    raise AssertionError("expected message never arrived")


def _start_race(tc, tok_a, tok_b, a, b):
    """Auth both players, create a room, join it and start. Returns the racing snapshot."""
    a.send_json({"type": "auth", "token": tok_a})
    _until(a, lambda m: m["type"] == "hello")
    b.send_json({"type": "auth", "token": tok_b})
    _until(b, lambda m: m["type"] == "hello")

    a.send_json({"type": "create"})
    code = _until(a, lambda m: m["type"] == "room")["code"]

    a.send_json({"type": "start"})          # alone in the room: not allowed
    _until(a, lambda m: m["type"] == "error")

    b.send_json({"type": "join", "code": code})
    _until(a, lambda m: m["type"] == "room" and len(m["players"]) == 2)

    a.send_json({"type": "start"})
    return _until(a, lambda m: m["type"] == "room" and m["state"] == "racing")


def test_race_two_players_full_flow(monkeypatch):
    monkeypatch.setattr(main, "COUNTDOWN_STEP", 0.01)
    monkeypatch.setattr(main, "RACE_SECONDS", 6)            # a stuck test fails fast
    monkeypatch.setattr(main, "MAX_RATE_CPS", 100000)       # no speed cap in this test
    monkeypatch.setattr(main, "RACE_TEXTS", ["the quick brown fox jumps over the lazy dog"])
    _, tok_a = new_user()
    _, tok_b = new_user()

    with TestClient(main.app) as tc:
        with tc.websocket_connect("/ws/race") as a, tc.websocket_connect("/ws/race") as b:
            racing = _start_race(tc, tok_a, tok_b, a, b)
            n = len(racing["text"])
            assert n > 0

            a.send_json({"type": "progress", "pos": n})
            _until(a, lambda m: m["type"] == "room" and any(p["finished"] for p in m["players"]))
            b.send_json({"type": "progress", "pos": n})
            done = _until(a, lambda m: m["type"] == "room" and m["state"] == "done")

            assert sorted(p["place"] for p in done["players"]) == [1, 2]
            assert all(p["wpm"] > 0 for p in done["players"])


def test_race_speed_cap_blocks_impossible_progress(monkeypatch):
    monkeypatch.setattr(main, "COUNTDOWN_STEP", 0.01)
    monkeypatch.setattr(main, "RACE_SECONDS", 6)
    monkeypatch.setattr(main, "RACE_TEXTS", ["the quick brown fox jumps over the lazy dog"])
    _, tok_a = new_user()
    _, tok_b = new_user()

    with TestClient(main.app) as tc:
        with tc.websocket_connect("/ws/race") as a, tc.websocket_connect("/ws/race") as b:
            racing = _start_race(tc, tok_a, tok_b, a, b)
            n = len(racing["text"])

            # jumping straight to the end right after the start is clamped by the speed cap
            b.send_json({"type": "progress", "pos": 99999})
            snap = _until(b, lambda m: m["type"] == "room" and m["state"] == "racing"
                          and any(p["pos"] > 0 for p in m["players"]))
            assert all(p["pos"] < n for p in snap["players"])
            assert not any(p["finished"] for p in snap["players"])


def test_sound_assets_are_served():
    assert client.get("/static/js/sound.js").status_code == 200
    assert client.get("/static/css/sound.css").status_code == 200



def test_forgot_and_reset_password_flow(mail_outbox):
    email, _ = new_user()
    mail_outbox.clear()   # signup also sends a verification email
    assert client.post("/api/forgot-password", json={"email": email}).status_code == 200
    assert len(mail_outbox) == 1 and mail_outbox[0]["to"] == email
    token = token_from(mail_outbox[0])

    bad = client.post("/api/reset-password", json={"token": "x" * 40, "new_password": "BrandNew1!x"})
    assert bad.status_code == 400
    ok = client.post("/api/reset-password", json={"token": token, "new_password": "BrandNew1!x"})
    assert ok.status_code == 200
    assert client.post("/api/login", json={"email": email, "password": "Passw0rd!x"}).status_code == 401
    assert client.post("/api/login", json={"email": email, "password": "BrandNew1!x"}).status_code == 200
    again = client.post("/api/reset-password", json={"token": token, "new_password": "Another1!xx"})
    assert again.status_code == 400   # a reset link works only once


def test_forgot_password_does_not_reveal_unknown_emails(mail_outbox):
    known, _ = new_user()
    mail_outbox.clear()
    a = client.post("/api/forgot-password", json={"email": known})
    b = client.post("/api/forgot-password", json={"email": "nobody@testmail.com"})
    assert a.status_code == b.status_code == 200
    assert a.json() == b.json()
    assert len(mail_outbox) == 1


def test_expired_reset_token_is_rejected():
    email, _ = new_user()
    with main.SessionLocal() as db:
        uid = db.scalar(select(main.User.id).where(main.User.email == email))
        raw = main.create_token(db, uid, "reset", 30)
        past = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=1)
        db.execute(update(main.EmailToken).values(expires_at=past))
        db.commit()
    r = client.post("/api/reset-password", json={"token": raw, "new_password": "BrandNew1!x"})
    assert r.status_code == 400


def test_forgot_password_is_rate_limited():
    email, _ = new_user()
    for _ in range(3):
        assert client.post("/api/forgot-password", json={"email": email}).status_code == 200
    assert client.post("/api/forgot-password", json={"email": email}).status_code == 429


def test_email_verification_flow(mail_outbox):
    email, tok = new_user()
    assert client.get("/api/me", headers=auth(tok)).json()["verified"] is False
    assert len(mail_outbox) == 1 and mail_outbox[0]["to"] == email   # sent at signup
    token = token_from(mail_outbox[0])
    assert client.post("/api/verify-email", json={"token": token}).status_code == 200
    assert client.get("/api/me", headers=auth(tok)).json()["verified"] is True
    assert client.post("/api/verify-email", json={"token": token}).status_code == 400   # single use
    assert client.post("/api/send-verification", headers=auth(tok)).json() == {"already": True}


def make_admin(monkeypatch):
    email, tok = new_user()
    with main.SessionLocal() as db:
        db.execute(update(main.User).where(main.User.email == email).values(email_verified=True))
        db.commit()
    monkeypatch.setattr(main, "ADMIN_EMAILS", {email})
    return email, tok


def test_admin_api_is_hidden_from_normal_users(monkeypatch):
    _, tok = new_user()
    monkeypatch.setattr(main, "ADMIN_EMAILS", {"someone-else@testmail.com"})
    assert client.get("/api/admin/stats", headers=auth(tok)).status_code == 404
    assert client.get("/api/admin/stats").status_code == 401
    assert client.get("/api/me", headers=auth(tok)).json()["admin"] is False


def test_admin_requires_a_verified_email(monkeypatch):
    email, tok = new_user()   # listed as admin, but the email was never verified
    monkeypatch.setattr(main, "ADMIN_EMAILS", {email})
    assert client.get("/api/admin/stats", headers=auth(tok)).status_code == 404
    assert client.get("/api/me", headers=auth(tok)).json()["admin"] is False


def test_admin_stats_and_user_search(monkeypatch):
    _, admin_tok = make_admin(monkeypatch)
    email, _ = new_user()
    stats = client.get("/api/admin/stats", headers=auth(admin_tok)).json()
    assert stats["users"] >= 2 and "results" in stats
    found = client.get("/api/admin/users", params={"q": email}, headers=auth(admin_tok)).json()
    assert found["total"] == 1 and found["users"][0]["email"] == email
    assert found["users"][0]["blocked"] is False


def test_admin_block_and_unblock(monkeypatch):
    _, admin_tok = make_admin(monkeypatch)
    email, tok = new_user()
    body = {"mode": "sprint", "option": "30", "wpm": 133, "raw": 140,
            "accuracy": 98, "consistency": 80, "duration": 30}
    client.post("/api/results", json=body, headers=auth(tok))
    params = {"mode": "sprint", "option": "30"}
    wpms = lambda: [row["wpm"] for row in client.get("/api/leaderboard", params=params).json()]
    assert 133 in wpms()
    uid = client.get("/api/me", headers=auth(tok)).json()["id"]

    assert client.post(f"/api/admin/users/{uid}/block", headers=auth(admin_tok)).status_code == 200
    assert client.get("/api/me", headers=auth(tok)).status_code == 403
    assert client.post("/api/login", json={"email": email, "password": "Passw0rd!x"}).status_code == 403
    assert 133 not in wpms()

    assert client.post(f"/api/admin/users/{uid}/unblock", headers=auth(admin_tok)).status_code == 200
    assert client.post("/api/login", json={"email": email, "password": "Passw0rd!x"}).status_code == 200
    assert 133 in wpms()


def test_admin_cannot_modify_admins(monkeypatch):
    _, admin_tok = make_admin(monkeypatch)
    my_id = client.get("/api/me", headers=auth(admin_tok)).json()["id"]
    assert client.post(f"/api/admin/users/{my_id}/block", headers=auth(admin_tok)).status_code == 400
    assert client.delete(f"/api/admin/users/{my_id}", headers=auth(admin_tok)).status_code == 400
    assert client.post("/api/admin/users/999999/block", headers=auth(admin_tok)).status_code == 404


def test_admin_reset_scores_and_delete_user(monkeypatch):
    _, admin_tok = make_admin(monkeypatch)
    email, tok = new_user()
    body = {"mode": "sprint", "option": "60", "wpm": 50, "raw": 55,
            "accuracy": 95, "consistency": 70, "duration": 60}
    client.post("/api/results", json=body, headers=auth(tok))
    uid = client.get("/api/me", headers=auth(tok)).json()["id"]

    r = client.delete(f"/api/admin/users/{uid}/results", headers=auth(admin_tok))
    assert r.status_code == 200 and r.json()["removed"] == 1
    assert client.get("/api/profile", headers=auth(tok)).json()["totals"]["tests"] == 0

    client.post("/api/results", json=body, headers=auth(tok))
    assert client.delete(f"/api/admin/users/{uid}", headers=auth(admin_tok)).status_code == 200
    assert client.get("/api/me", headers=auth(tok)).status_code == 401
    assert client.get("/api/admin/users", params={"q": email}, headers=auth(admin_tok)).json()["total"] == 0