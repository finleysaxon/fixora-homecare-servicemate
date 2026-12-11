
import sys
from pathlib import Path

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

from app import main
from app import database as db

client = TestClient(main.app)


def create_test_customer():
    customer_id = db.create_customer(
        name="Backend Test Customer"
    )
    return customer_id


def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_home_endpoint():
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["variant"] == "V10 - Changing Rules"


def test_provider_status():
    response = client.get("/api/providers")
    assert response.status_code == 200
    payload = response.json()
    assert "Gemini" in payload
    assert "Groq" in payload


def test_provider_status_does_not_expose_api_key():
    response = client.get("/api/providers")
    assert response.status_code == 200
    assert "api_key" not in str(response.json()).lower()


def test_register_customer():
    response = client.post(
        "/api/customers/register",
        json={"name": "Test Registration Customer"}
    )
    assert response.status_code == 200
    assert response.json()["success"] is True
    assert response.json()["customer"]["customer_id"].startswith("CUS_")


def test_register_customer_rejects_short_name():
    response = client.post(
        "/api/customers/register",
        json={"name": "A"}
    )
    assert response.status_code == 422


def test_get_existing_customer():
    customer_id = create_test_customer()
    response = client.get(f"/api/customers/{customer_id}")
    assert response.status_code == 200
    assert response.json()["customer"]["customer_id"] == customer_id


def test_get_unknown_customer():
    response = client.get("/api/customers/UNKNOWN_CUSTOMER")
    assert response.status_code == 404


def test_customer_repairs_endpoint():
    customer_id = create_test_customer()
    response = client.get(
        f"/api/customers/{customer_id}/repairs"
    )
    assert response.status_code == 200
    assert response.json()["repairs"] == []


def test_customer_appointments_endpoint():
    customer_id = create_test_customer()
    response = client.get(
        f"/api/customers/{customer_id}/appointments"
    )
    assert response.status_code == 200
    assert response.json()["appointments"] == []


def test_customer_warranties_endpoint():
    customer_id = create_test_customer()
    response = client.get(
        f"/api/customers/{customer_id}/warranties"
    )
    assert response.status_code == 200
    assert response.json()["warranties"] == []


def test_chat_rejects_unknown_customer():
    response = client.post(
        "/api/chat",
        json={
            "provider": "Gemini",
            "customer_id": "UNKNOWN_CUSTOMER",
            "message": "Hello"
        }
    )
    assert response.status_code == 404


def test_chat_rejects_unknown_provider():
    customer_id = create_test_customer()
    response = client.post(
        "/api/chat",
        json={
            "provider": "Unknown",
            "customer_id": customer_id,
            "message": "Hello"
        }
    )
    assert response.status_code == 422
