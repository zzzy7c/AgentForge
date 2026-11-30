from app import app
from fastapi.testclient import TestClient


def test_behavior() -> None:
    client = TestClient(app)
    assert client.get("/greet", params={"name": "  Alice  "}).json() == {"message": "Hello, Alice!"}
