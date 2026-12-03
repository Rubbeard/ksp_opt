"""Разбор профиля py-spy в формате raw (свёрнутые стеки) — konstantin_simonov, ДЗ 2.

    python load/flame.py load/results/<tag>/profile.txt --png figures_dz2/fig_flame.png --json out.json

Считает для каждой функции долю снимков: total — функция есть в стеке,
self — функция на вершине стека; рисует флеймграф (matplotlib).
"""
import argparse
import json
import re
from collections import defaultdict


def parse(path):
    stacks = []
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if not line:
            continue
        stack, n = line.rsplit(" ", 1)
        frames = [f for f in stack.split(";") if f]
        stacks.append((frames, int(n)))
    return stacks


def func(frame):
    """Имя функции и файл без номера строки — для долей по функциям."""
    return re.sub(r":\d+\)$", ")", short(frame))


def short(frame):
    # "compute_summary (app/routes.py:359)" -> оставить имя и файл:строку
    m = re.match(r"(.+?) \((.+?)\)$", frame)
    if not m:
        return frame
    fn, loc = m.groups()
    loc = re.sub(r"^.*?/(site-packages|lib/python3\.\d+)/", "", loc)
    return f"{fn} ({loc})"


def shares(stacks):
    total = sum(n for _, n in stacks)
    tot, self_, lines = defaultdict(int), defaultdict(int), defaultdict(int)
    for frames, n in stacks:
        for f in set(func(x) for x in frames):
            tot[f] += n
        if frames:
            self_[func(frames[-1])] += n
        # самая глубокая строка кода сервиса (app/) в стеке — «место в коде»
        own = [short(x) for x in frames if "(routes.py" in short(x) or "(app/" in short(x)]
        if own:
            lines[own[-1]] += n
    return total, tot, self_, lines


# служебные кадры, которые при отрисовке сворачиваются (запуск, цикл событий, подсчёт ссылок, middleware)
BORING = re.compile(r"^(process \d|<module> \(uvicorn|0x[0-9a-f]+ |Py_X?DECREF|Py_INCREF|.*\((click/|uvicorn/|object\.h|loop\.c|core\.c|stream\.c|linux\.c|loop-watcher\.c|queue\.h|starlette/|fastapi/|anyio/|contextlib|_asyncio))")


def draw(stacks, png, title, min_frac=0.004):
    stacks = [([f for f in fr if not BORING.match(f)], n) for fr, n in stacks]
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    tree = {}
    for frames, n in stacks:
        node = tree
        for f in frames:
            ch = node.setdefault(f, {"n": 0, "c": {}})
            ch["n"] += n
            node = ch["c"]
    total = sum(n for _, n in stacks)
    rects = []

    def walk(children, x0, depth):
        x = x0
        for name, ch in sorted(children.items()):
            w = ch["n"] / total
            if w >= min_frac:
                rects.append((x, depth, w, name))
                walk(ch["c"], x, depth + 1)
            x += w
    walk(tree, 0.0, 0)
    depth = max(d for _, d, _, _ in rects) + 1
    fig, ax = plt.subplots(figsize=(10, 0.34 * depth + 1.2), dpi=200)
    hot = ("compute_summary", "routes.py", "app/")
    for x, d, w, name in rects:
        own = any(h in name for h in hot) and "site-packages" not in name
        color = (0.86, 0.33, 0.2) if own else (0.95, 0.68 - 0.25 * (hash(name) % 7) / 7, 0.25)
        ax.add_patch(plt.Rectangle((x, d), w, 0.95, facecolor=color, edgecolor="white", linewidth=0.4))
        label = short(name)
        maxch = int(w * 10 / 0.075)
        if maxch > 4:
            ax.text(x + 0.002, d + 0.47, label if len(label) <= maxch else label[:maxch - 1] + "…",
                    va="center", ha="left", fontsize=8, family="DejaVu Sans")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, depth)
    ax.set_yticks([])
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_xticklabels(["0 %", "25 %", "50 %", "75 %", "100 %"])
    ax.set_xlabel("доля снимков профиля")
    ax.set_title(title, fontsize=9.5)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    fig.savefig(png)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw")
    ap.add_argument("--png")
    ap.add_argument("--json")
    ap.add_argument("--title", default="konstantin_simonov: профиль py-spy")
    a = ap.parse_args()
    stacks = parse(a.raw)
    total, tot, self_, lines = shares(stacks)
    top_lines = sorted(lines.items(), key=lambda kv: -kv[1])[:15]
    top_total = sorted(tot.items(), key=lambda kv: -kv[1])[:25]
    top_self = sorted(self_.items(), key=lambda kv: -kv[1])[:25]
    print(f"снимков: {total}")
    print("--- total ---")
    for k, v in top_total:
        print(f"{v / total * 100:6.1f}%  {k}")
    print("--- self ---")
    for k, v in top_self:
        print(f"{v / total * 100:6.1f}%  {k}")
    print("--- строки кода сервиса (самая глубокая строка app/ в стеке) ---")
    for k, v in top_lines:
        print(f"{v / total * 100:6.1f}%  {k}")
    if a.json:
        json.dump({"samples": total,
                   "total": [[k, v, round(v / total * 100, 1)] for k, v in top_total],
                   "self": [[k, v, round(v / total * 100, 1)] for k, v in top_self],
                   "lines": [[k, v, round(v / total * 100, 1)] for k, v in top_lines]},
                  open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if a.png:
        draw(stacks, a.png, a.title)


if __name__ == "__main__":
    main()
