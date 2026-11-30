from app import app
from fastapi.testclient import TestClient


def test_behavior() -> None:
    client = TestClient(app)
    assert client.get("/square", params={"value": 0}).json() == {"result": 0}
    assert client.get("/square", params={"value": -7}).json() == {"result": 49}
