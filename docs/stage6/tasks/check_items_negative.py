from app import app
from fastapi.testclient import TestClient


def test_behavior() -> None:
    client = TestClient(app)
    assert client.get("/items", params={"limit": -1}).status_code == 422
    assert len(client.get("/items", params={"limit": 100}).json()["items"]) == 100
