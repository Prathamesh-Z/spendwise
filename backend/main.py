"""SpendWise API - personal expense tracker.

FastAPI + SQLAlchemy. Uses PostgreSQL when DATABASE_URL is set
(e.g. postgresql+psycopg2://user:pass@localhost:5432/spendwise),
otherwise falls back to a local SQLite file so it runs anywhere.
Auth is JWT (HS256) with PBKDF2-hashed passwords.
"""
import base64, hashlib, hmac, json, os, time
from datetime import date
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import Column, Date, Float, ForeignKey, Integer, String, create_engine, func
from sqlalchemy.orm import declarative_base, relationship, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./spendwise.db")
SECRET = os.getenv("JWT_SECRET", "dev-secret-change-in-production")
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

# --- schemas ----------------------------------------------------------------
class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=6)

class LoginIn(BaseModel):
    email: EmailStr
    password: str

class ExpenseIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    amount: float = Field(gt=0)
    category: str = Field(min_length=1, max_length=60)
    spent_on: Optional[date] = None
    note: str = ""

def expense_out(e: Expense) -> dict:
    return {"id": e.id, "title": e.title, "amount": e.amount, "category": e.category,
            "spent_on": e.spent_on.isoformat(), "note": e.note}

app = FastAPI(title="SpendWise API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

@app.get("/health")
def health():
    return {"status": "ok", "service": "spendwise"}

@app.post("/auth/register", status_code=201)
def register(body: RegisterIn, db=Depends(get_db)):
    if db.query(User).filter_by(email=body.email.lower()).first():
        raise HTTPException(409, "Email already registered")
    user = User(name=body.name, email=body.email.lower(), password_hash=hash_password(body.password))
    db.add(user); db.commit(); db.refresh(user)
    return {"token": make_token(user.id), "user": {"id": user.id, "name": user.name, "email": user.email}}

@app.post("/auth/login")
def login(body: LoginIn, db=Depends(get_db)):
    user = db.query(User).filter_by(email=body.email.lower()).first()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    return {"token": make_token(user.id), "user": {"id": user.id, "name": user.name, "email": user.email}}

@app.get("/expenses")
def list_expenses(category: Optional[str] = None, user: User = Depends(current_user), db=Depends(get_db)):
    q = db.query(Expense).filter_by(user_id=user.id)
    if category:
        q = q.filter_by(category=category)
    return [expense_out(e) for e in q.order_by(Expense.spent_on.desc(), Expense.id.desc()).all()]

@app.post("/expenses", status_code=201)
def create_expense(body: ExpenseIn, user: User = Depends(current_user), db=Depends(get_db)):
    e = Expense(user_id=user.id, title=body.title, amount=body.amount, category=body.category,
                spent_on=body.spent_on or date.today(), note=body.note)
    db.add(e); db.commit(); db.refresh(e)
    return expense_out(e)

@app.put("/expenses/{expense_id}")
def update_expense(expense_id: int, body: ExpenseIn, user: User = Depends(current_user), db=Depends(get_db)):
    e = db.query(Expense).filter_by(id=expense_id, user_id=user.id).first()
    if not e:
        raise HTTPException(404, "Expense not found")
    e.title, e.amount, e.category, e.note = body.title, body.amount, body.category, body.note
    if body.spent_on:
        e.spent_on = body.spent_on
    db.commit(); db.refresh(e)
    return expense_out(e)

@app.delete("/expenses/{expense_id}", status_code=204)
def delete_expense(expense_id: int, user: User = Depends(current_user), db=Depends(get_db)):
    e = db.query(Expense).filter_by(id=expense_id, user_id=user.id).first()
    if not e:
        raise HTTPException(404, "Expense not found")
    db.delete(e); db.commit()

@app.get("/analytics/summary")
def summary(user: User = Depends(current_user), db=Depends(get_db)):
    total = db.query(func.coalesce(func.sum(Expense.amount), 0)).filter_by(user_id=user.id).scalar()
    count = db.query(func.count(Expense.id)).filter_by(user_id=user.id).scalar()
    by_category = (db.query(Expense.category, func.sum(Expense.amount))
                   .filter_by(user_id=user.id).group_by(Expense.category)
                   .order_by(func.sum(Expense.amount).desc()).all())
    return {"total_spent": round(float(total), 2), "expense_count": count,
            "by_category": [{"category": c, "total": round(float(t), 2)} for c, t in by_category]}
