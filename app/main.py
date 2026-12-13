import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles

from . import cache as slots_cache
from .config import settings
from .db import close_db_pool, init_db_pool
from .routes import router

BASE_DIR = Path(__file__).parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Старт приложения: инициализация пула соединений
    await init_db_pool()
    yield
    # Завершение работы: закрытие пула
    await close_db_pool()


app = FastAPI(
    title="Сервис записи на приём к специалисту",
    description="Учебный сервис курсовой работы по дисциплине «Оптимизация клиент-серверных приложений» (Вариант 3)",
    version="1.0.0",
    lifespan=lifespan
)

# Монтирование статических файлов
static_dir = BASE_DIR / "static"
static_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start_time = time.perf_counter()
    response = await call_next(request)
    process_time_ms = (time.perf_counter() - start_time) * 1000
    response.headers["X-Response-Time-ms"] = f"{process_time_ms:.2f}"
    return response


@app.get("/healthz")
async def healthz():
    return {
        "status": "ok",
        "variant": 3,
        "prefix": settings.db_schema,
        "student": "Симонов К. В.",
        "group": "БИСТ-24-ПО-1"
    }


@app.get("/healthz/cache")
async def healthz_cache():
    """ДЗ 3: счётчики кеша сетки слотов в этом процессе (попадания, промахи, сбросы)."""
    return slots_cache.stats


app.include_router(router)
