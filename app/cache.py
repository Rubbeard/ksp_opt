"""Кеш сетки свободных слотов в Redis (ДЗ 3, вариант 3).

Ключ сетки: konstantin_simonov:slots:d=<дата>:v=<версия>:svc=<услуга>:spec=<специалист|all>
  - d    — дата начала слотов (YYYY-MM-DD) или all, если дата не задана;
  - v    — номер версии сетки этой даты (счётчик konstantin_simonov:slots:ver:<дата>);
  - svc  — услуга (от неё зависит отбор по длительности);
  - spec — специалист или all.
Значение — готовый JSON-ответ /slots/available, срок жизни CACHE_TTL секунд.

Запись в кеш — при первом чтении (промах). После успешной записи на приём или отмены
счётчик версии даты слота (и версии all) увеличивается: прежние ключи этой даты больше
не читаются и удаляются, следующее чтение строит сетку заново из базы.
Версия, а не только удаление, нужна из-за гонки: чтение, начатое до записи на приём,
может положить в кеш старую сетку уже после удаления; с версией она попадёт под
устаревший ключ, который никто не читает.

Если Redis недоступен, сервис работает без кеша (чтение из базы).
"""
import json
import logging
import os

import redis.asyncio as aioredis

log = logging.getLogger("slots_cache")

PREFIX = "konstantin_simonov:slots"
ENABLED = os.environ.get("SLOTS_CACHE", "1") == "1"
TTL = int(os.environ.get("CACHE_TTL", "300"))
REDIS_URL = os.environ.get("REDIS_URL", "redis://cache:6379/0")

_client = None
# счётчики процесса: чтения сетки из кеша, промахи и сбросы (GET /healthz/cache)
stats = {"enabled": ENABLED, "hits": 0, "misses": 0, "invalidations": 0, "errors": 0}


def client():
    global _client
    if _client is None:
        _client = aioredis.from_url(REDIS_URL, decode_responses=True,
                                    socket_connect_timeout=0.5, socket_timeout=0.5)
    return _client


def _ver_key(day: str) -> str:
    return f"{PREFIX}:ver:{day}"


def _key(day: str, ver: int, service_id: int, specialist_id) -> str:
    return f"{PREFIX}:d={day}:v={ver}:svc={service_id}:spec={specialist_id or 'all'}"


async def get(day: str, service_id: int, specialist_id):
    """Возвращает (значение или None, ключ). Ключ нужен, чтобы записать результат при промахе."""
    if not ENABLED:
        return None, None
    try:
        r = client()
        ver = int(await r.get(_ver_key(day)) or 0)
        key = _key(day, ver, service_id, specialist_id)
        raw = await r.get(key)
        stats["hits" if raw is not None else "misses"] += 1
        return (json.loads(raw) if raw is not None else None), key
    except Exception as e:  # кеш не должен ломать поиск слотов
        stats["errors"] += 1
        log.warning("cache get: %s", e)
        return None, None


async def put(key, value: dict):
    if not ENABLED or key is None:
        return
    try:
        await client().set(key, json.dumps(value, ensure_ascii=False), ex=TTL)
    except Exception as e:
        log.warning("cache put: %s", e)


async def invalidate(day: str):
    """Сетка даты day изменилась (запись или отмена): новая версия для day и для all."""
    if not ENABLED:
        return
    stats["invalidations"] += 1
    try:
        r = client()
        for d in (day, "all"):
            await r.incr(_ver_key(d))
            old = [k async for k in r.scan_iter(match=f"{PREFIX}:d={d}:v=*", count=500)]
            if old:
                await r.unlink(*old)
    except Exception as e:
        log.warning("cache invalidate: %s", e)
