"""Minimal smoke test. Run with: pytest -q (after installing requirements and pytest)."""
from fastapi.testclient import TestClient
from app.main import app

def test_health():
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["service"] == "drift-ai-api"
