import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from . import cache as slots_cache
from .auth import COOKIE_NAME, create_token, hash_pw, require_auth_api, require_auth_page
from .config import settings
from .db import get_db

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


# --- Авторизация ---

@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, next: str = "/appointments"):
    return templates.TemplateResponse(request, "login.html", {"next": next, "error": None})


@router.post("/login")
async def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    next: str = Form("/appointments"),
    db=Depends(get_db)
):
    user_row = await db.fetchrow(
        "SELECT id, username, password_hash FROM users WHERE username = $1",
        username
    )
    if not user_row or user_row["password_hash"] != hash_pw(password):
        return templates.TemplateResponse(
            request,
            "login.html",
            {"next": next, "error": "Неверное имя пользователя или пароль"},
            status_code=400
        )

    token = create_token(username)
    response = RedirectResponse(url=next or "/appointments", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(key=COOKIE_NAME, value=token, httponly=True, max_age=86400)
    return response


@router.get("/logout")
async def logout():
    response = RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(COOKIE_NAME)
    return response


@router.post("/api/login")
async def api_login(data: dict, db=Depends(get_db)):
    username = data.get("username", "")
    password = data.get("password", "")
    user_row = await db.fetchrow(
        "SELECT id, username, password_hash FROM users WHERE username = $1",
        username
    )
    if not user_row or user_row["password_hash"] != hash_pw(password):
        raise HTTPException(status_code=401, detail="Неверные учетные данные")
    token = create_token(username)
    return {"token": token, "username": username}


# --- Главная страница ---

@router.get("/")
async def root_redirect():
    return RedirectResponse(url="/appointments", status_code=status.HTTP_302_FOUND)


# --- ЭКРАН 1: Список записей с фильтром и постраничным выводом ---

def _journal_query(conditions, size: int, offset: int) -> str:
    """Страница журнала вместе со специалистом, услугой и слотом — один запрос."""
    where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    return f"""
        SELECT a.*, sp.full_name AS sp_full_name, sp.specialization AS sp_specialization,
               srv.name AS srv_name, srv.duration_minutes AS srv_duration_minutes, srv.price AS srv_price,
               sl.start_time AS sl_start_time, sl.end_time AS sl_end_time
        FROM (SELECT * FROM appointments{where} ORDER BY id DESC LIMIT {int(size)} OFFSET {int(offset)}) a
        LEFT JOIN specialists sp ON sp.id = a.specialist_id
        LEFT JOIN services srv ON srv.id = a.service_id
        LEFT JOIN slots sl ON sl.id = a.slot_id
        ORDER BY a.id DESC
    """


@router.get("/appointments", response_class=HTMLResponse)
async def appointments_page(
    request: Request,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    status_filter: Optional[str] = Query(None, alias="status"),
    specialist_id: Optional[int] = Query(None),
    user: str = Depends(require_auth_page),
    db=Depends(get_db)
):
    offset = (page - 1) * size

    # Постраничный запрос
    query = "SELECT * FROM appointments"
    count_query = "SELECT COUNT(*) FROM appointments"
    conditions = []
    params = []

    if status_filter:
        params.append(status_filter)
        conditions.append(f"status = ${len(params)}")
    if specialist_id:
        params.append(specialist_id)
        conditions.append(f"specialist_id = ${len(params)}")

    if conditions:
        clause = " WHERE " + " AND ".join(conditions)
        query += clause
        count_query += clause

    total = await db.fetchval(count_query, *params)

    # ДЗ 3: специалист, услуга и слот берутся тем же запросом (раньше — 3 запроса на каждую строку)
    records = await db.fetch(_journal_query(conditions, size, offset), *params)
    items = []
    for r in records:
        items.append({
            "id": r["id"],
            "client_name": r["client_name"],
            "client_phone": r["client_phone"],
            "status": r["status"],
            "created_at": r["created_at"],
            "specialist_name": r["sp_full_name"] if r["sp_full_name"] is not None else "—",
            "specialist_spec": r["sp_specialization"] if r["sp_full_name"] is not None else "—",
            "service_name": r["srv_name"] if r["srv_name"] is not None else "—",
            "service_price": r["srv_price"] if r["srv_name"] is not None else 0,
            "slot_start": r["sl_start_time"],
            "slot_end": r["sl_end_time"],
        })

    specialists = await db.fetch("SELECT id, full_name FROM specialists ORDER BY full_name LIMIT 100")

    total_pages = (total + size - 1) // size if total > 0 else 1

    return templates.TemplateResponse(request, "appointments_list.html", {
        "items": items,
        "total": total,
        "page": page,
        "size": size,
        "total_pages": total_pages,
        "status_filter": status_filter or "",
        "specialist_id": specialist_id or "",
        "specialists": specialists,
        "user": user
    })


@router.get("/api/appointments")
async def api_appointments_list(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    status: Optional[str] = Query(None),
    specialist_id: Optional[int] = Query(None),
    user: str = Depends(require_auth_api),
    db=Depends(get_db)
):
    offset = (page - 1) * size
    query = "SELECT * FROM appointments"
    count_query = "SELECT COUNT(*) FROM appointments"
    conditions = []
    params = []

    if status:
        params.append(status)
        conditions.append(f"status = ${len(params)}")
    if specialist_id:
        params.append(specialist_id)
        conditions.append(f"specialist_id = ${len(params)}")

    if conditions:
        clause = " WHERE " + " AND ".join(conditions)
        query += clause
        count_query += clause

    total = await db.fetchval(count_query, *params)
    records = await db.fetch(_journal_query(conditions, size, offset), *params)

    items = []
    for r in records:
        items.append({
            "id": r["id"],
            "client_name": r["client_name"],
            "client_phone": r["client_phone"],
            "status": r["status"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "specialist": {"full_name": r["sp_full_name"], "specialization": r["sp_specialization"]}
                          if r["sp_full_name"] is not None else None,
            "service": {"name": r["srv_name"], "duration_minutes": r["srv_duration_minutes"], "price": r["srv_price"]}
                       if r["srv_name"] is not None else None,
            "slot": {
                "start_time": r["sl_start_time"].isoformat() if r["sl_start_time"] else None,
                "end_time": r["sl_end_time"].isoformat() if r["sl_end_time"] else None,
            } if r["sl_start_time"] is not None else None
        })

    return {
        "items": items,
        "total": total,
        "page": page,
        "size": size
    }


# --- ЭКРАН 2: Карточка записи со связанными сущностями и отменой ---

@router.get("/appointments/{appointment_id}", response_class=HTMLResponse)
async def appointment_detail_page(
    request: Request,
    appointment_id: int,
    user: str = Depends(require_auth_page),
    db=Depends(get_db)
):
    row = await db.fetchrow("SELECT * FROM appointments WHERE id = $1", appointment_id)
    if not row:
        raise HTTPException(status_code=404, detail="Запись не найдена")

    spec = await db.fetchrow("SELECT * FROM specialists WHERE id = $1", row["specialist_id"])
    srv = await db.fetchrow("SELECT * FROM services WHERE id = $1", row["service_id"])
    slot = await db.fetchrow("SELECT * FROM slots WHERE id = $1", row["slot_id"])

    return templates.TemplateResponse(request, "appointment_detail.html", {
        "appointment": row,
        "specialist": spec,
        "service": srv,
        "slot": slot,
        "user": user
    })


@router.get("/api/appointments/{appointment_id}")
async def api_appointment_detail(
    appointment_id: int,
    user: str = Depends(require_auth_api),
    db=Depends(get_db)
):
    row = await db.fetchrow("SELECT * FROM appointments WHERE id = $1", appointment_id)
    if not row:
        raise HTTPException(status_code=404, detail="Запись не найдена")

    spec = await db.fetchrow("SELECT * FROM specialists WHERE id = $1", row["specialist_id"])
    srv = await db.fetchrow("SELECT * FROM services WHERE id = $1", row["service_id"])
    slot = await db.fetchrow("SELECT * FROM slots WHERE id = $1", row["slot_id"])

    return {
        "id": row["id"],
        "client_name": row["client_name"],
        "client_phone": row["client_phone"],
        "status": row["status"],
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "cancelled_at": row["cancelled_at"].isoformat() if row["cancelled_at"] else None,
        "specialist": dict(spec) if spec else None,
        "service": dict(srv) if srv else None,
        "slot": {
            "id": slot["id"],
            "start_time": slot["start_time"].isoformat(),
            "end_time": slot["end_time"].isoformat(),
            "is_available": slot["is_available"]
        } if slot else None
    }


@router.post("/appointments/{appointment_id}/cancel")
async def cancel_appointment_action(
    appointment_id: int,
    user: str = Depends(require_auth_page),
    db=Depends(get_db)
):
    row = await db.fetchrow("SELECT * FROM appointments WHERE id = $1", appointment_id)
    if not row:
        raise HTTPException(status_code=404, detail="Запись не найдена")

    if row["status"] != "cancelled":
        now = datetime.datetime.now()
        # 1. Отменяем запись
        await db.execute(
            "UPDATE appointments SET status = 'cancelled', cancelled_at = $1 WHERE id = $2",
            now, appointment_id
        )
        # 2. Возвращаем слот в свободные (is_available = True)
        start = await db.fetchval(
            "UPDATE slots SET is_available = TRUE WHERE id = $1 RETURNING start_time",
            row["slot_id"]
        )
        # 3. Сетка свободных слотов этой даты изменилась — сбрасываем её в кеше
        if start:
            await slots_cache.invalidate(start.date().isoformat())

    return RedirectResponse(url=f"/appointments/{appointment_id}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/api/appointments/{appointment_id}/cancel")
async def api_cancel_appointment(
    appointment_id: int,
    user: str = Depends(require_auth_api),
    db=Depends(get_db)
):
    row = await db.fetchrow("SELECT * FROM appointments WHERE id = $1", appointment_id)
    if not row:
        raise HTTPException(status_code=404, detail="Запись не найдена")

    if row["status"] == "cancelled":
        return {"status": "already_cancelled", "id": appointment_id}

    now = datetime.datetime.now()
    await db.execute(
        "UPDATE appointments SET status = 'cancelled', cancelled_at = $1 WHERE id = $2",
        now, appointment_id
    )
    start = await db.fetchval(
        "UPDATE slots SET is_available = TRUE WHERE id = $1 RETURNING start_time",
        row["slot_id"]
    )
    if start:
        await slots_cache.invalidate(start.date().isoformat())
    return {
        "status": "cancelled",
        "id": appointment_id,
        "cancelled_at": now.isoformat()
    }


# --- ЭКРАН 3: Сводка с итоговыми показателями (Dashboard) ---

@router.get("/summary", response_class=HTMLResponse)
async def summary_page(
    request: Request,
    user: str = Depends(require_auth_page),
    db=Depends(get_db)
):
    summary_data = await compute_summary(db)
    return templates.TemplateResponse(request, "summary.html", {
        "summary": summary_data,
        "user": user
    })


@router.get("/api/summary")
async def api_summary(
    user: str = Depends(require_auth_api),
    db=Depends(get_db)
):
    return await compute_summary(db)


async def compute_summary(db) -> dict:
    """Сводка считается в PostgreSQL (ДЗ 3).

    Было (ДЗ 1–2): выгрузка всех 60 000 записей и 200 000 слотов в приложение и подсчёт
    в циклах Python — 75 % процессора приложения уходило на создание объектов Record.
    Стало: два агрегирующих запроса, в приложение приходит 1 строка итогов и 20 строк
    по специалистам.
    """
    # 1. Итоги по записям и слотам — одна строка
    t = await db.fetchrow("""
        SELECT a.*, s.*
        FROM (SELECT count(*)                                       AS total_appointments,
                     count(*) FILTER (WHERE status = 'active')      AS active_count,
                     count(*) FILTER (WHERE status = 'completed')   AS completed_count,
                     count(*) FILTER (WHERE status = 'cancelled')   AS cancelled_count
              FROM appointments) a
        CROSS JOIN
             (SELECT count(*)                                       AS total_slots,
                     count(*) FILTER (WHERE NOT is_available)       AS busy_slots
              FROM slots) s
    """)
    total_appointments = t["total_appointments"]
    cancelled_count = t["cancelled_count"]
    active_count = t["active_count"]
    completed_count = t["completed_count"]
    total_slots = t["total_slots"]
    busy_slots = t["busy_slots"]

    cancellation_rate = round((cancelled_count / total_appointments * 100), 2) if total_appointments > 0 else 0.0
    overall_utilization = round((busy_slots / total_slots * 100), 2) if total_slots > 0 else 0.0

    # 2. Загрузка первых 20 специалистов: слоты и записи (active + completed) считаются в базе
    specialists = await db.fetch("""
        SELECT sp.id, sp.full_name, sp.specialization,
               (SELECT count(*) FROM slots s WHERE s.specialist_id = sp.id) AS total_slots,
               (SELECT count(*) FROM appointments a
                 WHERE a.specialist_id = sp.id AND a.status IN ('active', 'completed')) AS apps
        FROM (SELECT id, full_name, specialization FROM specialists LIMIT 20) sp
    """)
    specialist_stats = []
    for sp in specialists:
        s_id = sp["id"]
        total_s_slots = sp["total_slots"]
        apps = sp["apps"]
        util = round((apps / total_s_slots * 100), 1) if total_s_slots > 0 else 0.0
        specialist_stats.append({
            "id": s_id,
            "full_name": sp["full_name"],
            "specialization": sp["specialization"],
            "total_slots": total_s_slots,
            "appointments": apps,
            "utilization": util
        })

    return {
        "total_appointments": total_appointments,
        "active_appointments": active_count,
        "completed_appointments": completed_count,
        "cancelled_appointments": cancelled_count,
        "cancellation_rate_percent": cancellation_rate,
        "total_slots": total_slots,
        "busy_slots": busy_slots,
        "overall_utilization_percent": overall_utilization,
        "specialists_count": len(specialists),
        "specialist_stats": specialist_stats[:10]
    }


# --- ЭКРАН И API: Бронирование слота и просмотр доступных слотов ---

@router.get("/book", response_class=HTMLResponse)
async def booking_page(
    request: Request,
    service_id: Optional[int] = Query(None),
    date: Optional[str] = Query(None),
    specialist_id: Optional[int] = Query(None),
    user: str = Depends(require_auth_page),
    db=Depends(get_db)
):
    services = await db.fetch("SELECT * FROM services ORDER BY id")
    specialists = await db.fetch("SELECT id, full_name FROM specialists ORDER BY full_name LIMIT 100")
    available_slots = []
    selected_service = None

    if service_id:
        grid = await available_slots_grid(db, service_id, date, specialist_id)
        if grid:
            selected_service = grid["service"]
            for s in grid["available_slots"]:
                available_slots.append({
                    **s,
                    "id": s["slot_id"],
                    "start_time": datetime.datetime.fromisoformat(s["start_time"]),
                    "end_time": datetime.datetime.fromisoformat(s["end_time"]),
                })

    return templates.TemplateResponse(request, "book.html", {
        "services": services,
        "specialists": specialists,
        "selected_service": selected_service,
        "selected_date": date or "",
        "selected_specialist": specialist_id or "",
        "available_slots": available_slots,
        "user": user
    })


def _parse_day(date: Optional[str]):
    """Дата поиска; неверная дата игнорируется, как отсутствующая (поведение ДЗ 2)."""
    if not date:
        return None
    try:
        return datetime.datetime.strptime(date, "%Y-%m-%d").date()
    except ValueError:
        return None


async def available_slots_grid(db, service_id: int, date: Optional[str], specialist_id: Optional[int]):
    """Сетка свободных слотов услуги на дату (и, если задан, у одного специалиста).

    ДЗ 3: сначала смотрим кеш Redis (app/cache.py); при промахе считаем сетку в базе,
    как раньше, и кладём готовый ответ в кеш. None — услуга не найдена.
    """
    day = _parse_day(date)
    cached, key = await slots_cache.get(day.isoformat() if day else "all", service_id, specialist_id)
    if cached is not None:
        return cached

    service = await db.fetchrow("SELECT * FROM services WHERE id = $1", service_id)
    if not service:
        return None

    duration = service["duration_minutes"]

    # Отбор свободных слотов (тот же запрос, что в ДЗ 1–2)
    query = """
        SELECT s.id, s.specialist_id, s.start_time, s.end_time,
               EXTRACT(EPOCH FROM (s.end_time - s.start_time))/60 as duration_min,
               sp.full_name as specialist_name, sp.specialization
        FROM slots s
        JOIN specialists sp ON sp.id = s.specialist_id
        WHERE s.is_available = TRUE
    """
    params = []
    if day:
        params.append(day)
        query += f" AND DATE(s.start_time) = ${len(params)}"
    if specialist_id:
        params.append(specialist_id)
        query += f" AND s.specialist_id = ${len(params)}"

    # s.id — второй ключ сортировки: у многих слотов одинаковое время начала, и без него граница
    # LIMIT 100 попадала внутрь группы равных — набор слотов менялся от вызова к вызову (замечание к ДЗ 3)
    query += " ORDER BY s.start_time ASC, s.id ASC LIMIT 100"
    records = await db.fetch(query, *params)

    # Фильтрация по длительности в Python
    suitable = []
    for r in records:
        if r["duration_min"] >= duration:
            suitable.append({
                "slot_id": r["id"],
                "specialist_id": r["specialist_id"],
                "specialist_name": r["specialist_name"],
                "specialization": r["specialization"],
                "start_time": r["start_time"].isoformat(),
                "end_time": r["end_time"].isoformat(),
                "duration_min": int(r["duration_min"])
            })

    grid = {
        "service": {
            "id": service["id"],
            "name": service["name"],
            "duration_minutes": duration,
            "price": float(service["price"])
        },
        "available_slots": suitable
    }
    await slots_cache.put(key, grid)
    return grid


@router.get("/slots/available")
@router.get("/api/slots/available")
async def api_available_slots(
    service_id: int = Query(...),
    date: Optional[str] = Query(None),
    specialist_id: Optional[int] = Query(None),
    user: str = Depends(require_auth_api),
    db=Depends(get_db)
):
    grid = await available_slots_grid(db, service_id, date, specialist_id)
    if grid is None:
        raise HTTPException(status_code=404, detail="Услуга не найдена")
    return grid


@router.post("/appointments")
async def create_appointment_action(
    service_id: int = Form(...),
    slot_id: int = Form(...),
    client_name: str = Form(...),
    client_phone: str = Form(...),
    user: str = Depends(require_auth_page),
    db=Depends(get_db)
):
    app_id = await book_slot_internal(db, service_id, slot_id, client_name, client_phone)
    return RedirectResponse(url=f"/appointments/{app_id}", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/api/appointments", status_code=201)
async def api_create_appointment(
    data: dict,
    user: str = Depends(require_auth_api),
    db=Depends(get_db)
):
    service_id = data.get("service_id")
    slot_id = data.get("slot_id")
    client_name = data.get("client_name")
    client_phone = data.get("client_phone")

    if not all([service_id, slot_id, client_name, client_phone]):
        raise HTTPException(status_code=422, detail="Все поля обязательны для заполнения")

    app_id = await book_slot_internal(db, service_id, slot_id, client_name, client_phone)
    return {
        "id": app_id,
        "status": "active",
        "message": "Запись успешно оформлена"
    }


async def book_slot_internal(db, service_id: int, slot_id: int, client_name: str, client_phone: str) -> int:
    # 1. Проверяем существование услуги
    service = await db.fetchrow("SELECT * FROM services WHERE id = $1", service_id)
    if not service:
        raise HTTPException(status_code=404, detail="Услуга не найдена")

    # Проверка и занятие слота выполняются в одной транзакции под блокировкой строки слота:
    # без неё два одновременных запроса читали is_available = TRUE и оба создавали запись (ДЗ 2).
    async with db.transaction():
        # 2. Проверяем слот (строка блокируется до конца транзакции)
        slot = await db.fetchrow("SELECT * FROM slots WHERE id = $1 FOR UPDATE", slot_id)
        if not slot:
            raise HTTPException(status_code=404, detail="Слот не найден")

        if not slot["is_available"]:
            raise HTTPException(status_code=409, detail="Слот уже занят или недоступен для бронирования")

        # 3. Проверяем длительность
        dur_min = (slot["end_time"] - slot["start_time"]).total_seconds() / 60
        if dur_min < service["duration_minutes"]:
            raise HTTPException(status_code=400, detail="Длительность слота меньше необходимой для услуги")

        # 4. Проверяем наложение (нет ли активных записей на этот слот или время)
        conflict = await db.fetchrow(
            "SELECT id FROM appointments WHERE slot_id = $1 AND status = 'active'",
            slot_id
        )
        if conflict:
            raise HTTPException(status_code=409, detail="На данный слот уже существует активная запись")

        # 5. Создаем запись
        now = datetime.datetime.now()
        app_id = await db.fetchval("""
            INSERT INTO appointments (specialist_id, service_id, slot_id, client_name, client_phone, status, created_at)
            VALUES ($1, $2, $3, $4, $5, 'active', $6)
            RETURNING id
        """, slot["specialist_id"], service_id, slot_id, client_name, client_phone, now)

        # 6. Занимаем слот
        await db.execute("UPDATE slots SET is_available = FALSE WHERE id = $1", slot_id)

    # 7. Транзакция зафиксирована: сетка свободных слотов этой даты в кеше устарела.
    #    Сброс после фиксации, иначе параллельное чтение успеет закешировать старую сетку.
    await slots_cache.invalidate(slot["start_time"].date().isoformat())
    return app_id
