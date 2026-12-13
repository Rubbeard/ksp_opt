"""Сводка ступеней ДЗ 3: k6 и ресурсы в установившемся режиме (без первых 5 с ступени)."""
import csv
import json
import statistics as S
import sys
from pathlib import Path

R = Path(__file__).resolve().parent / "results"


def steady(tag, s):
    rows = [r for r in csv.DictReader(open(R / tag / "resources.csv", encoding="utf-8"))
            if s["t_start"] + 5 <= float(r["t"]) <= s["t_end"] - 1]
    f = lambda k: [float(r[k]) for r in rows if r.get(k) not in (None, "")]
    out = {"app": S.median(f("app_cpu")), "app_max": max(f("app_cpu")), "db": S.median(f("db_cpu")),
           "db_max": max(f("db_cpu")), "conn": int(max(f("conn_all"))), "act": int(max(f("conn_active")))}
    if f("cache_cpu"):
        out["cache"] = S.median(f("cache_cpu"))
    return out


for tag in sys.argv[1:]:
    for s in json.loads((R / tag / "summary.json").read_text(encoding="utf-8")):
        st = steady(tag, s)
        c = s.get("cache") or {}
        hr = f" кеш {c['hits']}/{c['hits'] + c['misses']}" if c.get("hits") is not None and (c['hits'] + c['misses']) else ""
        print(f"{tag:22s} {s['rate']:4d} факт {s['actual_rps']:7.2f} med {s['med']:8.1f} p95 {s['p95']:8.1f} "
              f"max {s['max']:8.1f} err {s['error_rate'] * 100:.2f}% drop {s['dropped_iterations']:4d} "
              f"{'OK ' if s['thresholds_ok'] else 'НЕТ'} | app {st['app']:5.1f}/{st['app_max']:5.1f} "
              f"db {st['db']:5.1f}/{st['db_max']:5.1f} conn {st['conn']}/{st['act']}"
              f"{' redis %.1f' % st['cache'] if 'cache' in st else ''}{hr}")
