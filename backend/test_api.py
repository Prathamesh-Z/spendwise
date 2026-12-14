import os, uuid
os.environ["DATABASE_URL"] = "sqlite:///./test_spendwise.db"
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def fresh_user():
    email = f"user-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/auth/register", json={"name": "Test", "email": email, "password": "secret1"})
    assert r.status_code == 201, r.text
    return email, {"Authorization": f"Bearer {r.json()['token']}"}

def test_full_flow():
    _, headers = fresh_user()
    r = client.post("/expenses", headers=headers,
                    json={"title": "Groceries", "amount": 850, "category": "Food"})
    assert r.status_code == 201
    expense_id = r.json()["id"]
    r = client.put(f"/expenses/{expense_id}", headers=headers,
                   json={"title": "Groceries (weekly)", "amount": 900, "category": "Food"})
    assert r.status_code == 200 and r.json()["amount"] == 900
    r = client.get("/analytics/summary", headers=headers)
    body = r.json()
    assert r.status_code == 200 and body["total_spent"] == 900
    assert body["monthly_spent"] == 900 and body["top_category"] == "Food"
    assert client.delete(f"/expenses/{expense_id}", headers=headers).status_code == 204
    assert client.get("/expenses", headers=headers).json() == []

def test_auth_required_and_bad_token():
    assert client.get("/expenses").status_code == 401
    assert client.get("/expenses", headers={"Authorization": "Bearer junk"}).status_code == 401

def test_duplicate_email_and_wrong_password():
    email, _ = fresh_user()
    assert client.post("/auth/register", json={"name": "X", "email": email, "password": "secret1"}).status_code == 409
    assert client.post("/auth/login", json={"email": email, "password": "wrong-pass"}).status_code == 401
    assert client.post("/auth/login", json={"email": email.upper(), "password": "secret1"}).status_code == 200

def test_validation():
    _, headers = fresh_user()
    for payload in [
        {"title": "X", "amount": 0, "category": "Food"},
        {"title": "X", "amount": -5, "category": "Food"},
        {"title": "   ", "amount": 10, "category": "Food"},
        {"title": "X", "amount": 10, "category": "Gambling"},
        {"title": "X", "amount": 10, "category": "Food", "spent_on": "2999-01-01"},
    ]:
        assert client.post("/expenses", headers=headers, json=payload).status_code == 422, payload

def test_user_isolation_search_and_filter():
    _, h1 = fresh_user(); _, h2 = fresh_user()
    r = client.post("/expenses", headers=h1, json={"title": "Bus pass", "amount": 400, "category": "Travel"})
    eid = r.json()["id"]
    assert client.get("/expenses", headers=h2).json() == []
    assert client.delete(f"/expenses/{eid}", headers=h2).status_code == 404
    assert len(client.get("/expenses?search=bus", headers=h1).json()) == 1
    assert len(client.get("/expenses?category=Food", headers=h1).json()) == 0
    assert client.get("/analytics/summary", headers=h2).json()["total_spent"] == 0

def test_health():
    assert client.get("/health").json()["status"] == "ok"
