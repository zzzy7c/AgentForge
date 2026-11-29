import pytest
from app import app
from fastapi.testclient import TestClient


@pytest.mark.parametrize("value", [-3, 0, 5])
def test_square(value: int) -> None:
    response = TestClient(app).get("/square", params={"value": value})
    assert response.status_code == 200
    assert response.json() == {"result": value * value}
