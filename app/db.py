import asyncpg
from typing import Optional
from .config import settings

pool: Optional[asyncpg.Pool] = None


async def init_db_pool():
    global pool
    pool = await asyncpg.create_pool(
        dsn=settings.database_url,
        min_size=2,
        max_size=20,
        server_settings={"search_path": f"{settings.db_schema},public"}
    )
    return pool


async def close_db_pool():
    global pool
    if pool:
        await pool.close()


async def get_db():
    global pool
    if not pool:
        await init_db_pool()
    async with pool.acquire() as connection:
        yield connection
