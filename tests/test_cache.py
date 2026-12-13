"""Проверки ДЗ 3 на работающем сервисе (база, Redis): кеш сетки слотов и сводка в SQL.

Запуск: docker compose exec api pytest -v
Тесты обращаются к сервису по http://localhost:8000 внутри контейнера приложения;
если сервис не отвечает, они пропускаются.
1. После записи на приём слот исчезает из сетки (в том числе из уже закешированной),
   после отмены — возвращается.
2. Сетка другой даты и другого специалиста хранится под своим ключом и не задевается.
3. Две одновременные попытки занять один слот: успешна ровно одна.
4. Сводка, посчитанная в SQL, совпадает с прежним подсчётом в Python.
"""
import asyncio
import os
import threading

import asyncpg
import httpx
import pytest

from app.config import settings

BASE = os.environ.get("TEST_BASE_URL", "http://localhost:8000")
DAY = "2026-11-20"        # дата вне диапазона нагрузочного теста (10–23 октября)
OTHER_DAY = "2026-11-21"
SERVICE = 2               # услуга 15 мин


def _token():
    try:
        r = httpx.post(f"{BASE}/api/login", json={"username": settings.auth_user, "password": settings.auth_pass},
                       timeout=5)
    except httpx.HTTPError:
        pytest.skip("сервис не запущен")
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def _grid(h, day, specialist_id=None):
    params = {"service_id": SERVICE, "date": day}
    if specialist_id:
        params["specialist_id"] = specialist_id
    r = httpx.get(f"{BASE}/slots/available", params=params, headers=h, timeout=10)
    assert r.status_code == 200
    return [s["slot_id"] for s in r.json()["available_slots"]]


def _book(h, slot_id, name):
    return httpx.post(f"{BASE}/api/appointments", headers=h, timeout=10, json={
        "service_id": SERVICE, "slot_id": slot_id,
        "client_name": f"konstantin_simonov {name}", "client_phone": "+7 (900) 000-00-00"})


def test_slot_disappears_after_booking_and_returns_after_cancel():
    h = _token()
    before = _grid(h, DAY)
    assert before, "на дату нет свободных слотов"
    assert _grid(h, DAY) == before          # второе чтение — из кеша, тот же ответ
    slot = before[0]

    r = _book(h, slot, "тест кеша")
    assert r.status_code == 201
    app_id = r.json()["id"]
    after_booking = _grid(h, DAY)
    assert slot not in after_booking

    r = httpx.post(f"{BASE}/api/appointments/{app_id}/cancel", headers=h, timeout=10)
    assert r.json()["status"] == "cancelled"
    assert slot in _grid(h, DAY)


def test_other_day_and_specialist_have_own_grid():
    h = _token()
    day1 = _grid(h, DAY)
    day2 = _grid(h, OTHER_DAY)
    assert day1 and day2 and set(day1).isdisjoint(day2)
    r = httpx.get(f"{BASE}/slots/available", params={"service_id": SERVICE, "date": DAY}, headers=h)
    spec = r.json()["available_slots"][0]["specialist_id"]
    only_spec = httpx.get(f"{BASE}/slots/available", headers=h,
                          params={"service_id": SERVICE, "date": DAY, "specialist_id": spec}).json()
    assert only_spec["available_slots"]
    assert all(s["specialist_id"] == spec for s in only_spec["available_slots"])


def test_two_concurrent_bookings_of_one_slot():
    h = _token()
    slot = _grid(h, DAY)[-1]
    codes, ids = [], []
    barrier = threading.Barrier(2)

    def worker(i):
        barrier.wait()
        r = _book(h, slot, f"гонка {i}")
        codes.append(r.status_code)
        if r.status_code == 201:
            ids.append(r.json()["id"])

    th = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
    [t.start() for t in th]
    [t.join() for t in th]
    assert sorted(codes) == [201, 409]
    assert slot not in _grid(h, DAY)
    for i in ids:
        httpx.post(f"{BASE}/api/appointments/{i}/cancel", headers=h)


async def _summary_old_way():
    """Подсчёт сводки так, как он был в ДЗ 1–2: выгрузка строк и циклы Python."""
    con = await asyncpg.connect(settings.database_url, server_settings={"search_path": settings.db_schema})
    try:
        apps = await con.fetch("SELECT id, specialist_id, status FROM appointments")
        slots = await con.fetch("SELECT id, specialist_id, is_available FROM slots")
        specs = await con.fetch("SELECT id, full_name, specialization FROM specialists LIMIT 20")
    finally:
        await con.close()
    cnt = {"active": 0, "completed": 0, "cancelled": 0}
    per_spec_apps, per_spec_slots = {}, {}
    for a in apps:
        cnt[a["status"]] = cnt.get(a["status"], 0) + 1
        if a["status"] in ("active", "completed"):
            per_spec_apps[a["specialist_id"]] = per_spec_apps.get(a["specialist_id"], 0) + 1
    busy = 0
    for s in slots:
        per_spec_slots[s["specialist_id"]] = per_spec_slots.get(s["specialist_id"], 0) + 1
        busy += not s["is_available"]
    stats = []
    for sp in specs:
        t, n = per_spec_slots.get(sp["id"], 0), per_spec_apps.get(sp["id"], 0)
        stats.append({"id": sp["id"], "full_name": sp["full_name"], "specialization": sp["specialization"],
                      "total_slots": t, "appointments": n, "utilization": round(n / t * 100, 1) if t else 0.0})
    return {
        "total_appointments": len(apps), "active_appointments": cnt["active"],
        "completed_appointments": cnt["completed"], "cancelled_appointments": cnt["cancelled"],
        "cancellation_rate_percent": round(cnt["cancelled"] / len(apps) * 100, 2) if apps else 0.0,
        "total_slots": len(slots), "busy_slots": busy,
        "overall_utilization_percent": round(busy / len(slots) * 100, 2) if slots else 0.0,
        "specialists_count": len(specs), "specialist_stats": stats[:10],
    }


def test_summary_in_sql_matches_old_python_count():
    h = _token()
    new = httpx.get(f"{BASE}/api/summary", headers=h, timeout=30).json()
    old = asyncio.run(_summary_old_way())
    assert new == old
