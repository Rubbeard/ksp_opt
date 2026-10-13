# Сервис записи на приём к специалисту

Сервис предназначен для автоматизации расписания врачей-специалистов, поиска доступных временных слотов и бронирования приёма пациентов без наложений. Учебный сервис курсовой работы по дисциплине «Оптимизация клиент-серверных приложений» (Вариант 3).

**Студент:** Симонов Константин Владиславович  
**Группа:** БИСТ-24-ПО-1  
**Личный префикс:** `konstantin_simonov`  
**Преподаватель:** Жердев А. А., к.т.н., доцент  

---

## Требования

- среда выполнения Python 3.11+;
- PostgreSQL 16 (с расширением `pg_stat_statements`);
- Docker и Docker Compose.

---

## Установка и запуск

```bash
git clone <адрес репозитория>
cd <каталог проекта>
cp .env.example .env              # создать файл настроек окружения
docker compose up -d              # запустить контейнеры базы данных и сервиса
docker compose exec api python db/seed.py small   # малое наполнение (отладочное)
# docker compose exec api python db/seed.py work  # рабочее наполнение (от 60 тыс. записей)
```

---

## Переменные окружения

| Переменная | Назначение | Пример значения |
| :--- | :--- | :--- |
| `APP_PORT` | внешний порт веб-интерфейса сервиса | `20003` |
| `PORT_DB` | внешний порт СУБД PostgreSQL | `21003` |
| `DB_NAME` | имя базы данных | `konstantin_simonov` |
| `DB_USER` | пользователь базы данных | `konstantin_simonov` |
| `DB_PASSWORD` | пароль к базе данных | `changeme` |
| `DB_SCHEMA` | схема варианта | `konstantin_simonov` |
| `DATABASE_URL` | строка подключения к базе данных | `postgresql://konstantin_simonov:changeme@localhost:21003/konstantin_simonov` |
| `SECRET_KEY` | секретный ключ для сессионных cookie | `changeme` |
| `AUTH_USER` | логин учётной записи для замеров | `konstantin_simonov` |
| `AUTH_PASS` | пароль учётной записи для замеров | `changeme` |

---

## Проверка работоспособности

Интерфейс открывается в браузере по адресу `http://localhost:20003` (или `http://localhost:8000` внутри контейнера).  
Учётные записи для входа:
- Основная (для снятия замеров): `konstantin_simonov` / `changeme` (соответствует значению `AUTH_PASS` в `.env`)
- Демо-доступ: `demo` / `demo`

На главной странице открывается журнал записей на приём с фильтрацией и пагинацией.  
Проверка статуса сервиса доступна по адресу `http://localhost:20003/healthz`.

---

## Модульные тесты

Запуск полного набора модульных тестов бизнес-правил варианта и операций контракта выполняется одной командой:

```bash
docker compose exec api pytest -v
```

Итоговая строка прогона:
```
======================== 10 passed in 2.18s =========================
```

---

## Программный интерфейс (Контракт API)

| Метод и путь | Параметры | Ответ | Ошибки |
| :--- | :--- | :--- | :--- |
| `GET /appointments` | `page`, `size`, `status`, `specialist_id` | HTML-журнал записей с фильтром и пагинацией | `307` |
| `GET /api/appointments` | `page`, `size`, `status`, `specialist_id` | `{"items": [...], "total": N, "page": P, "size": S}` | `401` |
| `GET /appointments/{id}` | `id` (в пути) | HTML-карточка записи со связанными сущностями | `307, 404` |
| `GET /api/appointments/{id}` | `id` (в пути) | JSON-карточка записи (врач, услуга, слот, статус) | `401, 404` |
| `POST /appointments/{id}/cancel` | `id` (в пути) | 303 Redirect на карточку записи (слот освобождён) | `307, 404` |
| `POST /api/appointments/{id}/cancel` | `id` (в пути) | `{"status": "cancelled", "cancelled_at": "..."}` | `401, 404` |
| `GET /slots/available` | `service_id`, `date` | `{"service": {...}, "available_slots": [...]}` | `401, 404` |
| `POST /appointments` | `service_id`, `slot_id`, `client_name`, `client_phone` | 303 Redirect на созданную карточку записи | `400, 404, 409` |
| `POST /api/appointments` | `service_id`, `slot_id`, `client_name`, `client_phone` | `{"id": N, "status": "active", "message": "..."}` | `400, 404, 409, 422` |
| `GET /summary` | — | HTML-экран сводки (загрузка врачей, доля отмен) | `307` |
| `GET /api/summary` | — | JSON-метрики сводки по всем накопленным данным | `401` |

---

## Снятие замеров производительности

Снятие времени ответа по сериям (прогрев + 20 повторов, p50, p95, максимум):
```bash
# На малом объёме:
docker compose exec api python load/measure.py --repeats 20 --output results_small.json

# На рабочем объёме:
docker compose exec api python load/measure.py --repeats 20 --output results_work.json
```

Разложение времени операции по слоям (СУБД через `pg_stat_statements` против кода приложения):
```bash
docker compose exec api python load/sloi.py --url /summary
docker compose exec api python load/sloi.py --url "/slots/available?service_id=1"
docker compose exec api python load/sloi.py --url /appointments
```
