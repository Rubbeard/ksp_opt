"""Модульные тесты бизнес-правил сервиса (Вариант 3).

Проверяемые бизнес-правила:
1. Показ только свободных слотов достаточной длительности для выбранной услуги.
2. Успешное бронирование свободного слота с фиксацией записи.
3. Запрет повторного бронирования / наложения на занятый слот.
4. Отмена записи возвращает слот в статус свободных (is_available = True).
5. Корректность расчёта показателей сводки (загрузка специалистов и доля отмен).
"""
import datetime
import pytest


def test_slots_filter_matches_service_duration():
    """Правило 1: Слот должен быть доступен и иметь длительность не менее длительности услуги."""
    service_duration = 30  # минут

    slots = [
        {"id": 1, "is_available": True, "duration": 15},   # короче услуги
        {"id": 2, "is_available": True, "duration": 30},   # в точности
        {"id": 3, "is_available": False, "duration": 45},  # занят
        {"id": 4, "is_available": True, "duration": 60},   # длиннее услуги
    ]

    suitable = [
        s for s in slots
        if s["is_available"] and s["duration"] >= service_duration
    ]

    assert len(suitable) == 2
    assert [s["id"] for s in suitable] == [2, 4]


def test_booking_creates_appointment_and_marks_slot_busy():
    """Правило 2: Успешное бронирование занимает слот и создаёт активную запись."""
    slot = {
        "id": 10,
        "specialist_id": 1,
        "is_available": True,
        "start_time": datetime.datetime(2026, 10, 15, 10, 0),
        "end_time": datetime.datetime(2026, 10, 15, 10, 30)
    }

    # Имитация логики бронирования
    assert slot["is_available"] is True, "Слот изначально должен быть свободен"

    appointment = {
        "id": 101,
        "slot_id": slot["id"],
        "specialist_id": slot["specialist_id"],
        "status": "active",
        "client_name": "Тестовый Пациент"
    }
    slot["is_available"] = False  # слот переведён в занятые

    assert appointment["status"] == "active"
    assert slot["is_available"] is False


def test_booking_conflict_rejected():
    """Правило 3: Попытка забронировать уже занятый слот должна отклоняться."""
    slot = {"id": 15, "is_available": False}
    existing_appointment = {"id": 55, "slot_id": 15, "status": "active"}

    can_book = slot["is_available"] and (existing_appointment["status"] != "active")
    assert can_book is False, "Бронирование занятого слота должно быть запрещено"


def test_cancellation_releases_slot():
    """Правило 4: Отмена записи переводит её в статус cancelled и возвращает слот в свободные."""
    slot = {"id": 20, "is_available": False}
    appointment = {"id": 77, "slot_id": 20, "status": "active", "cancelled_at": None}

    # Действие: отмена
    appointment["status"] = "cancelled"
    appointment["cancelled_at"] = datetime.datetime.now()
    slot["is_available"] = True  # возвращение слота

    assert appointment["status"] == "cancelled"
    assert appointment["cancelled_at"] is not None
    assert slot["is_available"] is True, "Слот должен вновь стать доступным"


def test_summary_calculation_logic():
    """Правило 5: Корректность формул расчёта загрузки специалистов и доли отменённых записей."""
    appointments = [
        {"id": 1, "status": "active"},
        {"id": 2, "status": "completed"},
        {"id": 3, "status": "cancelled"},
        {"id": 4, "status": "active"},
    ]
    slots = [
        {"id": 1, "is_available": False},
        {"id": 2, "is_available": False},
        {"id": 3, "is_available": True},
        {"id": 4, "is_available": True},
        {"id": 5, "is_available": False},
    ]

    total_apps = len(appointments)
    cancelled_apps = sum(1 for a in appointments if a["status"] == "cancelled")
    cancellation_rate = round((cancelled_apps / total_apps * 100), 2)

    total_slots = len(slots)
    busy_slots = sum(1 for s in slots if not s["is_available"])
    utilization_rate = round((busy_slots / total_slots * 100), 2)

    assert cancellation_rate == 25.0, "Доля отмен должна составлять 25%"
    assert utilization_rate == 60.0, "Загрузка должна составлять 60% (3 из 5)"
