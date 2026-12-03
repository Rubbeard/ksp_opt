import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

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

    query += f" ORDER BY id DESC LIMIT {size} OFFSET {offset}"
    records = await db.fetch(query, *params)

    # Прямолинейный подход: N+1 запросов за деталями специалистов и услуг для отображения в списке
    items = []
    for r in records:
        spec = await db.fetchrow("SELECT full_name, specialization FROM specialists WHERE id = $1", r["specialist_id"])
        srv = await db.fetchrow("SELECT name, duration_minutes, price FROM services WHERE id = $1", r["service_id"])
        slot = await db.fetchrow("SELECT start_time, end_time FROM slots WHERE id = $1", r["slot_id"])
        items.append({
            "id": r["id"],
            "client_name": r["client_name"],
            "client_phone": r["client_phone"],
            "status": r["status"],
            "created_at": r["created_at"],
            "specialist_name": spec["full_name"] if spec else "—",
            "specialist_spec": spec["specialization"] if spec else "—",
            "service_name": srv["name"] if srv else "—",
            "service_price": srv["price"] if srv else 0,
            "slot_start": slot["start_time"] if slot else None,
            "slot_end": slot["end_time"] if slot else None,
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
    query += f" ORDER BY id DESC LIMIT {size} OFFSET {offset}"
    records = await db.fetch(query, *params)

    items = []
    for r in records:
        spec = await db.fetchrow("SELECT full_name, specialization FROM specialists WHERE id = $1", r["specialist_id"])
        srv = await db.fetchrow("SELECT name, duration_minutes, price FROM services WHERE id = $1", r["service_id"])
        slot = await db.fetchrow("SELECT start_time, end_time FROM slots WHERE id = $1", r["slot_id"])
        items.append({
            "id": r["id"],
            "client_name": r["client_name"],
            "client_phone": r["client_phone"],
            "status": r["status"],
            "created_at": r["created_at"].isoformat() if r["created_at"] else None,
            "specialist": dict(spec) if spec else None,
            "service": dict(srv) if srv else None,
            "slot": {
                "start_time": slot["start_time"].isoformat() if slot and slot["start_time"] else None,
                "end_time": slot["end_time"].isoformat() if slot and slot["end_time"] else None,
            } if slot else None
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
        await db.execute(
            "UPDATE slots SET is_available = TRUE WHERE id = $1",
            row["slot_id"]
        )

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
    await db.execute(
        "UPDATE slots SET is_available = TRUE WHERE id = $1",
        row["slot_id"]
    )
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
    """Прямолинейный расчет сводки: выгружает данные в память Python для расчета.

    В полном соответствии с заданием ДЗ 1 (без агрегатных индексов и без оптимизации),
    на рабочем объеме данных перебор сотен тысяч строк наглядно демонстрирует узкое место
    в коде приложения.
    """
    # 1. Загружаем все записи для подсчёта статусов и отмен
    all_appointments = await db.fetch("SELECT id, specialist_id, status FROM appointments")
    total_appointments = len(all_appointments)
    cancelled_count = 0
    active_count = 0
    completed_count = 0
    spec_app_counts = {}

    for app in all_appointments:
        st = app["status"]
        if st == "cancelled":
            cancelled_count += 1
        elif st == "active":
            active_count += 1
            sid = app["specialist_id"]
            spec_app_counts[sid] = spec_app_counts.get(sid, 0) + 1
        elif st == "completed":
            completed_count += 1
            sid = app["specialist_id"]
            spec_app_counts[sid] = spec_app_counts.get(sid, 0) + 1

    cancellation_rate = round((cancelled_count / total_appointments * 100), 2) if total_appointments > 0 else 0.0

    # 2. Загружаем специалистов и слоты для расчета загрузки
    all_slots = await db.fetch("SELECT id, specialist_id, is_available FROM slots")
    total_slots = len(all_slots)
    busy_slots = 0
    spec_slot_counts = {}

    for slot in all_slots:
        sid = slot["specialist_id"]
        spec_slot_counts[sid] = spec_slot_counts.get(sid, 0) + 1
        if not slot["is_available"]:
            busy_slots += 1

    overall_utilization = round((busy_slots / total_slots * 100), 2) if total_slots > 0 else 0.0

    # Считаем загрузку топ-10 специалистов
    specialists = await db.fetch("SELECT id, full_name, specialization FROM specialists LIMIT 20")
    specialist_stats = []
    for sp in specialists:
        s_id = sp["id"]
        total_s_slots = spec_slot_counts.get(s_id, 0)
        apps = spec_app_counts.get(s_id, 0)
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
    user: str = Depends(require_auth_page),
    db=Depends(get_db)
):
    services = await db.fetch("SELECT * FROM services ORDER BY id")
    available_slots = []
    selected_service = None

    if service_id:
        selected_service = await db.fetchrow("SELECT * FROM services WHERE id = $1", service_id)
        if selected_service:
            dur = selected_service["duration_minutes"]
            # Запрос свободных слотов подходящей длительности
            # Без индексов по времени и статусу — Seq Scan по всей таблице слотов
            raw_slots = await db.fetch("""
                SELECT s.id, s.specialist_id, s.start_time, s.end_time,
                       EXTRACT(EPOCH FROM (s.end_time - s.start_time))/60 as duration_min,
                       sp.full_name as specialist_name, sp.specialization
                FROM slots s
                JOIN specialists sp ON sp.id = s.specialist_id
                WHERE s.is_available = TRUE
                ORDER BY s.start_time ASC
                LIMIT 50
            """)
            for slot in raw_slots:
                if slot["duration_min"] >= dur:
                    available_slots.append(slot)

    return templates.TemplateResponse(request, "book.html", {
        "services": services,
        "selected_service": selected_service,
        "available_slots": available_slots,
        "user": user
    })


@router.get("/slots/available")
@router.get("/api/slots/available")
async def api_available_slots(
    service_id: int = Query(...),
    date: Optional[str] = Query(None),
    user: str = Depends(require_auth_api),
    db=Depends(get_db)
):
    service = await db.fetchrow("SELECT * FROM services WHERE id = $1", service_id)
    if not service:
        raise HTTPException(status_code=404, detail="Услуга не найдена")

    duration = service["duration_minutes"]

    # Прямолинейный отбор: Seq Scan по слотам
    query = """
        SELECT s.id, s.specialist_id, s.start_time, s.end_time,
               EXTRACT(EPOCH FROM (s.end_time - s.start_time))/60 as duration_min,
               sp.full_name as specialist_name, sp.specialization
        FROM slots s
        JOIN specialists sp ON sp.id = s.specialist_id
        WHERE s.is_available = TRUE
    """
    params = []
    if date:
        try:
            from datetime import datetime as dt_cls
            params.append(dt_cls.strptime(date, "%Y-%m-%d").date())
            query += f" AND DATE(s.start_time) = ${len(params)}"
        except Exception:
            pass

    query += " ORDER BY s.start_time ASC LIMIT 100"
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

    return {
        "service": {
            "id": service["id"],
            "name": service["name"],
            "duration_minutes": duration,
            "price": float(service["price"])
        },
        "available_slots": suitable
    }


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

    return app_id
