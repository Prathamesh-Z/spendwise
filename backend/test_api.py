import os
os.environ["DATABASE_URL"] = "sqlite:///./test_spendwise.db"
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

def test_full_flow():
    r = client.post("/auth/register", json={"name": "Test", "email": "t@example.com", "password": "secret1"})
    assert r.status_code in (201, 409)
    r = client.post("/auth/login", json={"email": "t@example.com", "password": "secret1"})
    assert r.status_code == 200
    headers = {"Authorization": f"Bearer {r.json()['token']}"}
    r = client.post("/expenses", headers=headers,
                    json={"title": "Groceries", "amount": 850, "category": "Food"})
    assert r.status_code == 201
    expense_id = r.json()["id"]
    r = client.get("/analytics/summary", headers=headers)
    assert r.status_code == 200 and r.json()["total_spent"] >= 850
    assert any(c["category"] == "Food" for c in r.json()["by_category"])
    r = client.delete(f"/expenses/{expense_id}", headers=headers)
    assert r.status_code == 204

def test_auth_required():
    assert client.get("/expenses").status_code == 401
