# -*- coding: utf-8 -*-
"""Графики ДЗ 3: p95 по ступеням до и после оптимизации (из load/results/dz3_*)."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

R = Path("load/results")
OUT = Path("figures_dz3"); OUT.mkdir(exist_ok=True)


def steps(*tags):
    res = []
    for t in tags:
        p = R / t / "summary.json"
        if p.exists():
            res += json.loads(p.read_text(encoding="utf-8"))
    return sorted(res, key=lambda s: s["rate"])


def chart(before, after, title, fname):
    fig, ax = plt.subplots(figsize=(8, 4.6), dpi=150)
    for data, lab, st, col in ((before, "до оптимизации", "o-", "#c0392b"), (after, "после оптимизации", "s-", "#1f5fa8")):
        x = [s["rate"] for s in data]
        y = [s["p95"] for s in data]
        ax.plot(x, y, st, color=col, label=lab, lw=1.8, ms=5)
        for s in data:
            if s["dropped_iterations"]:
                ax.annotate(f"пропущено {s['dropped_iterations']}", (s["rate"], s["p95"]), textcoords="offset points",
                            xytext=(4, 6), fontsize=7, color=col)
    ax.axhline(500, color="gray", ls="--", lw=1)
    ax.text(0.99, 530, "порог 500 мс", fontsize=8, color="gray", ha="right", va="bottom",
            transform=ax.get_yaxis_transform())
    ax.set_xscale("log", base=2); ax.set_yscale("log")
    rates = sorted({s["rate"] for s in before + after})
    ax.set_xticks(rates); ax.set_xticklabels([str(r) for r in rates])
    ax.set_xlabel("заданная частота, запросов/с"); ax.set_ylabel("p95 времени ответа, мс (лог. шкала)")
    ax.set_title(title, fontsize=10)
    ax.grid(True, which="both", alpha=0.3); ax.legend(fontsize=8, loc="upper left")
    fig.tight_layout(); fig.savefig(OUT / fname); plt.close(fig)


if __name__ == "__main__":
    chart(steps("dz3_before_mixed", "dz3_before_mixed_64"), steps("dz3_after_mixed"),
          "Смешанный профиль: p95 по ступеням", "fig_mixed_p95.png")
    chart(steps("dz3_before_heavy"), steps("dz3_after_heavy"), "GET /summary: p95 по ступеням", "fig_heavy_p95.png")
    print("ok")
