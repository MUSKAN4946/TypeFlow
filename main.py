import os
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

import bcrypt
import jwt
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import (
    DateTime, Float, ForeignKey, Integer, String, UniqueConstraint,
    create_engine, delete, func, or_, select,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

DEV_KEY = "dev-only-secret-key-change-me-in-production-0123456789"
SECRET_KEY = os.getenv("SECRET_KEY", DEV_KEY)
if os.getenv("RENDER") and SECRET_KEY == DEV_KEY:
    # Render sets RENDER=true automatically; never run production with the public dev key
    raise RuntimeError("SECRET_KEY environment variable must be set in production")
ALGORITHM = "HS256"
TOKEN_DAYS = 7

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






Base.metadata.create_all(engine)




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
    return user


def user_out(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email}



def check_password(user: User, password: str) -> bool:
    return bcrypt.checkpw(pw_bytes(password), user.password_hash.encode())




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
def signup(data: SignupIn, request: Request, db: Session = Depends(get_db)):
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
        .where(Result.mode == mode, Result.option == option)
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