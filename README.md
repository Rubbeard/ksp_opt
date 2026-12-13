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

---

## Нагрузочное испытание (ДЗ 2)

Тест на k6 — [`load/k6_dz2.js`](load/k6_dz2.js). Модель нагрузки открытая (`constant-arrival-rate`), частота задаётся в запросах в секунду. Сценарии:

| `SCENARIO` | Что делает |
| :--- | :--- |
| `mixed` | смешанный профиль: операции по весам профиля нагрузки (таблица `PROFILE` в тесте) |
| `heavy` | только самая тяжёлая операция по замерам ДЗ 1 — `GET /summary` |
| `race` | вспомогательная проверка: `RATE` пользователей одновременно записываются на один слот |

Порог записан в тесте (`thresholds`): p95 < 500 мс и доля ошибок < 1 %. Вход (`POST /api/login`) выполняется один раз в `setup()` и в результаты не попадает. Отказы по правилам варианта (409 — слот занят, 400 — слот короче нормы услуги) — ожидаемые ответы, а не ошибки.

Перед испытанием база наполняется заново:
```bash
docker compose exec api python db/seed.py work
```

Одна ступень (частота `RATE`, длительность `DURATION`):
```bash
docker run --rm --network container:konstantin_simonov_app -v "${PWD}/load:/scripts" \
  -e SCENARIO=mixed -e RATE=8 -e DURATION=30s -e BASE_URL=http://localhost:8000 \
  grafana/k6:0.55.0 run /scripts/k6_dz2.js
```

Ступенчатое испытание целиком (перед каждой ступенью — наполнение базы и ожидание простоя процессора; раз в секунду снимаются процессор и память контейнеров и соединения из `pg_stat_activity`; результаты — в `load/results/<tag>/`):
```bash
python load/dz2_run.py --scenario mixed --rates 2,4,8,16,32,64,128 --tag mixed
python load/dz2_run.py --scenario heavy --rates 1,2,4,8 --tag heavy --all --pyspy-rate 4
```

Профиль под нагрузкой снимается py-spy в контейнере приложения (`--pyspy-rate`), разбор и флеймграф:
```bash
python load/flame.py load/results/heavy/profile_4.txt --png figures_dz2/flame.png
```

Параметры опыта с настройкой (по умолчанию — исходные значения): `UVICORN_WORKERS` (число рабочих процессов, 1) и `DB_POOL_MAX` (размер пула соединений, 20):
```bash
UVICORN_WORKERS=4 docker compose up -d api
```
---

## Оптимизация (ДЗ 3)

Что изменено по сравнению с версией ДЗ 2:

| Где | Что сделано |
| :--- | :--- |
| `compute_summary` (`GET /summary`, `GET /api/summary`) | подсчёт перенесён в PostgreSQL: `count(*) FILTER (...)` и подзапросы по специалистам вместо выгрузки 60 000 записей и 200 000 слотов в приложение |
| журнал записей (`GET /appointments`, `GET /api/appointments`) | специалист, услуга и слот берутся одним запросом с `LEFT JOIN` вместо трёх запросов на каждую строку |
| поиск слотов (`GET /slots/available`, страница `/book`) | сетка свободных слотов кешируется в Redis (`app/cache.py`), сбрасывается после записи на приём и отмены |

Ключ кеша: `konstantin_simonov:slots:d=<дата>:v=<версия>:svc=<услуга>:spec=<специалист|all>`, срок жизни `CACHE_TTL` (300 с).
После успешной записи или отмены увеличивается версия даты слота (и версия `all`), старые ключи даты удаляются.

| Переменная | Назначение | По умолчанию |
| :--- | :--- | :--- |
| `SLOTS_CACHE` | `1` — кеш включён, `0` — сервис читает сетку из базы, как в ДЗ 2 | `1` |
| `CACHE_TTL` | срок жизни сетки в кеше, с | `300` |
| `PORT_CACHE` | внешний порт Redis | `22003` |
| `PORT_CACHE_UI` | просмотр кеша в браузере (redis-commander) | `23003` |

Счётчики кеша процесса (попадания, промахи, сбросы): `GET /healthz/cache`.

Проверки (кеш, одновременная запись, совпадение сводки с прежним подсчётом) — `tests/test_cache.py`, запускаются вместе с остальными:
```bash
docker compose exec api pytest -v
```

Замер одного вызова (журнал SQL, число запросов, время, контрольная сумма ответа) и чтения расписания в трёх режимах:
```bash
python load/dz3_measure.py call --url /api/summary
python load/dz3_measure.py explain --which before_appointments,after_totals
SLOTS_CACHE=0 docker compose up -d api && python load/dz3_measure.py slots --mode nocache
python load/dz3_measure.py slots --mode empty
python load/dz3_measure.py slots --mode warm
```

Повторное испытание — те же сценарии и ступени, что в ДЗ 2 (перед ступенью база наполняется заново и кеш очищается):
```bash
python load/dz2_run.py --scenario mixed --rates 2,4,8,16,32,64,128,256 --tag dz3_after_mixed
python load/dz2_run.py --scenario heavy --rates 1,2,4,8,16,32,64 --all --tag dz3_after_heavy
```
