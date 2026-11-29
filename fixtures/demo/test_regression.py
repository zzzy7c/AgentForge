from app import app
from fastapi.testclient import TestClient

client = TestClient(app)


def test_existing_contracts() -> None:
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/greet").json() == {"message": "Hello, World!"}
    assert client.get("/square", params={"value": 2}).json() == {"result": 4}
    assert client.get("/items", params={"limit": 3}).json() == {"items": [0, 1, 2]}
