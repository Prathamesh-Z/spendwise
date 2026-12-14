# SpendWise - Personal Expense Tracker

A full-stack personal expense tracker built with **React, FastAPI and PostgreSQL**.
Users register, log expenses by category, and see category-wise spending analytics
on a dashboard.

## Features
- JWT authentication (register / login) with PBKDF2-hashed passwords
- Expense CRUD with categories, dates and notes
- Category filter and recent-expenses list
- Analytics summary: total spent, expense count, spending by category (bar chart)
- PostgreSQL in production, SQLite fallback for local development

## Tech Stack
- **Frontend:** React, Vite
- **Backend:** Python, FastAPI, SQLAlchemy, Pydantic
- **Database:** PostgreSQL (SQLite fallback locally)
- **Auth:** JWT (HS256)

## Run locally

### Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```
API docs: http://localhost:8000/docs

To use PostgreSQL instead of SQLite:
```bash
# PowerShell
$env:DATABASE_URL = "postgresql+psycopg2://postgres:password@localhost:5432/spendwise"
uvicorn main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```
Open http://localhost:5173

### Tests
```bash
cd backend
pip install pytest httpx
pytest -q
```

## API
| Method | Endpoint | Description |
|---|---|---|
| POST | `/auth/register` | Create account, returns JWT |
| POST | `/auth/login` | Log in, returns JWT |
| GET | `/expenses?category=Food` | List expenses (optional filter) |
| POST | `/expenses` | Add expense |
| PUT | `/expenses/{id}` | Update expense |
| DELETE | `/expenses/{id}` | Delete expense |
| GET | `/analytics/summary` | Totals and category breakdown |

## Project structure
```
spendwise/
  backend/    FastAPI app (main.py), requirements, tests
  frontend/   React + Vite app
```

Built by Prathamesh Zende - BCA final year, YMIM Karad.
