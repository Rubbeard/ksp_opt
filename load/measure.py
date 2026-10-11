"""Замерщик времени отклика сервиса (Вариант 3, Симонов К. В.).

Методика:
- Подключение под учётной записью konstantin_simonov
- 1 прогревочный запрос перед серией (отбрасывается)
- Не менее 20 повторов в серии
- Расчёт медианы (p50), 95-го процентиля (p95) и максимума
"""
import argparse
import json
import math
import os
import statistics
import sys
import time
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar

OPERATIONS = [
    ("Список записей", "/appointments"),
    ("Список с фильтром", "/appointments?status=active"),
    ("Карточка записи", "/appointments/1"),
    ("Поиск слотов услуги", "/slots/available?service_id=1"),
    ("Сводка показателей", "/summary"),
]


def login(base_url: str, username: str, password: str) -> urllib.request.OpenerDirector:
    jar = CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    login_url = f"{base_url}/login"

    data = urllib.parse.urlencode({"username": username, "password": password, "next": "/appointments"}).encode()
    req = urllib.request.Request(login_url, data=data, method="POST")
    try:
        resp = opener.open(req)
        resp.read()
    except Exception as e:
        print(f"Ошибка входа: {e}", file=sys.stderr)
        raise

    return opener


def measure_endpoint(opener: urllib.request.OpenerDirector, url: str, repeats: int):
    # 1. Прогревочный запрос (отбрасывается)
    try:
        t0 = time.perf_counter()
        with opener.open(url) as resp:
            resp.read()
            server_ms = resp.headers.get("X-Response-Time-ms")
            t_warm = float(server_ms) if server_ms else (time.perf_counter() - t0) * 1000
    except Exception as e:
        print(f"Ошибка прогрева {url}: {e}", file=sys.stderr)
        return None

    # 2. Серия повторов
    timings = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        with opener.open(url) as resp:
            resp.read()
            server_ms = resp.headers.get("X-Response-Time-ms")
            spent = float(server_ms) if server_ms else (time.perf_counter() - t0) * 1000
            timings.append(spent)

    timings.sort()
    p50 = statistics.median(timings)
    # p95: для 20 элементов 19-й элемент по возрастанию
    rank_95 = min(len(timings) - 1, math.ceil(0.95 * len(timings)) - 1)
    p95 = timings[rank_95]
    p_max = max(timings)

    return {
        "p50": round(p50, 1),
        "p95": round(p95, 1),
        "max": round(p_max, 1),
        "samples": [round(x, 1) for x in timings]
    }


def main():
    parser = argparse.ArgumentParser(description="Замер времени отклика операций")
    parser.add_argument("--base", default="http://localhost:20003", help="Базовый адрес сервиса")
    parser.add_argument("--user", default="konstantin_simonov", help="Учётная запись")
    parser.add_argument("--password", default="secret123", help="Пароль")
    parser.add_argument("--repeats", type=int, default=20, help="Количество повторов в серии")
    parser.add_argument("--output", help="Файл для сохранения JSON-результатов")
    args = parser.parse_args()

    print(f"=== Замер времени отклика (повторов: {args.repeats}, стенд: {args.base}) ===")
    opener = login(args.base, args.user, args.password)

    results = {}
    print(f"\n{'Операция':<25} {'p50, мс':>10} {'p95, мс':>10} {'макс, мс':>10}")
    print("-" * 60)

    for name, path in OPERATIONS:
        url = args.base + path
        res = measure_endpoint(opener, url, args.repeats)
        if res:
            results[name] = {
                "path": path,
                "p50": res["p50"],
                "p95": res["p95"],
                "max": res["max"]
            }
            print(f"{name:<25} {res['p50']:>10.1f} {res['p95']:>10.1f} {res['max']:>10.1f}")
        else:
            print(f"{name:<25} {'ОШИБКА':>10}")

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        print(f"\nРезультаты сохранены в {args.output}")


if __name__ == "__main__":
    main()
