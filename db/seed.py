"""Скрипт воспроизводимого наполнения базы данных.

Вариант 3: «Запись на приём к специалисту»
Студент: Симонов К. В. (группа БИСТ-24-ПО-1)
Личный префикс: konstantin_simonov

Команды:
    python db/seed.py small    # малое наполнение: 10 спец., 10 услуг, 500 слотов, 300 записей
    python db/seed.py work     # рабочее наполнение: 200 спец., 30 услуг, 200 000 слотов, 60 000 записей
    python db/seed.py count    # вывод точного числа записей во всех таблицах
"""
import argparse
import asyncio
import datetime
import hashlib
import os
import random
import sys

import asyncpg

DSN = os.environ.get(
    "DATABASE_URL",
    "postgresql://konstantin_simonov:secret123@localhost:21003/konstantin_simonov"
)
SCHEMA = os.environ.get("DB_SCHEMA", "konstantin_simonov")

SPECIALIZATIONS = [
    "Терапевт", "Кардиолог", "Невролог", "Офтальмолог", "Хирург",
    "Дерматолог", "Стоматолог", "Эндокринолог", "Ортопед", "Педиатр",
    "Гастроэнтеролог", "Отоларинголог", "Уролог", "Аллерголог", "Психотерапевт"
]

FIRST_NAMES = [
    "Александр", "Дмитрий", "Максим", "Сергей", "Андрей", "Алексей", "Артём", "Илья", "Кирилл", "Михаил",
    "Анна", "Елена", "Ольга", "Татьяна", "Екатерина", "Наталья", "Мария", "Светлана", "Ирина", "Юлия"
]
LAST_NAMES = [
    "Иванов", "Смирнов", "Кузнецов", "Попов", "Васильев", "Петров", "Соколов", "Михайлов", "Новиков", "Фёдоров",
    "Морозов", "Волков", "Алексеев", "Лебедев", "Семёнов", "Егоров", "Павлов", "Козлов", "Степанов", "Николаев"
]

SERVICE_TEMPLATES = [
    ("Первичная консультация", 30, 2000.0),
    ("Повторный приём", 15, 1500.0),
    ("Расширенное обследование", 60, 4500.0),
    ("Профилактический осмотр", 30, 1800.0),
    ("Ультразвуковая диагностика", 45, 3200.0),
    ("Комплексная диагностика", 60, 5000.0),
    ("Забор анализов и экспресс-тест", 15, 1200.0),
    ("Консультация с назначением терапии", 45, 3500.0),
    ("Врачебный консилиум", 60, 6000.0),
    ("Срочный приём дежурного врача", 30, 2500.0),
]


def hash_pw(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()


async def get_connection():
    return await asyncpg.connect(
        DSN,
        server_settings={"search_path": f"{SCHEMA},public"}
    )


async def clear_database(conn):
    await conn.execute(f"""
        TRUNCATE TABLE appointments, slots, services, specialists, users RESTART IDENTITY CASCADE;
    """)


async def seed_users(conn):
    users = [
        ("konstantin_simonov", hash_pw("secret123"), "admin"),
        ("demo", hash_pw("demo"), "manager"),
        ("employee", hash_pw("employee"), "staff"),
    ]
    await conn.copy_records_to_table(
        "users",
        records=users,
        columns=["username", "password_hash", "role"]
    )


async def seed_data(size: str):
    random.seed(42)
    conn = await get_connection()
    try:
        await clear_database(conn)
        await seed_users(conn)

        if size == "small":
            num_specialists = 10
            num_services = 10
            num_slots = 500
            num_appointments = 300
        else:  # work
            num_specialists = 200
            num_services = 30
            num_slots = 200_000
            num_appointments = 60_000

        print(f"[{size.upper()}] Наполнение: специалистов={num_specialists}, услуг={num_services}, слотов={num_slots}, записей={num_appointments}")

        # 1. Специалисты
        specialists = []
        for i in range(num_specialists):
            fn = random.choice(FIRST_NAMES)
            ln = random.choice(LAST_NAMES)
            spec = random.choice(SPECIALIZATIONS)
            name = f"{ln} {fn} ({spec})"
            specialists.append((name, spec, True, datetime.datetime.now() - datetime.timedelta(days=random.randint(30, 365))))

        await conn.copy_records_to_table(
            "specialists",
            records=specialists,
            columns=["full_name", "specialization", "is_active", "created_at"]
        )

        # 2. Услуги
        services = []
        for i in range(num_services):
            tmpl = SERVICE_TEMPLATES[i % len(SERVICE_TEMPLATES)]
            name = f"{tmpl[0]} #{i+1}" if i >= len(SERVICE_TEMPLATES) else tmpl[0]
            dur = tmpl[1]
            price = tmpl[2] + (i * 100)
            desc = f"Медицинская услуга: {name}. Длительность {dur} минут."
            services.append((name, dur, price, desc))

        await conn.copy_records_to_table(
            "services",
            records=services,
            columns=["name", "duration_minutes", "price", "description"]
        )

        # 3. Слоты
        # Генерируем слоты для специалистов на период вперед и назад
        base_date = datetime.datetime(2026, 10, 1, 8, 0, 0)
        slots = []
        slots_per_spec = num_slots // num_specialists
        remainder_slots = num_slots % num_specialists

        slot_durations = [15, 30, 45, 60]

        for s_id in range(1, num_specialists + 1):
            count = slots_per_spec + (1 if s_id <= remainder_slots else 0)
            cur_time = base_date + datetime.timedelta(hours=(s_id % 7))
            for j in range(count):
                dur = random.choice(slot_durations)
                st = cur_time
                et = st + datetime.timedelta(minutes=dur)
                # По умолчанию все слоты считаем доступными, потом при создании записей скорректируем
                slots.append((s_id, st, et, True))
                # смещаемся к следующему слоту
                cur_time = et + datetime.timedelta(minutes=random.choice([0, 15, 30]))
                if cur_time.hour >= 20:
                    cur_time = cur_time.replace(hour=8, minute=0) + datetime.timedelta(days=1)

        await conn.copy_records_to_table(
            "slots",
            records=slots,
            columns=["specialist_id", "start_time", "end_time", "is_available"]
        )

        # 4. Записи (appointments)
        # Выбираем случайные слоты для бронирования (без наложения одного слота дважды)
        chosen_slot_ids = random.sample(range(1, num_slots + 1), num_appointments)
        
        # Получим для выбранных слотов specialist_id и start_time
        slot_map = await conn.fetch(f"SELECT id, specialist_id, start_time FROM slots WHERE id = ANY($1)", chosen_slot_ids)
        slot_dict = {r["id"]: (r["specialist_id"], r["start_time"]) for r in slot_map}

        appointments = []
        busy_slot_ids = []
        cancelled_count = int(num_appointments * 0.15) # ~15% отмен

        for idx, slot_id in enumerate(chosen_slot_ids):
            spec_id, slot_st = slot_dict[slot_id]
            srv_id = random.randint(1, num_services)
            cl_name = f"{random.choice(LAST_NAMES)} {random.choice(FIRST_NAMES)}"
            cl_phone = f"+7 (9{random.randint(10, 99)}) {random.randint(100, 999)}-{random.randint(10, 99)}-{random.randint(10, 99)}"
            
            created_at = slot_st - datetime.timedelta(days=random.randint(1, 14), hours=random.randint(1, 12))
            
            if idx < cancelled_count:
                status = "cancelled"
                cancelled_at = created_at + datetime.timedelta(hours=random.randint(1, 48))
                # Отмененная запись: слот остается свободным (is_available = True)
            else:
                status = "active" if slot_st > datetime.datetime(2026, 10, 10) else "completed"
                cancelled_at = None
                # Активная или завершенная запись: слот занят
                busy_slot_ids.append(slot_id)

            appointments.append((spec_id, srv_id, slot_id, cl_name, cl_phone, status, created_at, cancelled_at))

        await conn.copy_records_to_table(
            "appointments",
            records=appointments,
            columns=["specialist_id", "service_id", "slot_id", "client_name", "client_phone", "status", "created_at", "cancelled_at"]
        )

        # Обновляем статус слотов, которые заняты
        if busy_slot_ids:
            # Обновим пакетами
            batch_size = 10000
            for k in range(0, len(busy_slot_ids), batch_size):
                b_slice = busy_slot_ids[k:k+batch_size]
                await conn.execute(f"UPDATE slots SET is_available = FALSE WHERE id = ANY($1)", b_slice)

        print(f"[{size.upper()}] Наполнение завершено успешно.")
        await print_counts(conn)

    finally:
        await conn.close()


async def print_counts(conn=None):
    close_needed = False
    if conn is None:
        conn = await get_connection()
        close_needed = True
    try:
        tables = ["specialists", "services", "slots", "appointments", "users"]
        print(f"\n--- Количество записей в схеме {SCHEMA} ---")
        for tbl in tables:
            cnt = await conn.fetchval(f"SELECT COUNT(*) FROM {tbl};")
            print(f"{tbl:15}: {cnt:>10,}")
        print("-------------------------------------------\n")
    finally:
        if close_needed:
            await conn.close()


def main():
    parser = argparse.ArgumentParser(description="Наполнение БД (Вариант 3, Симонов К. В.)")
    parser.add_argument("mode", choices=["small", "work", "count"], help="Режим наполнения")
    args = parser.parse_args()

    if args.mode in ("small", "work"):
        asyncio.run(seed_data(args.mode))
    elif args.mode == "count":
        asyncio.run(print_counts())


if __name__ == "__main__":
    main()
