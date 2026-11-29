import pytest
from app import app
from fastapi.testclient import TestClient


@pytest.mark.parametrize("limit", [-1, 0, 101])
def test_reject_invalid_limit(limit: int) -> None:
    assert TestClient(app).get("/items", params={"limit": limit}).status_code == 422


@pytest.mark.parametrize("limit", [1, 100])
def test_accept_boundary(limit: int) -> None:
    response = TestClient(app).get("/items", params={"limit": limit})
    assert response.status_code == 200
    assert len(response.json()["items"]) == limit
