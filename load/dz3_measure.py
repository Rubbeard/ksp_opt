"""Замер одного вызова операции для ДЗ 3 (вариант 3, konstantin_simonov).

Запуск с хоста при поднятом стенде:
    python load/dz3_measure.py call --url /api/summary --tag before   # журнал SQL, число запросов, время, контрольная сумма
    python load/dz3_measure.py explain                                 # EXPLAIN (ANALYZE, BUFFERS) запросов сводки
    python load/dz3_measure.py slots --mode nocache|empty|warm         # чтение расписания одной даты в трёх режимах

Запросы к сервису идут из контейнера приложения (curl к localhost:8000), как у k6, без проброса портов Windows.
Число SQL-запросов за вызов — по pg_stat_statements (сброс перед вызовом), текст и длительность каждого
запроса — по журналу PostgreSQL (log_min_duration_statement = 0 на время вызова).
"""
import argparse
import hashlib
import json
import statistics
import subprocess
import time

APP, DB, CACHE = "konstantin_simonov_app", "konstantin_simonov_db", "konstantin_simonov_cache"
PSQL = ["docker", "exec", DB, "psql", "-U", "konstantin_simonov", "-d", "konstantin_simonov"]
SLOTS_URL = "/slots/available?service_id=2&date=2026-10-15"


def sh(cmd, timeout=300):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def psql(sql, flags=("-At",)):
    return sh(PSQL + list(flags) + ["-c", sql]).stdout.strip()


def token():
    out = sh(["docker", "exec", APP, "curl", "-s", "-X", "POST", "http://localhost:8000/api/login",
              "-H", "Content-Type: application/json",
              "-d", '{"username":"konstantin_simonov","password":"secret123"}']).stdout
    return json.loads(out)["token"]


def call(url, tok, body_file="/tmp/dz3_body"):
    """Один запрос; возвращает (код, время до последнего байта мс, sha256 тела, размер тела)."""
    out = sh(["docker", "exec", APP, "sh", "-c",
              f"curl -s -o {body_file} -w '%{{http_code}} %{{time_total}}\\n' "
              f"-H 'Authorization: Bearer {tok}' 'http://localhost:8000{url}' && sha256sum {body_file} "
              f"&& wc -c < {body_file}"]).stdout.split()
    return int(out[0]), float(out[1]) * 1000, out[2], int(out[4])


SERVICE_SQL = ("pg_stat_statements", "ALTER SYSTEM", "pg_reload_conf", "pg_advisory_unlock_all",
               "RESET ALL", "CLOSE ALL", "UNLISTEN")  # служебное: замер и сброс соединения при возврате в пул asyncpg


def sql_count():
    """Число запросов к данным за вызов (без служебных операторов пула и самого замера)."""
    cond = " AND ".join(f"query NOT ILIKE '%{s}%'" for s in SERVICE_SQL)
    return int(psql("SELECT coalesce(sum(calls),0) FROM pg_stat_statements WHERE " + cond +
                    " AND dbid = (SELECT oid FROM pg_database WHERE datname = current_database())") or 0)


def cmd_call(a):
    tok = token()
    call(a.url, tok)                                     # прогрев
    times = [call(a.url, tok)[1] for _ in range(a.repeats)]
    # один вызов под журналом SQL
    psql("ALTER SYSTEM SET log_min_duration_statement = 0")
    psql("SELECT pg_reload_conf()")
    time.sleep(0.5)
    psql("SELECT pg_stat_statements_reset()")
    since = sh(["docker", "exec", DB, "date", "-u", "+%Y-%m-%dT%H:%M:%SZ"]).stdout.strip()
    code, ms, sha, size = call(a.url, tok)
    n_sql = sql_count()
    time.sleep(0.5)
    psql("ALTER SYSTEM RESET log_min_duration_statement")
    psql("SELECT pg_reload_conf()")
    log = sh(["docker", "logs", "--since", since, DB])
    lines = [ln for ln in (log.stdout + log.stderr).splitlines()
             if "duration:" in ln and "pg_stat" not in ln and "pg_reload_conf" not in ln and "ALTER SYSTEM" not in ln]
    top = psql("SELECT calls, rows, round(total_exec_time::numeric,2), regexp_replace(query, '\\s+', ' ', 'g') "
               "FROM pg_stat_statements WHERE query NOT ILIKE '%pg_stat_statements%' ORDER BY total_exec_time DESC",
               flags=("-At", "-F", " | "))
    res = {"url": a.url, "code": code, "bytes": size, "sha256": sha, "sql_calls": n_sql,
           "logged_call_ms": round(ms, 1), "repeats": a.repeats,
           "med_ms": round(statistics.median(times), 1),
           "p95_ms": round(sorted(times)[int(0.95 * len(times)) - 1], 1), "max_ms": round(max(times), 1)}
    print("== журнал SQL PostgreSQL за один вызов", a.url)
    print("\n".join(lines))
    print("== pg_stat_statements за тот же вызов (calls | rows | total ms | query)")
    print(top)
    print("== итог")
    print(json.dumps(res, ensure_ascii=False, indent=1))


EXPLAINS = {
    "before_appointments": "SELECT id, specialist_id, status FROM appointments",
    "before_slots": "SELECT id, specialist_id, is_available FROM slots",
    "after_totals": """SELECT a.*, s.* FROM (SELECT count(*) AS total_appointments,
        count(*) FILTER (WHERE status = 'active') AS active_count,
        count(*) FILTER (WHERE status = 'completed') AS completed_count,
        count(*) FILTER (WHERE status = 'cancelled') AS cancelled_count FROM appointments) a
        CROSS JOIN (SELECT count(*) AS total_slots, count(*) FILTER (WHERE NOT is_available) AS busy_slots
        FROM slots) s""",
    "after_specialists": """SELECT sp.id, sp.full_name, sp.specialization,
        (SELECT count(*) FROM slots s WHERE s.specialist_id = sp.id) AS total_slots,
        (SELECT count(*) FROM appointments a WHERE a.specialist_id = sp.id AND a.status IN ('active', 'completed')) AS apps
        FROM (SELECT id, full_name, specialization FROM specialists LIMIT 20) sp""",
    "slots_grid": """SELECT s.id, s.specialist_id, s.start_time, s.end_time,
        EXTRACT(EPOCH FROM (s.end_time - s.start_time))/60 as duration_min, sp.full_name as specialist_name,
        sp.specialization FROM slots s JOIN specialists sp ON sp.id = s.specialist_id
        WHERE s.is_available = TRUE AND DATE(s.start_time) = '2026-10-15' ORDER BY s.start_time ASC, s.id ASC LIMIT 100""",
}


def cmd_explain(a):
    for name in a.which.split(","):
        print(f"== {name}")
        print(psql("SET search_path TO konstantin_simonov; EXPLAIN (ANALYZE, BUFFERS) " + EXPLAINS[name],
                   flags=("-q",)))


def cmd_slots(a):
    """Режимы: nocache — сервис запущен с SLOTS_CACHE=0; empty — кеш очищается перед каждым чтением;
    warm — кеш заполнен первым чтением, замеряются повторные."""
    tok = token()
    SLOTS_URL = a.url
    call(SLOTS_URL, tok)
    times, sqls, shas = [], [], set()
    for _ in range(a.repeats):
        if a.mode == "empty":
            sh(["docker", "exec", CACHE, "redis-cli", "FLUSHALL"])
        psql("SELECT pg_stat_statements_reset()")
        code, ms, sha, size = call(SLOTS_URL, tok)
        sqls.append(sql_count())
        times.append(ms)
        shas.add(sha)
    st = json.loads(sh(["docker", "exec", APP, "curl", "-s", "http://localhost:8000/healthz/cache"]).stdout or "{}")
    print(json.dumps({"mode": a.mode, "url": SLOTS_URL, "repeats": a.repeats, "code": code, "bytes": size,
                      "med_ms": round(statistics.median(times), 1),
                      "p95_ms": round(sorted(times)[int(0.95 * len(times)) - 1], 1),
                      "min_ms": round(min(times), 1), "max_ms": round(max(times), 1),
                      "sql_per_call": sorted(set(sqls)), "distinct_bodies": len(shas), "sha256": sorted(shas),
                      "cache_counters": st}, ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("call"); c.add_argument("--url", required=True); c.add_argument("--repeats", type=int, default=20)
    c.add_argument("--tag", default="")
    e = sub.add_parser("explain"); e.add_argument("--which", default="before_appointments,before_slots")
    s = sub.add_parser("slots"); s.add_argument("--mode", choices=["nocache", "empty", "warm"], required=True)
    s.add_argument("--repeats", type=int, default=20)
    s.add_argument("--url", default=SLOTS_URL)
    a = ap.parse_args()
    {"call": cmd_call, "explain": cmd_explain, "slots": cmd_slots}[a.cmd](a)


if __name__ == "__main__":
    main()
