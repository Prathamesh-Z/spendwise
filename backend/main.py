"""SpendWise API - personal expense tracker.

FastAPI + SQLAlchemy. Uses PostgreSQL when DATABASE_URL is set
(e.g. postgresql+psycopg2://user:pass@localhost:5432/spendwise),
otherwise falls back to a local SQLite file so it runs anywhere.
Auth is JWT (HS256) with PBKDF2-hashed passwords.
"""
import base64, copy, hashlib, hmac, json, os, threading, time
from datetime import date, timedelta
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import Column, Date, Float, ForeignKey, Integer, String, create_engine, func, inspect, text
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./spendwise.db")
SECRET = os.getenv("JWT_SECRET", "dev-secret-change-in-production")
# Role-based access: emails listed here (comma-separated) get the admin role.
ADMIN_EMAILS = {e.strip().lower() for e in os.getenv("ADMIN_EMAILS", "").split(",") if e.strip()}
ANALYTICS_CACHE_TTL = float(os.getenv("ANALYTICS_CACHE_TTL_SECONDS", "60"))
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False)
Base = declarative_base()

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String(120), nullable=False)
    email = Column(String(200), unique=True, index=True, nullable=False)
    password_hash = Column(String(300), nullable=False)
    role = Column(String(20), nullable=False, default="user", server_default="user")
    expenses = relationship("Expense", back_populates="owner", cascade="all, delete-orphan")

class Expense(Base):
    __tablename__ = "expenses"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    title = Column(String(200), nullable=False)
    amount = Column(Float, nullable=False)
    category = Column(String(60), index=True, nullable=False)
    spent_on = Column(Date, default=date.today, nullable=False)
    note = Column(String(300), default="")
    owner = relationship("User", back_populates="expenses")

Base.metadata.create_all(engine)

def _ensure_role_column():
    """Add users.role to databases created before RBAC (create_all won't)."""
    cols = {c["name"] for c in inspect(engine).get_columns("users")}
    if "role" not in cols:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE users ADD COLUMN role VARCHAR(20) NOT NULL DEFAULT 'user'"))

_ensure_role_column()

def role_for_email(email: str) -> str:
    return "admin" if email.lower() in ADMIN_EMAILS else "user"

def user_out(user: "User") -> dict:
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role or "user"}

# --- analytics cache ---------------------------------------------------------
# In-memory TTL cache for /analytics/summary, keyed by user id. Same
# get-or-compute + invalidate-on-write pattern a Redis cache would use;
# swapping the dict for Redis is a drop-in change for multi-instance deploys.
_analytics_cache: dict = {}
_cache_lock = threading.Lock()

def cache_get(user_id: int):
    with _cache_lock:
        hit = _analytics_cache.get(user_id)
        if hit and hit[0] > time.time():
            return copy.deepcopy(hit[1])
        _analytics_cache.pop(user_id, None)
    return None

def cache_set(user_id: int, payload: dict):
    with _cache_lock:
        _analytics_cache[user_id] = (time.time() + ANALYTICS_CACHE_TTL, copy.deepcopy(payload))

def cache_invalidate(user_id: int):
    with _cache_lock:
        _analytics_cache.pop(user_id, None)

# --- auth helpers -----------------------------------------------------------
def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 120_000)
    return base64.b64encode(salt).decode() + "$" + base64.b64encode(dk).decode()

def verify_password(password: str, stored: str) -> bool:
    try:
        salt_b64, dk_b64 = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_b64), 120_000)
        return hmac.compare_digest(base64.b64encode(dk).decode(), dk_b64)
    except Exception:
        return False

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

def make_token(user_id: int) -> str:
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = _b64(json.dumps({"sub": user_id, "exp": int(time.time()) + 7 * 24 * 3600}).encode())
    sig = _b64(hmac.new(SECRET.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"

def parse_token(token: str) -> int:
    try:
        header, payload, sig = token.split(".")
        expected = _b64(hmac.new(SECRET.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            raise ValueError
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if data["exp"] < time.time():
            raise ValueError
        return int(data["sub"])
    except Exception:
        raise HTTPException(401, "Invalid or expired token")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def current_user(authorization: str = Header(default=""), db=Depends(get_db)) -> User:
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing bearer token")
    user = db.get(User, parse_token(authorization[7:]))
    if not user:
        raise HTTPException(401, "User not found")
    return user

def require_admin(user: User = Depends(current_user)) -> User:
    if (user.role or "user") != "admin":
        raise HTTPException(403, "Admin access required")
    return user

# --- schemas ----------------------------------------------------------------
class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=6)

class LoginIn(BaseModel):
    email: EmailStr
    password: str

CATEGORIES = {"Food","Travel","Shopping","Bills","Education","Entertainment","Health","Other"}

class ExpenseIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    amount: float = Field(gt=0, le=10_000_000)
    category: str = Field(min_length=1, max_length=60)
    spent_on: Optional[date] = None
    note: str = Field(default="", max_length=300)

    def clean(self):
        self.title = self.title.strip()
        self.category = self.category.strip().title()
        self.note = self.note.strip()
        if not self.title:
            raise HTTPException(422, "Title cannot be blank")
        if self.category not in CATEGORIES:
            raise HTTPException(422, f"Category must be one of: {', '.join(sorted(CATEGORIES))}")
        if self.spent_on and self.spent_on > date.today() + timedelta(days=1):
            raise HTTPException(422, "Expense date cannot be in the future")
        self.amount = round(self.amount, 2)
        return self

def expense_out(e: Expense) -> dict:
    return {"id": e.id, "title": e.title, "amount": e.amount, "category": e.category,
            "spent_on": e.spent_on.isoformat(), "note": e.note}

app = FastAPI(title="SpendWise API", version="1.2.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

@app.get("/health")
def health():
    return {"status": "ok", "service": "spendwise"}

@app.post("/auth/register", status_code=201)
def register(body: RegisterIn, db=Depends(get_db)):
    if db.query(User).filter_by(email=body.email.lower()).first():
        raise HTTPException(409, "Email already registered")
    user = User(name=body.name.strip(), email=body.email.lower(), password_hash=hash_password(body.password), role=role_for_email(body.email))
    db.add(user)
    try:
        db.commit()
    except Exception:
        db.rollback(); raise HTTPException(409, "Email already registered")
    db.refresh(user)
    return {"token": make_token(user.id), "user": user_out(user)}

@app.post("/auth/login")
def login(body: LoginIn, db=Depends(get_db)):
    user = db.query(User).filter_by(email=body.email.lower()).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    # Keep role in sync with ADMIN_EMAILS so promotion/demotion needs no DB edit.
    if user.role != role_for_email(user.email):
        user.role = role_for_email(user.email); db.commit(); db.refresh(user)
    return {"token": make_token(user.id), "user": user_out(user)}

@app.get("/expenses")
def list_expenses(category: Optional[str] = None, search: Optional[str] = None,
                  limit: int = 100, user: User = Depends(current_user), db=Depends(get_db)):
    q = db.query(Expense).filter_by(user_id=user.id)
    if category:
        q = q.filter_by(category=category.strip().title())
    if search:
        q = q.filter(Expense.title.ilike(f"%{search.strip()}%"))
    limit = max(1, min(limit, 500))
    return [expense_out(e) for e in q.order_by(Expense.spent_on.desc(), Expense.id.desc()).limit(limit).all()]

@app.post("/expenses", status_code=201)
def create_expense(body: ExpenseIn, user: User = Depends(current_user), db=Depends(get_db)):
    body.clean()
    e = Expense(user_id=user.id, title=body.title, amount=body.amount, category=body.category,
                spent_on=body.spent_on or date.today(), note=body.note)
    db.add(e); db.commit(); db.refresh(e); cache_invalidate(user.id)
    return expense_out(e)

@app.put("/expenses/{expense_id}")
def update_expense(expense_id: int, body: ExpenseIn, user: User = Depends(current_user), db=Depends(get_db)):
    e = db.query(Expense).filter_by(id=expense_id, user_id=user.id).first()
    if not e:
        raise HTTPException(404, "Expense not found")
    body.clean()
    e.title, e.amount, e.category, e.note = body.title, body.amount, body.category, body.note
    if body.spent_on:
        e.spent_on = body.spent_on
    db.commit(); db.refresh(e); cache_invalidate(user.id)
    return expense_out(e)

@app.delete("/expenses/{expense_id}", status_code=204)
def delete_expense(expense_id: int, user: User = Depends(current_user), db=Depends(get_db)):
    e = db.query(Expense).filter_by(id=expense_id, user_id=user.id).first()
    if not e:
        raise HTTPException(404, "Expense not found")
    db.delete(e); db.commit(); cache_invalidate(user.id)

@app.get("/analytics/summary")
def summary(user: User = Depends(current_user), db=Depends(get_db)):
    cached = cache_get(user.id)
    if cached is not None:
        return cached
    total = db.query(func.coalesce(func.sum(Expense.amount), 0)).filter_by(user_id=user.id).scalar()
    count = db.query(func.count(Expense.id)).filter_by(user_id=user.id).scalar()
    by_category = (db.query(Expense.category, func.sum(Expense.amount))
                   .filter_by(user_id=user.id).group_by(Expense.category)
                   .order_by(func.sum(Expense.amount).desc()).all())
    today = date.today()
    month_start = today.replace(day=1)
    monthly = (db.query(func.coalesce(func.sum(Expense.amount), 0))
               .filter(Expense.user_id == user.id, Expense.spent_on >= month_start).scalar())
    cats = [{"category": c, "total": round(float(t), 2)} for c, t in by_category]
    payload = {"total_spent": round(float(total), 2), "expense_count": count,
            "monthly_spent": round(float(monthly), 2),
            "average_expense": round(float(total) / count, 2) if count else 0,
            "top_category": cats[0]["category"] if cats else None,
            "by_category": cats}
    cache_set(user.id, payload)
    return payload

@app.get("/admin/overview")
def admin_overview(admin: User = Depends(require_admin), db=Depends(get_db)):
    """Platform-wide totals. Admin role only; normal users get 403."""
    total_users = db.query(func.count(User.id)).scalar()
    total_expenses = db.query(func.count(Expense.id)).scalar()
    total_amount = db.query(func.coalesce(func.sum(Expense.amount), 0)).scalar()
    by_category = (db.query(Expense.category, func.sum(Expense.amount), func.count(Expense.id))
                   .group_by(Expense.category)
                   .order_by(func.sum(Expense.amount).desc()).all())
    return {"total_users": total_users, "total_expenses": total_expenses,
            "total_amount": round(float(total_amount), 2),
            "by_category": [{"category": c, "total": round(float(t), 2), "count": n}
                            for c, t, n in by_category]}

@app.get("/")
def root():
    return {"service": "spendwise", "docs": "/docs", "health": "/health"}
