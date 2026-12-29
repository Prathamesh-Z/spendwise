# SpendWise - Personal Expense Tracker

A full-stack personal expense tracker built with **React, FastAPI and PostgreSQL**.
Users register, log expenses by category, and see category-wise spending analytics
on a dashboard.

## Features
- JWT authentication (register / login) with PBKDF2-hashed passwords
- Role-based access control: `user` / `admin` roles (admins set via
  `ADMIN_EMAILS`), admin-only platform overview at `GET /admin/overview`
  (normal users get 403), admin panel in the UI for admin accounts
- Expense CRUD (create, edit, delete) with categories, dates and notes
- Search + category filter on the recent-expenses list
- Analytics summary: total spent, this-month total, average expense, top category,
  spending by category (bar chart), served through an in-memory TTL cache
  (60s default) that is invalidated on every expense create/update/delete -
  the same get-or-compute + invalidate-on-write pattern a Redis cache uses
- Input validation (positive amounts, known categories, no future dates),
  per-user data isolation, expired-token handling
- Docker: `docker compose up --build` runs frontend + backend + PostgreSQL
- GitHub Actions CI workflow (`.github/workflows/ci.yml`): backend tests +
  frontend build on every push
- PostgreSQL in production, SQLite fallback for local development

## Tech Stack
- **Frontend:** React, Vite
- **Backend:** Python, FastAPI, SQLAlchemy, Pydantic
- **Database:** PostgreSQL (SQLite fallback locally)
- **Auth:** JWT (HS256)

## Run with Docker
```bash
docker compose up --build
```
Frontend: http://localhost:5173 - API: http://localhost:8000/docs
Set `ADMIN_EMAILS=you@example.com` in your shell first to get the admin role.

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
pip install -r requirements-dev.txt
pytest -q
```

## API
| Method | Endpoint | Description |
|---|---|---|
| POST | `/auth/register` | Create account, returns JWT |
| POST | `/auth/login` | Log in, returns JWT |
| GET | `/expenses?category=Food&search=bus` | List expenses (filter + search) |
| POST | `/expenses` | Add expense |
| PUT | `/expenses/{id}` | Update expense |
| DELETE | `/expenses/{id}` | Delete expense |
| GET | `/analytics/summary` | Totals and category breakdown (TTL-cached) |
| GET | `/admin/overview` | Platform totals, admin role only (403 otherwise) |

## Project structure
```
spendwise/
  backend/    FastAPI app (main.py), requirements, tests, Dockerfile
  frontend/   React + Vite app, Dockerfile (nginx serve)
  docker-compose.yml   frontend + backend + PostgreSQL
```

Built by Prathamesh Zende - BCA final year, YMIM Karad.
