from app import app
from fastapi.testclient import TestClient


def test_behavior() -> None:
    client = TestClient(app)
    assert client.get("/greet", params={"name": "  Alice  "}).json() == {"message": "Hello, Alice!"}
    assert client.get("/square", params={"value": -3}).json() == {"result": 9}
    assert client.get("/square", params={"value": 4}).json() == {"result": 16}
    assert client.get("/items", params={"limit": 0}).status_code == 422
    assert client.get("/items", params={"limit": 101}).status_code == 422
    assert len(client.get("/items").json()["items"]) == 10
