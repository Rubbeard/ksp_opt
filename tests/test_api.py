"""Модульные тесты операций интерфейса и контракта API (Вариант 3).

Проверяемые операции:
1. Защита маршрутов: запрос без авторизации возвращает 401 Unauthorized (для API) или 307 Redirect (для HTML).
2. Контракт списка записей: проверка пагинации и структуры полей.
3. Валидация входных данных: передача неполных данных при создании записи возвращает 422 Unprocessable Entity.
4. Контракт карточки записи: корректный код ответа и схема данных.
"""
import pytest
from fastapi.testclient import TestClient

from app.auth import create_token
from app.db import get_db
from app.main import app

client = TestClient(app)


def test_unauthorized_api_returns_401():
    """Операция GET /api/appointments без токена возвращает 401."""
    response = client.get("/api/appointments")
    assert response.status_code == 401
    assert "detail" in response.json()


def test_unauthorized_html_redirects_to_login():
    """Обращение к HTML-странице /appointments без авторизации перенаправляет на /login."""
    response = client.get("/appointments", follow_redirects=False)
    assert response.status_code == 307
    assert "/login" in response.headers.get("Location", "")


def test_api_invalid_booking_validation_422():
    """POST /api/appointments с неполным телом запроса возвращает 422."""
    token = create_token("konstantin_simonov")
    headers = {"Authorization": f"Bearer {token}"}

    # Передаем неполное тело (нет client_name, client_phone, slot_id)
    response = client.post("/api/appointments", json={"service_id": 1}, headers=headers)
    assert response.status_code == 422


class MockDB:
    async def fetchval(self, query, *args):
        return 100

    async def fetch(self, query, *args):
        if "sp_full_name" in query:  # страница журнала одним запросом (ДЗ 3)
            import datetime
            return [{
                "id": 1, "specialist_id": 1, "service_id": 1, "slot_id": 1,
                "client_name": "Пациент Тест", "client_phone": "+79991112233",
                "status": "active", "created_at": None, "cancelled_at": None,
                "sp_full_name": "Тестов Врач", "sp_specialization": "Терапевт",
                "srv_name": "Консультация", "srv_duration_minutes": 30, "srv_price": 1500.0,
                "sl_start_time": datetime.datetime.now(), "sl_end_time": datetime.datetime.now(),
            }]
        if "specialists" in query:
            return [{"id": 1, "full_name": "Тестов Врач", "specialization": "Терапевт"}]
        if "services" in query:
            return [{"id": 1, "name": "Консультация", "duration_minutes": 30, "price": 1500.0}]
        if "slots" in query:
            import datetime
            return [{"start_time": datetime.datetime.now(), "end_time": datetime.datetime.now()}]
        return [
            {
                "id": 1,
                "specialist_id": 1,
                "service_id": 1,
                "slot_id": 1,
                "client_name": "Пациент Тест",
                "client_phone": "+79991112233",
                "status": "active",
                "created_at": None,
                "cancelled_at": None
            }
        ]

    async def fetchrow(self, query, *args):
        if "appointments" in query:
            return {
                "id": args[0],
                "specialist_id": 1,
                "service_id": 1,
                "slot_id": 1,
                "client_name": "Пациент Тест",
                "client_phone": "+79991112233",
                "status": "active",
                "created_at": None,
                "cancelled_at": None
            }
        if "specialists" in query:
            return {"id": 1, "full_name": "Тестов Врач", "specialization": "Терапевт"}
        if "services" in query:
            return {"id": 1, "name": "Консультация", "duration_minutes": 30, "price": 1500.0}
        if "slots" in query:
            import datetime
            return {
                "id": 1,
                "start_time": datetime.datetime.now(),
                "end_time": datetime.datetime.now(),
                "is_available": True
            }
        return None


async def override_get_db():
    yield MockDB()


def test_appointments_list_contract_with_auth():
    """Проверка структуры ответа GET /api/appointments под авторизацией."""
    app.dependency_overrides[get_db] = override_get_db
    try:
        token = create_token("konstantin_simonov")
        headers = {"Authorization": f"Bearer {token}"}
        response = client.get("/api/appointments?page=1&size=20", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data
        assert "page" in data
        assert "size" in data
        assert data["page"] == 1
        assert data["size"] == 20
        assert isinstance(data["items"], list)
    finally:
        app.dependency_overrides.clear()


def test_appointment_detail_contract_with_auth():
    """Проверка структуры ответа карточки GET /api/appointments/{id}."""
    app.dependency_overrides[get_db] = override_get_db
    try:
        token = create_token("konstantin_simonov")
        headers = {"Authorization": f"Bearer {token}"}
        response = client.get("/api/appointments/1", headers=headers)
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == 1
        assert "client_name" in data
        assert "specialist" in data
        assert "service" in data
        assert "slot" in data
    finally:
        app.dependency_overrides.clear()
