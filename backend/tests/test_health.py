from fastapi.testclient import TestClient
from unittest.mock import patch
from sqlalchemy.exc import OperationalError
from app.main import app


client = TestClient(app)


def test_health_endpoint():

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"
    assert response.json()["version"] == "0.1.0"


def test_readiness_endpoint():

    response = client.get("/api/v1/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "ready"
    assert response.json()["database"] == "connected"




def test_readiness_database_unavailable():

    with patch(
        "app.main.engine.connect",
        side_effect=OperationalError(
            "SELECT 1",
            {},
            Exception("Database unavailable")
        )
    ):

        response = client.get("/api/v1/ready")

        assert response.status_code == 503
        assert response.json()["detail"] == "Database unavailable"

def test_invalid_endpoint():

        response = client.get("/api/v1/invalid")

        assert response.status_code == 404