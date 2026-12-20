import os
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

import bcrypt
import jwt
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, create_engine, delete, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-secret-key-change-me-in-production-0123456789")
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


Base.metadata.create_all(engine)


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




# ---------- App ----------
app = FastAPI(title="TypeFlow")
app.mount("/static", StaticFiles(directory="static"), name="static")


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
def signup(data: SignupIn, db: Session = Depends(get_db)):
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
def login(data: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if not user or not bcrypt.checkpw(pw_bytes(data.password), user.password_hash.encode()):
        raise HTTPException(401, "Wrong email or password")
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
    if not check_password(user, data.current_password):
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
    if not check_password(user, data.password):
        raise HTTPException(400, "Password is incorrect")
    db.execute(delete(Result).where(Result.user_id == user.id))
    db.delete(user)
    db.commit()
    return {"deleted": True}









@app.post("/api/results", status_code=201)
def save_result(
    data: ResultIn,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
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
    }


@app.get("/api/leaderboard")
def leaderboard(
    mode: Literal["sprint", "goal", "paragraph", "code", "daily"] = "sprint",
    option: str = "30",
    db: Session = Depends(get_db),
):
    if mode == "daily":
        option = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    rows = db.execute(
        select(
            User.id,
            User.name,
            func.max(Result.wpm).label("wpm"),
            func.avg(Result.accuracy).label("acc"),
            func.count(Result.id).label("tests"),
        )
        .join(Result, Result.user_id == User.id)
        .where(Result.mode == mode, Result.option == option)
        .group_by(User.id, User.name)
        .order_by(func.max(Result.wpm).desc(), User.name)
        .limit(20)
    ).all()
    return [
        {"rank": i + 1, "user_id": r.id, "name": r.name, "wpm": r.wpm,
         "accuracy": round(r.acc or 0), "tests": r.tests}
        for i, r in enumerate(rows)
    ]