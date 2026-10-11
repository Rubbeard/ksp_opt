"""Разложение времени операций по слоям: код приложения против СУБД (Вариант 3).

Инструмент на основе pg_stat_statements:
1. Прогревочный запрос к операции
2. Обнуление накопительной статистики: SELECT pg_stat_statements_reset()
3. Единственный контрольный измеряемый визит
4. Сбор статистики обращений к БД из pg_stat_statements
5. Расчёт: T_total (X-Response-Time-ms), T_db (сумма по запросам), T_app = T_total - T_db
"""
import argparse
import asyncio
import os
import sys
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar

import asyncpg

DSN = os.environ.get(
    "DATABASE_URL",
    "postgresql://konstantin_simonov:secret123@localhost:21003/konstantin_simonov"
)


def login(base_url: str, username: str, password: str) -> urllib.request.OpenerDirector:
    jar = CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    login_url = f"{base_url}/login"

    data = urllib.parse.urlencode({"username": username, "password": password, "next": "/appointments"}).encode()
    req = urllib.request.Request(login_url, data=data, method="POST")
    resp = opener.open(req)
    resp.read()
    return opener


async def run_decomposition(base_url: str, path: str, username: str, password: str, top: int):
    opener = login(base_url, username, password)

    # 1. Прогрев
    url = base_url + path
    with opener.open(url) as resp:
        resp.read()

    # 2. Подключение к БД и сброс статистики
    conn = await asyncpg.connect(DSN)
    try:
        await conn.execute("SELECT pg_stat_statements_reset();")

        # 3. Измеряемый визит
        with opener.open(url) as resp:
            resp.read()
            x_time = resp.headers.get("X-Response-Time-ms")
            total_ms = float(x_time) if x_time else 0.0

        # 4. Чтение статистики
        queries = await conn.fetch("""
            SELECT calls,
                   ROUND(total_exec_time::numeric, 2) AS total_ms,
                   LEFT(REGEXP_REPLACE(query, '\\s+', ' ', 'g'), 75) AS query_preview
            FROM pg_stat_statements
            WHERE query NOT LIKE '%pg_stat_statements%'
            ORDER BY total_exec_time DESC
            LIMIT $1;
        """, top)

        summary = await conn.fetchrow("""
            SELECT COALESCE(SUM(calls), 0) AS total_calls,
                   ROUND(COALESCE(SUM(total_exec_time), 0)::numeric, 2) AS total_db_ms
            FROM pg_stat_statements
            WHERE query NOT LIKE '%pg_stat_statements%';
        """)

        total_db_ms = float(summary["total_db_ms"])
        total_calls = int(summary["total_calls"])
        app_ms = max(0.0, total_ms - total_db_ms)

        print(f"\n=== Разложение времени: {path} ===")
        print(f"{'Вызовов':<10} {'Суммарно, мс':<15} {'Запрос':<60}")
        print("-" * 85)
        for q in queries:
            print(f"{q['calls']:<10} {q['total_ms']:<15} {q['query_preview']:<60}")
        print("-" * 85)
        print(f"Всего запросов к БД:   {total_calls:>8}")
        print(f"Время ответа целиком:  {total_ms:>8.1f} мс")
        print(f"В том числе в базе:    {total_db_ms:>8.1f} мс ({(total_db_ms/total_ms*100 if total_ms>0 else 0):.1f}%)")
        print(f"В коде приложения:     {app_ms:>8.1f} мс ({(app_ms/total_ms*100 if total_ms>0 else 0):.1f}%)")

        conclusion = "База данных" if total_db_ms > app_ms else "Код приложения"
        if total_calls > 15:
            conclusion += f" (N+1: {total_calls} запросов)"
        print(f"Основное узкое место:  {conclusion}\n")

        return {
            "path": path,
            "total_ms": total_ms,
            "db_ms": total_db_ms,
            "app_ms": app_ms,
            "calls": total_calls,
            "conclusion": conclusion
        }

    finally:
        await conn.close()


def main():
    parser = argparse.ArgumentParser(description="Разложение времени операции по слоям")
    parser.add_argument("--base", default="http://localhost:20003", help="Базовый адрес сервиса")
    parser.add_argument("--url", default="/summary", help="Путь измеряемой операции")
    parser.add_argument("--user", default="konstantin_simonov", help="Учётная запись")
    parser.add_argument("--password", default="secret123", help="Пароль")
    parser.add_argument("--top", type=int, default=10, help="Количество строк запросов")
    args = parser.parse_args()

    asyncio.run(run_decomposition(args.base, args.url, args.user, args.password, args.top))


if __name__ == "__main__":
    main()
