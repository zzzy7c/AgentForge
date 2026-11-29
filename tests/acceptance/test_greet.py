from app import app
from fastapi.testclient import TestClient


def test_trim_name() -> None:
    response = TestClient(app).get("/greet", params={"name": "  Alice  "})
    assert response.status_code == 200
    assert response.json() == {"message": "Hello, Alice!"}
