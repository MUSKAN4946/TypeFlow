import asyncio
import hashlib
import json
import os
import random
import secrets
import time
import urllib.error
import urllib.request
from collections import deque
from datetime import datetime, timedelta, timezone
from html import escape
from typing import Literal, Optional

import bcrypt
import jwt
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import (
    Boolean, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint,
    create_engine, delete, false, func, inspect, or_, select,
)
from sqlalchemy import text as sql_text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

DEV_KEY = "dev-only-secret-key-change-me-in-production-0123456789"
SECRET_KEY = os.getenv("SECRET_KEY", DEV_KEY)
if os.getenv("RENDER") and SECRET_KEY == DEV_KEY:
    # Render sets RENDER=true automatically; never run production with the public dev key
    raise RuntimeError("SECRET_KEY environment variable must be set in production")
ALGORITHM = "HS256"
TOKEN_DAYS = 7
PUBLIC_URL = os.getenv("PUBLIC_URL", "http://127.0.0.1:8000").rstrip("/")  # used in email links
ADMIN_EMAILS = {e.strip().lower() for e in os.getenv("ADMIN_EMAILS", "").split(",") if e.strip()}

# ---------- Database ----------
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///typeflow.db")
# Neon/Render "postgresql://" dete hain, SQLAlchemy ko driver ka naam chahiye
for old in ("postgres://", "postgresql://"):
    if DATABASE_URL.startswith(old):
        DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len(old):]
        break

if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
else:
    # Neon idle hone pe so jata hai, isliye connection check + recycle zaroori hai
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_recycle=300)
SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )


class Result(Base):
    __tablename__ = "results"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    mode: Mapped[str] = mapped_column(String(20))
    option: Mapped[str] = mapped_column(String(20))
    wpm: Mapped[int] = mapped_column(Integer)
    raw: Mapped[int] = mapped_column(Integer)
    accuracy: Mapped[int] = mapped_column(Integer)
    consistency: Mapped[int] = mapped_column(Integer)
    duration: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), index=True
    )



class Friendship(Base):
    __tablename__ = "friendships"
    __table_args__ = (UniqueConstraint("requester_id", "addressee_id", name="uq_friend_pair"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    addressee_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending / accepted
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )

class EmailToken(Base):
    __tablename__ = "email_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(10))  # "verify" or "reset"
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used: Mapped[bool] = mapped_column(Boolean, default=False)





Base.metadata.create_all(engine)

def ensure_columns() -> None:
    """Tiny migration: create_all never alters existing tables, so add columns introduced later."""
    cols = {c["name"] for c in inspect(engine).get_columns("users")}
    with engine.begin() as conn:
        if "email_verified" not in cols:
            conn.execute(sql_text("ALTER TABLE users ADD COLUMN email_verified BOOLEAN NOT NULL DEFAULT FALSE"))
        if "is_blocked" not in cols:
            conn.execute(sql_text("ALTER TABLE users ADD COLUMN is_blocked BOOLEAN NOT NULL DEFAULT FALSE"))


ensure_columns()



# ---------- Rate limiting (in memory) ----------
class RateLimiter:
    """Sliding-window limiter. Data is kept in memory, so it resets on restart."""

    def __init__(self):
        self.hits: dict = {}

    def _recent(self, key: str, window: int):
        q = self.hits.get(key)
        if not q:
            return None
        now = time.monotonic()
        while q and now - q[0] > window:
            q.popleft()
        if not q:
            del self.hits[key]
            return None
        return q

    def ensure(self, key: str, limit: int, window: int) -> None:
        """Raise 429 if `key` already used up its `limit` hits within `window` seconds."""
        q = self._recent(key, window)
        if q and len(q) >= limit:
            retry = int(window - (time.monotonic() - q[0])) + 1
            raise HTTPException(
                429,
                f"Too many attempts. Please try again in {retry} seconds.",
                headers={"Retry-After": str(retry)},
            )

    def hit(self, key: str) -> None:
        if len(self.hits) > 5000:  # stop memory from growing forever
            cutoff = time.monotonic() - 3600
            self.hits = {k: q for k, q in self.hits.items() if q and q[-1] > cutoff}
        self.hits.setdefault(key, deque()).append(time.monotonic())

    def reset(self, key: str) -> None:
        self.hits.pop(key, None)


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"








def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------- Schemas ----------
class SignupIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    email: EmailStr
    password: str = Field(min_length=8, max_length=64)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=64)


class ResultIn(BaseModel):
    mode: Literal["sprint", "goal", "paragraph", "code", "daily"]
    option: str = Field(max_length=20)
    wpm: int = Field(ge=0, le=400)
    raw: int = Field(ge=0, le=600)
    accuracy: int = Field(ge=0, le=100)
    consistency: int = Field(ge=0, le=100)
    duration: float = Field(gt=0, le=3600)



class NameUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=60)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=64)
    new_password: str = Field(min_length=8, max_length=64)


class PasswordConfirm(BaseModel):
    password: str = Field(min_length=1, max_length=64)


class FriendRequestIn(BaseModel):
    email: EmailStr

class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=8, max_length=64)


class TokenIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


# ---------- Security helpers ----------
def pw_bytes(p: str) -> bytes:
    return p.encode()[:72]  # bcrypt ki limit 72 bytes hai


def make_token(user_id: int) -> str:
    exp = datetime.now(timezone.utc) + timedelta(days=TOKEN_DAYS)
    return jwt.encode({"sub": str(user_id), "exp": exp}, SECRET_KEY, algorithm=ALGORITHM)


bearer = HTTPBearer(auto_error=False)


def current_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if not creds:
        raise HTTPException(401, "Not logged in")
    try:
        data = jwt.decode(creds.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        user = db.get(User, int(data["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "Invalid or expired token")
    if not user:
        raise HTTPException(401, "User not found")
    if user.is_blocked:
        raise HTTPException(403, "This account has been suspended.")
    return user


def is_admin(u: User) -> bool:
    # an admin must be listed in ADMIN_EMAILS AND have a verified email
    return bool(u.email_verified) and u.email.lower() in ADMIN_EMAILS


def user_out(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email,
            "verified": bool(u.email_verified), "admin": is_admin(u)}


def require_admin(user: User = Depends(current_user)) -> User:
    if not is_admin(user):
        raise HTTPException(404, "Not found")   # do not reveal that admin endpoints exist
    return user



def check_password(user: User, password: str) -> bool:
    return bcrypt.checkpw(pw_bytes(password), user.password_hash.encode())
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())




def require_password(user: User, password: str) -> bool:
    """Check a password, but lock after 5 wrong tries in 5 minutes."""
    key = f"pwcheck:{user.id}"
    limiter.ensure(key, 5, 300)
    if not check_password(user, password):
        limiter.hit(key)
        return False
    limiter.reset(key)
    return True


def optional_user(
    creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """Like current_user, but returns None instead of failing when not logged in."""
    if not creds:
        return None
    try:
        return current_user(creds, db)
    except HTTPException:
        return None


def friend_ids(db: Session, user_id: int) -> list:
    rows = db.scalars(
        select(Friendship).where(
            Friendship.status == "accepted",
            or_(Friendship.requester_id == user_id, Friendship.addressee_id == user_id),
        )
    ).all()
    return [f.addressee_id if f.requester_id == user_id else f.requester_id for f in rows]



# ---------- Email (password reset and verification) ----------
def now_utc() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)  # the database stores naive UTC


def hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def create_token(db: Session, user_id: int, kind: str, minutes: int) -> str:
    """Only the hash is stored. A new token replaces any older one of the same kind."""
    db.execute(delete(EmailToken).where(EmailToken.user_id == user_id, EmailToken.kind == kind))
    raw = secrets.token_urlsafe(32)
    db.add(EmailToken(user_id=user_id, kind=kind, token_hash=hash_token(raw),
                      expires_at=now_utc() + timedelta(minutes=minutes)))
    db.commit()
    return raw


def use_token(db: Session, raw: str, kind: str) -> Optional[User]:
    """Returns the user and marks the token used (the caller commits), or None if invalid."""
    tok = db.scalar(select(EmailToken).where(EmailToken.token_hash == hash_token(raw), EmailToken.kind == kind))
    if not tok or tok.used or tok.expires_at < now_utc():
        return None
    user = db.get(User, tok.user_id)
    if not user:
        return None
    tok.used = True
    return user


def send_email(to: str, subject: str, text_body: str, html_body: str) -> None:
    key, sender = os.getenv("BREVO_API_KEY"), os.getenv("MAIL_FROM")
    if not key or not sender:
        if not os.getenv("RENDER"):   # local development: show the email in the terminal instead
            print(f"\n--- EMAIL (not sent, mail service not configured) ---\nTo: {to}\nSubject: {subject}\n{text_body}\n---\n")
        else:
            print("Email not sent: BREVO_API_KEY or MAIL_FROM is missing")
        return
    body = json.dumps({
        "sender": {"name": "TypeFlow", "email": sender},
        "to": [{"email": to}],
        "subject": subject,
        "htmlContent": html_body,
        "textContent": text_body,
    }).encode()
    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email", data=body, method="POST",
        headers={"api-key": key, "content-type": "application/json", "accept": "application/json"},
    )
    try:
        urllib.request.urlopen(req, timeout=10).read()
    except urllib.error.HTTPError as e:
        print("Email send failed:", e.code, e.read()[:300])
    except Exception as e:
        print("Email send failed:", type(e).__name__)


def send_link_email(to: str, name: str, subject: str, intro: str, button: str, link: str, note: str) -> None:
    text_body = f"Hi {name},\n\n{intro}\n\n{button}: {link}\n\n{note}\n\n- TypeFlow"
    html_body = (
        "<div style='font-family:Arial,sans-serif;max-width:480px;margin:auto;padding:24px'>"
        "<h2 style='color:#7c5cff'>TypeFlow</h2>"
        f"<p>Hi {escape(name)},</p><p>{escape(intro)}</p>"
        f"<p><a href='{link}' style='display:inline-block;padding:12px 22px;background:#7c5cff;color:#fff;"
        f"border-radius:10px;text-decoration:none;font-weight:bold'>{escape(button)}</a></p>"
        f"<p style='color:#666;font-size:13px'>Or copy this link:<br>{escape(link)}</p>"
        f"<p style='color:#666;font-size:13px'>{escape(note)}</p></div>"
    )
    send_email(to, subject, text_body, html_body)


def queue_verification(tasks: BackgroundTasks, db: Session, user: User) -> None:
    raw = create_token(db, user.id, "verify", 24 * 60)
    tasks.add_task(
        send_link_email, user.email, user.name, "Verify your TypeFlow email",
        "Welcome to TypeFlow! Please confirm your email address. This link works for 24 hours.",
        "Verify email", f"{PUBLIC_URL}/verify#t={raw}",
        "If you did not create this account, you can ignore this email.",
    )



# ---------- App ----------
app = FastAPI(title="TypeFlow")
app.mount("/static", StaticFiles(directory="static"), name="static")



@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.headers.get("x-forwarded-proto") == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response



@app.get("/")
def home():
    return FileResponse("static/index.html")


@app.get("/practice")
def practice():
    return FileResponse("static/practice.html")


@app.get("/auth")
def auth_page():
    return FileResponse("static/auth.html")


@app.get("/profile")
def profile_page():
    return FileResponse("static/profile.html")


@app.get("/leaderboard")
def leaderboard_page():
    return FileResponse("static/leaderboard.html")


@app.get("/settings")
def settings_page():
    return FileResponse("static/settings.html")



@app.get("/friends")
def friends_page():
    return FileResponse("static/friends.html")


@app.get("/admin")
def admin_page():
    return FileResponse("static/admin.html")


@app.get("/forgot")
@app.get("/reset")
@app.get("/verify")
def recover_page():
    return FileResponse("static/recover.html")



@app.get("/race")
def race_page():
    return FileResponse("static/race.html")




@app.get("/offline")
def offline_page():
    return FileResponse("static/offline.html")


@app.get("/sw.js")
def service_worker():
    # root se serve hota hai taaki poori site ko control kar sake
    return FileResponse(
        "static/sw.js",
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
    )


@app.get("/manifest.webmanifest")
def manifest():
    return FileResponse("static/manifest.webmanifest", media_type="application/manifest+json")


# ---------- API ----------
@app.get("/api/health")
def health():
    return {"status": "ok", "app": "TypeFlow"}


@app.post("/api/signup", status_code=201)
def signup(data: SignupIn, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    ip = client_ip(request)
    limiter.ensure(f"signup:{ip}", 10, 3600)
    limiter.hit(f"signup:{ip}")
    email = data.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "This email is already registered")
    hashed = bcrypt.hashpw(pw_bytes(data.password), bcrypt.gensalt()).decode()
    user = User(name=data.name.strip(), email=email, password_hash=hashed)
    db.add(user)
    db.commit()
    db.refresh(user)
    queue_verification(tasks, db, user)
    return {"token": make_token(user.id), "user": user_out(user)}


@app.post("/api/login")
def login(data: LoginIn, request: Request, db: Session = Depends(get_db)):
    ip = client_ip(request)
    email = data.email.lower()
    limiter.ensure(f"login-ip:{ip}", 20, 300)        # max 20 attempts per IP in 5 min
    limiter.ensure(f"login-email:{email}", 5, 300)   # max 5 wrong passwords per email in 5 min
    limiter.hit(f"login-ip:{ip}")
    user = db.scalar(select(User).where(User.email == email))
    if not user or not check_password(user, data.password):
        limiter.hit(f"login-email:{email}")
        raise HTTPException(401, "Wrong email or password")
    limiter.reset(f"login-email:{email}")
    if user.is_blocked:
        raise HTTPException(403, "This account has been suspended. Please contact the site owner.")
    return {"token": make_token(user.id), "user": user_out(user)}


@app.get("/api/me")
def me(user: User = Depends(current_user)):
    return user_out(user)



@app.patch("/api/me")
def update_me(
    data: NameUpdate,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    name = data.name.strip()
    if len(name) < 2:
        raise HTTPException(400, "Name must be at least 2 characters")
    user.name = name
    db.commit()
    db.refresh(user)
    return user_out(user)


@app.post("/api/change-password")
def change_password(
    data: PasswordChange,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if not require_password(user, data.current_password):
        raise HTTPException(400, "Current password is incorrect")
    if data.current_password == data.new_password:
        raise HTTPException(400, "New password must be different from the current one")
    user.password_hash = bcrypt.hashpw(pw_bytes(data.new_password), bcrypt.gensalt()).decode()
    db.commit()
    return {"changed": True}


@app.post("/api/delete-account")
def delete_account(
    data: PasswordConfirm,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    if not require_password(user, data.password):
        raise HTTPException(400, "Password is incorrect")
    db.execute(delete(Result).where(Result.user_id == user.id))
    db.execute(
        delete(Friendship).where(
            or_(Friendship.requester_id == user.id, Friendship.addressee_id == user.id)
        )
    )
    db.execute(delete(EmailToken).where(EmailToken.user_id == user.id))
    db.delete(user)
    db.commit()
    return {"deleted": True}


@app.post("/api/results", status_code=201)
def save_result(
    data: ResultIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):

    limiter.ensure(f"results:{user.id}", 30, 60)   # max 30 saved tests per minute per user
    limiter.hit(f"results:{user.id}")
    if data.mode == "daily" and data.option != datetime.now(timezone.utc).strftime("%Y-%m-%d"):
        raise HTTPException(400, "This daily challenge has expired")
    prev_best = db.scalar(
        select(func.max(Result.wpm)).where(
            Result.user_id == user.id,
            Result.mode == data.mode,
            Result.option == data.option,
        )
    )
    db.add(Result(user_id=user.id, **data.model_dump()))
    db.commit()
    is_pb = data.wpm > 0 and (prev_best is None or data.wpm > prev_best)
    return {"saved": True, "is_pb": is_pb}



# ---------- Achievements ----------
# (id, name, description, icon, stat key, target)
BADGES = [
    ("first_steps", "First Steps", "Complete your first test", "fa-solid fa-seedling", "tests", 1),
    ("getting_warm", "Getting Warm", "Complete 10 tests", "fa-solid fa-fire", "tests", 10),
    ("dedicated", "Dedicated", "Complete 100 tests", "fa-solid fa-medal", "tests", 100),
    ("speed_30", "Warming Up", "Reach 30 WPM", "fa-solid fa-gauge", "wpm", 30),
    ("speed_50", "Fast Fingers", "Reach 50 WPM", "fa-solid fa-bolt", "wpm", 50),
    ("speed_80", "Speed Demon", "Reach 80 WPM", "fa-solid fa-rocket", "wpm", 80),
    ("speed_100", "Century Club", "Reach 100 WPM", "fa-solid fa-crown", "wpm", 100),
    ("sharp", "Sharpshooter", "Finish a test with 100% accuracy at 20+ WPM", "fa-solid fa-bullseye", "sharp", 1),
    ("streak_3", "On a Roll", "Practice 3 days in a row", "fa-solid fa-calendar-check", "streak", 3),
    ("streak_7", "Week Warrior", "Practice 7 days in a row", "fa-solid fa-calendar-week", "streak", 7),
    ("streak_30", "Unstoppable", "Practice 30 days in a row", "fa-solid fa-trophy", "streak", 30),
    ("pythonista", "Pythonista", "Complete a Python code test", "fa-brands fa-python", "python", 1),
    ("polyglot", "Polyglot", "Complete code tests in 3 different languages", "fa-solid fa-language", "langs", 3),
    ("daily", "Daily Challenger", "Complete a daily challenge", "fa-solid fa-calendar-day", "daily", 1),
]


def longest_streak(rows) -> int:
    """Longest run of consecutive calendar days (UTC) with at least one test."""
    days = sorted({r.created_at.date() for r in rows})
    best = run = 0
    prev = None
    for d in days:
        run = run + 1 if prev is not None and (d - prev).days == 1 else 1
        best = max(best, run)
        prev = d
    return best


def compute_badges(rows) -> list:
    code_rows = [r for r in rows if r.mode == "code"]
    # Python keeps the plain option ("short"); other languages use "js-short", "sql-medium", ...
    langs = {r.option.split("-")[0] if "-" in r.option else "python" for r in code_rows}
    stats = {
        "tests": len(rows),
        "wpm": max((r.wpm for r in rows), default=0),
        "streak": longest_streak(rows),
        "sharp": sum(1 for r in rows if r.accuracy == 100 and r.wpm >= 20),
        "python": sum(1 for r in code_rows if "-" not in r.option),
        "langs": len(langs),
        "daily": sum(1 for r in rows if r.mode == "daily"),
    }
    out = []
    for bid, name, desc, icon, key, target in BADGES:
        value = stats[key]
        out.append({
            "id": bid, "name": name, "desc": desc, "icon": icon,
            "value": min(value, target), "target": target, "earned": value >= target,
        })
    return out








@app.get("/api/profile")
def profile(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Result).where(Result.user_id == user.id).order_by(Result.created_at)
    ).all()

    def iso(d: datetime) -> str:
        return d.isoformat() + "Z"  # database me time UTC me save hota hai

    n = len(rows)
    bests: dict = {}
    for r in rows:
        if r.mode == "daily":
            continue
        k = f"{r.mode}|{r.option}"
        if k not in bests or r.wpm > bests[k]["wpm"]:
            bests[k] = {"mode": r.mode, "option": r.option, "wpm": r.wpm, "accuracy": r.accuracy}

    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=400)
    return {
        "user": {**user_out(user), "joined": iso(user.created_at)},
        "totals": {
            "tests": n,
            "avg_wpm": round(sum(r.wpm for r in rows) / n) if n else 0,
            "best_wpm": max((r.wpm for r in rows), default=0),
            "avg_accuracy": round(sum(r.accuracy for r in rows) / n) if n else 0,
            "seconds": round(sum(r.duration for r in rows)),
        },
        "bests": sorted(bests.values(), key=lambda b: -b["wpm"]),
        "history": [{"wpm": r.wpm, "accuracy": r.accuracy, "at": iso(r.created_at)} for r in rows[-30:]],
        "recent": [
            {"mode": r.mode, "option": r.option, "wpm": r.wpm, "accuracy": r.accuracy,
             "consistency": r.consistency, "at": iso(r.created_at)}
            for r in reversed(rows[-15:])
        ],
        "activity": [iso(r.created_at) for r in rows if r.created_at >= cutoff],
                "badges": compute_badges(rows),
    }


@app.get("/api/leaderboard")
def leaderboard(
    mode: Literal["sprint", "goal", "paragraph", "code", "daily"] = "sprint",
    option: str = "30",
    period: Literal["all", "week", "month"] = "all",
    scope: Literal["global", "friends"] = "global",
    viewer: Optional[User] = Depends(optional_user),
    db: Session = Depends(get_db),
):
    if mode == "daily":
        option = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        period = "all"  # the daily challenge already resets every day

    query = (
        select(
            User.id,
            User.name,
            func.max(Result.wpm).label("wpm"),
            func.avg(Result.accuracy).label("acc"),
            func.count(Result.id).label("tests"),
        )
        .join(Result, Result.user_id == User.id)
        .where(Result.mode == mode, Result.option == option, User.is_blocked.is_(False))
    )
    if period != "all":
        days = 7 if period == "week" else 30
        cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=days)
        query = query.where(Result.created_at >= cutoff)
    if scope == "friends":
        if not viewer:
            raise HTTPException(401, "Log in to see your friends leaderboard")
        query = query.where(User.id.in_(friend_ids(db, viewer.id) + [viewer.id]))

    rows = db.execute(
        query.group_by(User.id, User.name)
        .order_by(func.max(Result.wpm).desc(), User.name)
        .limit(20)
    ).all()
    return [
        {"rank": i + 1, "user_id": r.id, "name": r.name, "wpm": r.wpm,
         "accuracy": round(r.acc or 0), "tests": r.tests}
        for i, r in enumerate(rows)
    ]




# ---------- Friends ----------
@app.post("/api/friends/request")
def friend_request(
    data: FriendRequestIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    limiter.ensure(f"friendreq:{user.id}", 10, 3600)
    limiter.hit(f"friendreq:{user.id}")
    # Same answer whether or not the email exists, so nobody can probe who is registered.
    reply = {"sent": True, "message": "If that email belongs to a TypeFlow account, a request has been sent."}

    target = db.scalar(select(User).where(User.email == data.email.lower()))
    if not target or target.id == user.id:
        return reply

    existing = db.scalar(
        select(Friendship).where(
            or_(
                (Friendship.requester_id == user.id) & (Friendship.addressee_id == target.id),
                (Friendship.requester_id == target.id) & (Friendship.addressee_id == user.id),
            )
        )
    )
    if existing:
        # They already asked me: sending a request back means "yes".
        if existing.status == "pending" and existing.addressee_id == user.id:
            existing.status = "accepted"
            db.commit()
        return reply

    db.add(Friendship(requester_id=user.id, addressee_id=target.id))
    db.commit()
    return reply


@app.get("/api/friends")
def list_friends(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Friendship).where(
            or_(Friendship.requester_id == user.id, Friendship.addressee_id == user.id)
        )
    ).all()
    other = {f.addressee_id if f.requester_id == user.id else f.requester_id for f in rows}
    names = {u.id: u.name for u in db.scalars(select(User).where(User.id.in_(other)))}

    out = {"friends": [], "incoming": [], "outgoing": []}
    for f in rows:
        mine = f.requester_id == user.id
        uid = f.addressee_id if mine else f.requester_id
        item = {"id": f.id, "user_id": uid, "name": names.get(uid, "Unknown")}
        if f.status == "accepted":
            out["friends"].append(item)
        elif mine:
            out["outgoing"].append(item)
        else:
            out["incoming"].append(item)
    for key in out:
        out[key].sort(key=lambda i: i["name"].lower())
    return out


@app.post("/api/friends/{friendship_id}/accept")
def accept_friend(
    friendship_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    f = db.get(Friendship, friendship_id)
    # only the person who received the request can accept it
    if not f or f.addressee_id != user.id or f.status != "pending":
        raise HTTPException(404, "Request not found")
    f.status = "accepted"
    db.commit()
    return {"accepted": True}


@app.delete("/api/friends/{friendship_id}")
def remove_friend(
    friendship_id: int,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    f = db.get(Friendship, friendship_id)
    if not f or user.id not in (f.requester_id, f.addressee_id):
        raise HTTPException(404, "Not found")
    db.delete(f)
    db.commit()
    return {"removed": True}



# ---------- Multiplayer race (WebSocket) ----------
MAX_PLAYERS = 4
MAX_ROOMS = 200
RACE_SECONDS = 120      # a race ends after 2 minutes even if someone has not finished
COUNTDOWN_STEP = 1.0    # seconds between 3, 2, 1 (tests make this tiny)
MAX_RATE_CPS = 25       # fastest believable speed: 25 chars/second is about 300 WPM

RACE_TEXTS = [
    "The best way to get better at typing is to practice a little every day. Keep your eyes on the screen, stay relaxed and let your fingers find the rhythm.",
    "Good code is easy to read. Choose clear names, keep functions small and write a test before you ship, because the next person to read it will probably be you.",
    "Every great project starts with a small first step. Open your editor, write one line, commit it and come back tomorrow to make it a little bit better.",
    "A fast typist does not rush. They stay calm, hit each key with care and trust that accuracy comes first and speed follows naturally after enough practice.",
    "Python is simple to read and powerful to use. From small scripts to large web apps, it helps you turn an idea into working software surprisingly quickly.",
    "Bugs are not failures, they are clues. Read the error message slowly, change one thing at a time and celebrate when the tests finally turn green again.",
]

rooms: dict = {}    # room code -> Room
active: dict = {}   # user id -> Player (one live connection per user)


class Player:
    def __init__(self, uid: int, name: str, ws: WebSocket):
        self.id = uid
        self.name = name
        self.ws = ws
        self.room = None
        self.reset()

    def reset(self):
        self.pos = 0              # characters typed correctly so far
        self.finished_at = None
        self.place = 0
        self.wpm = 0


class Room:
    def __init__(self, code: str, host: Player):
        self.code = code
        self.host_id = host.id
        self.players = {host.id: host}
        self.state = "lobby"      # lobby -> countdown -> racing -> done
        self.count = 0
        self.text = ""
        self.started_at = 0.0
        self.task = None


def snapshot(room: Room) -> dict:
    return {
        "type": "room",
        "code": room.code,
        "state": room.state,
        "host_id": room.host_id,
        "count": room.count,
        "text": room.text if room.state in ("racing", "done") else "",
        "total": len(room.text),
        "players": [
            {"id": p.id, "name": p.name, "pos": p.pos,
             "finished": p.finished_at is not None, "place": p.place, "wpm": p.wpm}
            for p in room.players.values()
        ],
    }


async def safe_send(ws: WebSocket, payload: dict) -> None:
    try:
        await ws.send_json(payload)
    except Exception:
        pass  # a dead connection is cleaned up by its own handler


async def safe_close(ws: WebSocket, code: int = 1000) -> None:
    try:
        await ws.close(code=code)
    except Exception:
        pass


async def broadcast(room: Room) -> None:
    payload = snapshot(room)
    for p in list(room.players.values()):
        await safe_send(p.ws, payload)


def new_room_code() -> str:
    while True:
        code = "".join(random.choices("ABCDEFGHJKLMNPQRSTUVWXYZ", k=4))
        if code not in rooms:
            return code


async def finish_room(room: Room) -> None:
    room.state = "done"
    await broadcast(room)


async def check_all_done(room: Room) -> None:
    if room.state == "racing" and room.players and all(
        p.finished_at is not None for p in room.players.values()
    ):
        await finish_room(room)


async def run_race(room: Room) -> None:
    try:
        for c in (3, 2, 1):
            room.count = c
            await broadcast(room)
            await asyncio.sleep(COUNTDOWN_STEP)
        room.count = 0
        room.text = random.choice(RACE_TEXTS)
        room.started_at = time.monotonic()
        room.state = "racing"
        await broadcast(room)
        while room.state == "racing" and time.monotonic() - room.started_at < RACE_SECONDS:
            await asyncio.sleep(0.5)
        if room.state == "racing":
            await finish_room(room)
    except asyncio.CancelledError:
        pass


async def leave_room(p: Player) -> None:
    room = p.room
    p.room = None
    if not room or room.players.get(p.id) is not p:
        return
    del room.players[p.id]
    if not room.players:
        if room.task:
            room.task.cancel()
        rooms.pop(room.code, None)
        return
    if room.host_id == p.id:
        room.host_id = next(iter(room.players))
    await broadcast(room)
    await check_all_done(room)


async def handle_race_message(p: Player, msg: dict) -> None:
    kind = msg.get("type")
    room = p.room

    if kind == "create":
        if len(rooms) >= MAX_ROOMS:
            await safe_send(p.ws, {"type": "error", "message": "Server is busy. Please try again later."})
            return
        if room:
            await leave_room(p)
        room = Room(new_room_code(), p)
        p.room = room
        p.reset()
        rooms[room.code] = room
        await broadcast(room)

    elif kind == "join":
        code = str(msg.get("code", "")).strip().upper()[:4]
        target = rooms.get(code)
        if not target or target.state != "lobby":
            await safe_send(p.ws, {"type": "error", "message": "Room not found, or the race has already started."})
        elif target is room:
            await broadcast(room)
        elif len(target.players) >= MAX_PLAYERS:
            await safe_send(p.ws, {"type": "error", "message": "This room is full."})
        else:
            if room:
                await leave_room(p)
            target.players[p.id] = p
            p.room = target
            p.reset()
            await broadcast(target)

    elif kind == "start":
        if not room or room.host_id != p.id or room.state != "lobby":
            return
        if len(room.players) < 2:
            await safe_send(p.ws, {"type": "error", "message": "You need at least 2 players to start a race."})
            return
        room.state = "countdown"
        for pl in room.players.values():
            pl.reset()
        room.task = asyncio.create_task(run_race(room))

    elif kind == "progress":
        if not room or room.state != "racing" or p.finished_at is not None:
            return
        try:
            pos = int(msg.get("pos", 0))
        except (TypeError, ValueError, OverflowError):
            return
        now = time.monotonic()
        limit = int((now - room.started_at) * MAX_RATE_CPS) + 5   # anti-cheat speed cap
        p.pos = max(0, min(pos, len(room.text), limit))
        if p.pos >= len(room.text):
            p.finished_at = now
            minutes = max(now - room.started_at, 0.5) / 60
            p.wpm = round(len(room.text) / 5 / minutes)
            p.place = sum(1 for q in room.players.values() if q.finished_at is not None)
        await broadcast(room)
        if p.finished_at is not None:
            await check_all_done(room)

    elif kind == "again":
        if room and room.host_id == p.id and room.state == "done":
            room.state = "lobby"
            room.text = ""
            for pl in room.players.values():
                pl.reset()
            await broadcast(room)


async def ws_authenticate(ws: WebSocket):
    """The token is sent in the first message, not in the URL, so it never lands in logs."""
    found = None
    try:
        raw = await asyncio.wait_for(ws.receive_text(), 10)
        token = json.loads(raw)["token"]
        data = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])

        def load():
            with SessionLocal() as db:
                u = db.get(User, int(data["sub"]))
                return (u.id, u.name) if u and not u.is_blocked else None

        found = await run_in_threadpool(load)
    except Exception:
        found = None
    if not found:
        await safe_close(ws, 1008)
    return found


@app.websocket("/ws/race")
async def race_ws(ws: WebSocket):
    await ws.accept()
    ip = ws.client.host if ws.client else "unknown"
    try:
        limiter.ensure(f"ws:{ip}", 30, 60)
    except HTTPException:
        await safe_close(ws, 1008)
        return
    limiter.hit(f"ws:{ip}")

    found = await ws_authenticate(ws)
    if not found:
        return
    player = Player(found[0], found[1], ws)
    old = active.get(player.id)
    active[player.id] = player
    if old:
        await safe_close(old.ws, 4000)   # one live connection per user
    await safe_send(ws, {"type": "hello", "id": player.id, "name": player.name})

    try:
        while True:
            raw = await ws.receive_text()
            try:
                limiter.ensure(f"wsmsg:{player.id}", 200, 10)
            except HTTPException:
                await safe_close(ws, 1008)
                break
            limiter.hit(f"wsmsg:{player.id}")
            if len(raw) > 300:
                continue
            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            if isinstance(msg, dict):
                await handle_race_message(player, msg)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        await leave_room(player)
        if active.get(player.id) is player:
            del active[player.id]



# ---------- Forgot password and email verification ----------
@app.post("/api/forgot-password")
def forgot_password(data: ForgotIn, request: Request, tasks: BackgroundTasks, db: Session = Depends(get_db)):
    ip, email = client_ip(request), data.email.lower()
    limiter.ensure(f"forgot-ip:{ip}", 5, 3600)
    limiter.ensure(f"forgot-email:{email}", 3, 3600)
    limiter.hit(f"forgot-ip:{ip}")
    limiter.hit(f"forgot-email:{email}")
    user = db.scalar(select(User).where(User.email == email))
    if user:
        raw = create_token(db, user.id, "reset", 30)
        tasks.add_task(
            send_link_email, user.email, user.name, "Reset your TypeFlow password",
            "We received a request to reset your password. This link works for 30 minutes.",
            "Reset password", f"{PUBLIC_URL}/reset#t={raw}",
            "If you did not ask for this, ignore this email. Your password will not change.",
        )
    # Same answer whether or not the email exists, so nobody can probe who has an account.
    return {"sent": True, "message": "If that email has a TypeFlow account, a reset link is on its way. Check your spam folder too."}


@app.post("/api/reset-password")
def reset_password(data: ResetIn, request: Request, db: Session = Depends(get_db)):
    ip = client_ip(request)
    limiter.ensure(f"reset-ip:{ip}", 10, 3600)
    limiter.hit(f"reset-ip:{ip}")
    user = use_token(db, data.token, "reset")
    if not user:
        raise HTTPException(400, "This reset link is invalid or has expired. Please request a new one.")
    user.password_hash = bcrypt.hashpw(pw_bytes(data.new_password), bcrypt.gensalt()).decode()
    user.email_verified = True  # they just proved they own this inbox
    db.commit()
    limiter.reset(f"login-email:{user.email}")  # lift any login lockout
    limiter.reset(f"pwcheck:{user.id}")
    return {"reset": True}


@app.post("/api/send-verification")
def send_verification(tasks: BackgroundTasks, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.email_verified:
        return {"already": True}
    limiter.ensure(f"verify-send:{user.id}", 3, 3600)
    limiter.hit(f"verify-send:{user.id}")
    queue_verification(tasks, db, user)
    return {"sent": True}


@app.post("/api/verify-email")
def verify_email(data: TokenIn, request: Request, db: Session = Depends(get_db)):
    ip = client_ip(request)
    limiter.ensure(f"verify-ip:{ip}", 20, 3600)
    limiter.hit(f"verify-ip:{ip}")
    user = use_token(db, data.token, "verify")
    if not user:
        raise HTTPException(400, "This verification link is invalid or has expired.")
    user.email_verified = True
    db.commit()
    return {"verified": True}


# ---------- Admin panel ----------
def log_admin(admin: User, action: str, target: str) -> None:
    print(f"ADMIN {admin.email} {action} {target}")   # visible in the server logs


def target_user(db: Session, uid: int) -> User:
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "User not found")
    if is_admin(u):
        raise HTTPException(400, "Admins cannot be changed from the admin panel")
    return u


@app.get("/api/admin/stats")
def admin_stats(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    now = now_utc()
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return {
        "users": db.scalar(select(func.count(User.id))),
        "verified": db.scalar(select(func.count(User.id)).where(User.email_verified.is_(True))),
        "blocked": db.scalar(select(func.count(User.id)).where(User.is_blocked.is_(True))),
        "new_7d": db.scalar(select(func.count(User.id)).where(User.created_at >= now - timedelta(days=7))),
        "results": db.scalar(select(func.count(Result.id))),
        "today": db.scalar(select(func.count(Result.id)).where(Result.created_at >= today)),
    }


@app.get("/api/admin/users")
def admin_users(
    q: str = "",
    page: int = 1,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    per = 25
    page = max(1, min(page, 10000))
    q = q.strip()[:100]
    counts = (
        select(Result.user_id.label("uid"), func.count(Result.id).label("n"))
        .group_by(Result.user_id)
        .subquery()
    )
    conds = []
    if q:
        like = f"%{q.lower()}%"
        conds.append(or_(func.lower(User.name).like(like), func.lower(User.email).like(like)))

    total_q = select(func.count(User.id))
    rows_q = select(User, func.coalesce(counts.c.n, 0)).outerjoin(counts, counts.c.uid == User.id)
    for c in conds:
        total_q = total_q.where(c)
        rows_q = rows_q.where(c)
    total = db.scalar(total_q)
    rows = db.execute(rows_q.order_by(User.id.desc()).offset((page - 1) * per).limit(per)).all()
    return {
        "total": total, "page": page, "per": per,
        "users": [
            {"id": u.id, "name": u.name, "email": u.email, "verified": bool(u.email_verified),
             "blocked": bool(u.is_blocked), "admin": is_admin(u), "tests": n,
             "joined": u.created_at.isoformat() + "Z"}
            for u, n in rows
        ],
    }


@app.post("/api/admin/users/{uid}/block")
def admin_block(uid: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = target_user(db, uid)
    u.is_blocked = True
    db.commit()
    log_admin(admin, "blocked", u.email)
    return {"blocked": True}


@app.post("/api/admin/users/{uid}/unblock")
def admin_unblock(uid: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = target_user(db, uid)
    u.is_blocked = False
    db.commit()
    log_admin(admin, "unblocked", u.email)
    return {"blocked": False}


@app.delete("/api/admin/users/{uid}/results")
def admin_reset_scores(uid: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = target_user(db, uid)
    removed = db.execute(delete(Result).where(Result.user_id == u.id)).rowcount
    db.commit()
    log_admin(admin, f"removed {removed} scores of", u.email)
    return {"removed": removed}


@app.delete("/api/admin/users/{uid}")
def admin_delete_user(uid: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = target_user(db, uid)
    email = u.email
    db.execute(delete(Result).where(Result.user_id == u.id))
    db.execute(delete(Friendship).where(or_(Friendship.requester_id == u.id, Friendship.addressee_id == u.id)))
    db.execute(delete(EmailToken).where(EmailToken.user_id == u.id))
    db.delete(u)
    db.commit()
    log_admin(admin, "deleted account", email)
    return {"deleted": True}