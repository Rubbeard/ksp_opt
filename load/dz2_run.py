"""Ступенчатое испытание k6 с рядом потребления ресурсов (ДЗ 2, вариант 3, konstantin_simonov).

Запуск с хоста (сервис поднят `docker compose up -d`):
    python load/dz2_run.py --scenario mixed --rates 2,4,8,16,32,64 --tag mixed
    python load/dz2_run.py --scenario heavy --rates 1,2,4,8 --tag heavy --all

Для каждой ступени:
  1. база наполняется заново (db/seed.py work) и выполняется VACUUM ANALYZE;
  2. ожидается возврат загрузки процессора приложения и базы к простою;
  3. обнуляется pg_stat_statements, запускается k6 (load/k6_dz2.js) с RATE и DURATION;
  4. раз в секунду снимаются: процессор и память контейнеров (cgroup, % от одного ядра,
     как в docker stats), соединения с базой — все и выполняющие запрос (pg_stat_activity);
  5. сохраняются итоги k6, топ запросов pg_stat_statements, проверка двойных записей на слот
     и ошибки из журнала сервиса.
Без --all испытание останавливается на первой ступени, не выдержавшей порог.
"""
import argparse
import csv
import datetime as dt
import json
import subprocess
import threading
import time
from pathlib import Path

APP = "konstantin_simonov_app"
DB = "konstantin_simonov_db"
CACHE = "konstantin_simonov_cache"  # ДЗ 3
NET = f"container:{APP}"  # k6 в сетевом пространстве контейнера приложения
K6_IMAGE = "grafana/k6:0.55.0"
PSQL = ["docker", "exec", DB, "psql", "-U", "konstantin_simonov", "-d", "konstantin_simonov", "-At", "-F", "|"]
LOAD_DIR = Path(__file__).resolve().parent


def sh(cmd, timeout=600):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)


def psql(sql):
    return sh(PSQL + ["-c", sql]).stdout.strip()


def cg(container):
    out = sh(["docker", "exec", container, "sh", "-c",
              "head -1 /sys/fs/cgroup/cpu.stat; cat /sys/fs/cgroup/memory.current"]).stdout.split()
    return int(out[1]), int(out[2])  # usage_usec, bytes


def vm_cpu():
    """Занятое время всех процессоров виртуальной машины Docker (из /proc/stat, он общий для контейнеров), с."""
    f = sh(["docker", "exec", DB, "head", "-1", "/proc/stat"]).stdout.split()[1:]
    v = [int(x) for x in f]
    return (sum(v) - v[3] - v[4]) / 100.0  # всё, кроме idle и iowait; USER_HZ = 100


class Monitor(threading.Thread):
    def __init__(self, path):
        super().__init__(daemon=True)
        self.path, self.stop_ev, self.label, self.last = path, threading.Event(), "idle", None
        self.rows = []

    def run(self):
        prev = None
        with open(self.path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["t", "label", "app_cpu", "db_cpu", "app_mem_mb", "db_mem_mb", "conn_all", "conn_active",
                        "cache_cpu", "vm_cpu"])
            has_cache = cache_running()
            while not self.stop_ev.is_set():
                t0 = time.time()
                try:
                    a_u, a_m = cg(APP)
                    d_u, d_m = cg(DB)
                    c_u = cg(CACHE)[0] if has_cache else 0
                    v_s = vm_cpu()
                    conn = psql("SELECT count(*), count(*) FILTER (WHERE state='active') FROM pg_stat_activity "
                                "WHERE datname=current_database() AND backend_type='client backend' "
                                "AND pid<>pg_backend_pid()").split("|")
                    now = time.time()
                    if prev:
                        dtw = now - prev[0]
                        row = [round(now, 2), self.label,
                               round((a_u - prev[1]) / 1e6 / dtw * 100, 1), round((d_u - prev[2]) / 1e6 / dtw * 100, 1),
                               round(a_m / 2**20, 1), round(d_m / 2**20, 1), int(conn[0]), int(conn[1]),
                               round((c_u - prev[3]) / 1e6 / dtw * 100, 1), round((v_s - prev[4]) / dtw * 100, 1)]
                        w.writerow(row); f.flush()
                        self.last = row
                        self.rows.append(row)
                    prev = (now, a_u, d_u, c_u, v_s)
                except Exception as e:  # пропуск снимка не должен останавливать испытание
                    print("monitor:", e)
                time.sleep(max(0.0, 1.0 - (time.time() - t0)))


def ensure_pyspy():
    """py-spy ставится в контейнер приложения из колеса в load/wheels (или из PyPI)."""
    if sh(["docker", "exec", APP, "py-spy", "--version"]).returncode == 0:
        return
    wheels = sorted((LOAD_DIR / "wheels").glob("py_spy-*.whl"))
    if wheels:
        sh(["docker", "cp", str(wheels[-1]), f"{APP}:/tmp/{wheels[-1].name}"])
        sh(["docker", "exec", APP, "pip", "install", "--no-index", f"/tmp/{wheels[-1].name}"])
    else:
        sh(["docker", "exec", APP, "pip", "install", "py-spy"])


def cache_running():
    return sh(["docker", "inspect", "-f", "{{.State.Running}}", CACHE]).stdout.strip() == "true"


def reseed():
    r = sh(["docker", "exec", APP, "python", "db/seed.py", "work"], timeout=900)
    if r.returncode != 0:
        raise RuntimeError(r.stderr)
    psql("VACUUM ANALYZE")
    # ДЗ 3: состояние кеша восстанавливается вместе с данными — пустой кеш перед ступенью
    if cache_running():
        sh(["docker", "exec", CACHE, "redis-cli", "FLUSHALL"])
        sh(["docker", "exec", CACHE, "redis-cli", "CONFIG", "RESETSTAT"])


def cache_stats():
    """Счётчики кеша сетки слотов в процессе приложения (GET /healthz/cache); None — нет кеша."""
    r = sh(["docker", "exec", APP, "curl", "-s", "http://localhost:8000/healthz/cache"])
    try:
        st = json.loads(r.stdout)
    except ValueError:
        return None
    if "hits" not in st:  # версия без кеша (ДЗ 2): маршрута нет
        return None
    if cache_running():
        st["keys"] = int(sh(["docker", "exec", CACHE, "redis-cli", "DBSIZE"]).stdout.strip() or 0)
    return st


def wait_idle(mon, app_limit=5.0, db_limit=15.0, need=3, timeout=180):
    ok, t_end = 0, time.time() + timeout
    while time.time() < t_end:
        time.sleep(1.05)
        if mon.last and mon.last[2] < app_limit and mon.last[3] < db_limit:
            ok += 1
            if ok >= need:
                return True
        else:
            ok = 0
    return False


def run_k6(scenario, rate, duration, out_rel):
    cmd = ["docker", "run", "--rm", "--network", NET, "-v", f"{LOAD_DIR}:/scripts",
           "-e", f"SCENARIO={scenario}", "-e", f"RATE={rate}", "-e", f"DURATION={duration}",
           "-e", "BASE_URL=http://localhost:8000", "-e", f"OUT=/scripts/{out_rel}", K6_IMAGE, "run", "--quiet", "/scripts/k6_dz2.js"]
    return sh(cmd, timeout=900)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", choices=["mixed", "heavy"], required=True)
    ap.add_argument("--rates", required=True)
    ap.add_argument("--duration", default="30s")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--all", action="store_true", help="не останавливаться на нарушении порога")
    ap.add_argument("--no-reseed", action="store_true")
    ap.add_argument("--pyspy-rate", type=int, default=0, help="на этой ступени снять профиль py-spy")
    ap.add_argument("--pyspy-sec", type=int, default=20)
    ap.add_argument("--pyspy-native", action="store_true", help="py-spy --native: кадры C-расширений")
    a = ap.parse_args()

    out_dir = LOAD_DIR / "results" / a.tag
    out_dir.mkdir(parents=True, exist_ok=True)
    mon = Monitor(out_dir / "resources.csv")
    mon.start()
    steps = []
    for rate in [int(x) for x in a.rates.split(",")]:
        mon.label = "prepare"
        if not a.no_reseed:
            print(f"[{rate}] наполнение базы...", flush=True)
            reseed()
        mon.label = "idle"
        idle = wait_idle(mon)
        psql("SELECT pg_stat_statements_reset()")
        c0 = cache_stats()
        since = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        mon.label = f"{a.scenario}_{rate}"
        t_start = time.time()
        print(f"[{rate}] k6 {a.scenario} {a.duration} (простой достигнут: {idle})", flush=True)
        spy = None
        if rate == a.pyspy_rate:
            ensure_pyspy()
            spy = subprocess.Popen(["docker", "exec", APP, "sh", "-c",
                                    f"sleep 5; py-spy record --pid 1 --subprocesses --rate 100 --duration {a.pyspy_sec} "
                                    f"{'--native ' if a.pyspy_native else ''}"
                                    f"--format raw --output /app/load/results/{a.tag}/profile_{rate}.txt"],
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
        r = run_k6(a.scenario, rate, a.duration, f"results/{a.tag}/step_{rate}.json")
        if spy:
            print(spy.communicate(timeout=120)[0][-400:], flush=True)
        t_end = time.time()
        mon.label = "after"
        res = json.loads((out_dir / f"step_{rate}.json").read_text(encoding="utf-8"))
        res.update(t_start=t_start, t_end=t_end, idle_before=idle)
        k6_err = [ln for ln in (r.stdout + r.stderr).splitlines() if "level=error" in ln]
        res["k6_error_lines"] = k6_err[:20]
        res["k6_error_lines_total"] = len(k6_err)
        top = psql("SELECT calls, round(total_exec_time::numeric,1), round(mean_exec_time::numeric,2), "
                   "regexp_replace(left(query,110), '\\s+', ' ', 'g') FROM pg_stat_statements "
                   "WHERE query NOT ILIKE '%pg_stat%' ORDER BY total_exec_time DESC LIMIT 8")
        res["pg_top"] = [ln.split("|", 3) for ln in top.splitlines() if ln]
        c1 = cache_stats()
        if c0 and c1:
            res["cache"] = {k: c1[k] - c0.get(k, 0) for k in ("hits", "misses", "invalidations", "errors")}
            res["cache"].update(enabled=c1.get("enabled"), keys_end=c1.get("keys"))
        res["double_booked_slots"] = int(psql(
            "SELECT count(*) FROM (SELECT slot_id FROM appointments WHERE status='active' "
            "GROUP BY slot_id HAVING count(*)>1) x") or 0)
        logs = sh(["docker", "logs", "--since", since, APP])
        log_txt = logs.stdout + logs.stderr
        res["log_5xx"] = sum(1 for ln in log_txt.splitlines() if '" 50' in ln)
        res["log_tracebacks"] = log_txt.count("Traceback")
        res["log_errors_sample"] = [ln for ln in log_txt.splitlines()
                                    if ("Error" in ln or "Exception" in ln) and "File " not in ln][:10]
        seg = [row for row in mon.rows if t_start <= row[0] <= t_end + 0.5]
        if seg:
            res["res"] = {k: (round(sum(r_[i] for r_ in seg) / len(seg), 1), max(r_[i] for r_ in seg))
                          for k, i in (("app_cpu", 2), ("db_cpu", 3), ("app_mem_mb", 4), ("db_mem_mb", 5),
                                       ("conn_all", 6), ("conn_active", 7), ("cache_cpu", 8), ("vm_cpu", 9))}
        (out_dir / f"step_{rate}.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        steps.append(res)
        print(f"[{rate}] факт {res['actual_rps']:.2f}/с  med {res['med']:.1f}  p95 {res['p95']:.1f}  "
              f"max {res['max']:.1f}  err {res['error_rate']*100:.2f}%  dropped {res['dropped_iterations']}  "
              f"порог {'да' if res['thresholds_ok'] else 'НЕТ'}  ресурсы {res.get('res')}  "
              f"двойных {res['double_booked_slots']}  5xx в журнале {res['log_5xx']}", flush=True)
        if not res["thresholds_ok"] and not a.all:
            break
    mon.label = "end"
    time.sleep(3)
    mon.stop_ev.set()
    mon.join(5)
    (out_dir / "summary.json").write_text(json.dumps(steps, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
