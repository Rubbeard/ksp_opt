# -*- coding: utf-8 -*-
"""Отчёт по ДЗ 3 «Применение приёма оптимизации и повторное испытание» по шаблону кафедры.

Симонов К. В., БИСТ-24-ПО-1, вариант 3, префикс konstantin_simonov.
Числа — из load/results/dz3_* и logs_dz3/*, графики — dz3_figures.py, снимки — load/dz3_screens.py.
"""
import csv
import json
import re
import statistics as S
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image

TEMPLATE = "Шаблон отчёта. ДЗ 3.docx"
OUT = "Отчёт. ДЗ 3. Симонов К. В.docx"
R = Path("load/results")
L = Path("logs_dz3")
FIG = Path("figures_dz3")
BASE_COMMIT, COMMIT, FIX_COMMIT = "af21bcf", "d507628", "9372e7c"


# ---------------------------------------------------------------- данные
def steps(*tags):
    res = []
    for t in tags:
        res += json.loads((R / t / "summary.json").read_text(encoding="utf-8-sig"))
    return sorted(res, key=lambda s: s["rate"])


def at(lst, rate):
    return [s for s in lst if s["rate"] == rate][0]


def steady(tag, rate):
    s = at(steps(tag), rate)
    rows = [r for r in csv.DictReader(open(R / tag / "resources.csv", encoding="utf-8"))
            if s["t_start"] + 5 <= float(r["t"]) <= s["t_end"] - 1]
    f = lambda k: [float(r[k]) for r in rows if r.get(k) not in (None, "")]
    d = {"app": S.median(f("app_cpu")), "app_max": max(f("app_cpu")), "db": S.median(f("db_cpu")),
         "db_max": max(f("db_cpu")), "conn": int(max(f("conn_all"))), "act": int(max(f("conn_active")))}
    if f("vm_cpu"):
        d["vm"] = S.median(f("vm_cpu"))
    return d


def n(x, d=1):
    return f"{x:,.{d}f}".replace(",", " ").replace(".", ",")


def jlog(name):
    """Последний JSON-блок из лога замера."""
    txt = (L / name).read_text(encoding="utf-8-sig")
    return json.loads(txt[txt.rfind("\n{") + 1:] if "\n{" in txt else txt[txt.find("{"):])


MB = steps("dz3_before_mixed", "dz3_before_mixed_64")
MA = steps("dz3_after_mixed")
HB = steps("dz3_before_heavy")
HA = steps("dz3_after_heavy")
SUM_B, SUM_A = jlog("10_summary_before_call.txt"), jlog("13_summary_after_call.txt")
_log = (L / "10_summary_before_call.txt").read_text(encoding="utf-8-sig")
LOG_MS = {t: float(re.search(r"duration: ([\d.]+) ms  execute \S+ SELECT id, specialist_id, \w+ FROM " + t, _log)[1])
          for t in ("slots", "appointments")}
_ex = (L / "12_explain_before.txt").read_text(encoding="utf-8-sig")
EXPL_MS = {t: float(re.search(r"== before_" + t + r".*?Execution Time: ([\d.]+) ms", _ex, re.S)[1])
           for t in ("slots", "appointments")}
_exa = (L / "14_explain_after.txt").read_text(encoding="utf-8-sig")
# обращения к блокам в корневых узлах новых планов: итоги и запрос по специалистам
HIT_A = {k: int(v) for k, v in re.findall(r"(Nested Loop|Subquery Scan on sp)[^\n]*\n\s+Buffers: shared hit=(\d+)", _exa)}
HIT_B = {t: int(re.search(r"Seq Scan on " + t + r"[^\n]*\n\s+Buffers: shared hit=(\d+)", _ex)[1])
         for t in ("slots", "appointments")}
JOUR_A = jlog("15_journal_after_call.txt")
SL = {m: jlog(f) for m, f in (("nocache", "30_slots_nocache.txt"), ("empty", "31_slots_empty.txt"),
                               ("warm", "32_slots_warm.txt"))}
SLA = {m: jlog(f) for m, f in (("nocache", "33_slots_all_nocache.txt"), ("empty", "34_slots_all_empty.txt"),
                                ("warm", "35_slots_all_warm.txt"))}
SLA_OLD = {m: jlog(f) for m, f in (("nocache", "33_slots_all_nocache_d507628.txt"),
                                    ("empty", "34_slots_all_empty_d507628.txt"),
                                    ("warm", "35_slots_all_warm_d507628.txt"))}
BOOK = json.loads((FIG / "book_info.json").read_text(encoding="utf-8-sig"))
DIAG_M = steady("dz3_after_mixed_diag", 128)
DIAG_H = steady("dz3_after_heavy_diag", 64)


def last_ok(lst):
    ok = [s for s in lst if s["thresholds_ok"]]
    return ok[-1] if ok else None


def first_bad(lst):
    bad = [s for s in lst if not s["thresholds_ok"]]
    return bad[0] if bad else None


# ---------------------------------------------------------------- оформление
doc = Document(TEMPLATE)
P = doc.paragraphs


def fonts(run, size=12, bold=None, italic=None, mono=False):
    run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if mono:
        run.font.name = "Consolas"
        rpr = run._r.get_or_add_rPr()
        rf = rpr.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts"); rpr.insert(0, rf)
        for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rf.set(qn(a), "Consolas")


def add_rich(p, text, size=12, bold=False, italic=False):
    """`код` — моноширинным, **жирный** — жирным."""
    for part in re.split(r"(`[^`]+`|\*\*[^*]+\*\*)", text):
        if not part:
            continue
        if part.startswith("`"):
            r = p.add_run(part[1:-1]); fonts(r, size - 1, bold=bold, mono=True)
        elif part.startswith("**"):
            r = p.add_run(part[2:-2]); fonts(r, size, bold=True, italic=italic)
        else:
            r = p.add_run(part); fonts(r, size, bold=bold, italic=italic)


class Cursor:
    """Вставка элементов последовательно после якоря."""

    def __init__(self, anchor):
        self.el = anchor._p if hasattr(anchor, "_p") else (anchor._tbl if hasattr(anchor, "_tbl") else anchor)

    def put(self, obj):
        el = obj._p if hasattr(obj, "_p") else obj._tbl
        self.el.addnext(el)
        self.el = el
        return obj

    def para(self, text="", indent=True, align="both", size=12, bold=False, italic=False, space_after=0,
             keep_next=False):
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.first_line_indent = Cm(1.25) if indent else Cm(0)
        pf.alignment = {"both": WD_ALIGN_PARAGRAPH.JUSTIFY, "left": WD_ALIGN_PARAGRAPH.LEFT,
                        "center": WD_ALIGN_PARAGRAPH.CENTER}[align]
        pf.space_after = Pt(space_after)
        pf.keep_with_next = keep_next
        if text:
            add_rich(p, text, size, bold, italic)
        return self.put(p)

    def items(self, lst):
        for i, t in enumerate(lst, 1):
            self.para(f"{i}. {t}")

    def caption(self, text):
        p = self.para(text, indent=False, align="left", keep_next=True)
        p.paragraph_format.space_before = Pt(6); p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.line_spacing = 1.0
        return p

    def fig_caption(self, text):
        c = self.para(text, indent=False, align="center", space_after=8)
        c.paragraph_format.line_spacing = 1.0
        return c

    def picture(self, path, width=16.0):
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Cm(0)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.space_before = Pt(6)
        p.add_run().add_picture(str(path), width=Cm(width))
        return self.put(p)

    def code(self, text, size=8):
        lines = text.strip("\n").split("\n")
        for i, line in enumerate(lines):
            p = doc.add_paragraph()
            pf = p.paragraph_format
            pf.first_line_indent = Cm(0); pf.left_indent = Cm(0.3)
            pf.space_after = Pt(0); pf.line_spacing = 1.0
            pf.keep_with_next = i < len(lines) - 1
            pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(line if line else " "); fonts(r, size, mono=True)
            self.put(p)

    def listing(self, caption, code, size=8):
        self.caption(caption)
        self.code(code, size)
        self.para("", indent=False)

    def table(self, header, rows, widths, size=10):
        t = doc.add_table(rows=1 + len(rows), cols=len(header))
        t.style = doc.tables[0].style
        t.alignment = 1
        lay = OxmlElement("w:tblLayout"); lay.set(qn("w:type"), "fixed"); t._tbl.tblPr.append(lay)
        for ri, row in enumerate([header] + rows):
            for ci, val in enumerate(row):
                c = t.cell(ri, ci)
                c.width = Cm(widths[ci])
                p = c.paragraphs[0]
                p.paragraph_format.first_line_indent = Cm(0)
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.line_spacing = 1.0
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT if ci == 0 else WD_ALIGN_PARAGRAPH.CENTER
                add_rich(p, str(val), size - 1 if ri == 0 else size, ri == 0)
                if ri == 0:
                    sh = OxmlElement("w:shd"); sh.set(qn("w:val"), "clear"); sh.set(qn("w:fill"), "EDEDED")
                    c._tc.get_or_add_tcPr().append(sh)
        self.put(t)
        sp = self.para("", indent=False); sp.paragraph_format.space_after = Pt(4)
        return t


def cell_text(table, r, c, text, size=10):
    p = table.cell(r, c).paragraphs[0]
    for run in list(p.runs):
        run._r.getparent().remove(run._r)
    p.paragraph_format.first_line_indent = Cm(0)
    add_rich(p, text, size)


def fill_rows(table, rows, size=10):
    """Заменить строки данных таблицы шаблона (после заголовка) своими строками."""
    tmpl = table.rows[1]._tr
    for tr in [r._tr for r in table.rows[1:]]:
        tr.getparent().remove(tr)
    import copy
    for row in rows:
        tr = copy.deepcopy(tmpl)
        table._tbl.append(tr)
        r = table.rows[-1]
        for ci, val in enumerate(row):
            cell_text(table, len(table.rows) - 1, ci, str(val), size)
            r.cells[ci].paragraphs[0].alignment = (WD_ALIGN_PARAGRAPH.LEFT if ci == 0
                                                   else WD_ALIGN_PARAGRAPH.CENTER)


def set_widths(table, widths):
    """Ширины колонок таблицы шаблона, см (сетка и каждая ячейка)."""
    grid = table._tbl.find(qn("w:tblGrid"))
    for gc, w in zip(grid.findall(qn("w:gridCol")), widths):
        gc.set(qn("w:w"), str(int(w * 567)))
    for row in table.rows:
        for ci, w in enumerate(widths):
            row.cells[ci].width = Cm(w)


def para_by_text(start):
    return [p for p in doc.paragraphs if p.text.strip().startswith(start)][0]


def heading(text, style="Heading 1"):
    return [p for p in doc.paragraphs if p.style.name == style and p.text.strip().startswith(text)][0]


def set_text(p, text):
    runs = p.runs
    runs[0].text = text
    for r in runs[1:]:
        r._r.getparent().remove(r._r)


def remove_between(first_el, stop_el):
    """Удалить элементы тела от first_el (включительно) до stop_el (не включая)."""
    el = first_el
    while el is not None and el is not stop_el:
        nxt = el.getnext()
        el.getparent().remove(el)
        el = nxt


def set_runs(p, mapping):
    for r in p.runs:
        for a, b in mapping.items():
            if a in r.text:
                r.text = r.text.replace(a, b)


# ---------------------------------------------------------------- титул и подсказки
set_runs(P[13], {"Вариант ?": "Вариант 3"})
set_runs(P[14], {"БИСТ-24-ПО-?": "БИСТ-24-ПО-1", "Фамилия И. О.": "Симонов К. В."})

# оставить свой вариант: убрать 3.1 и 3.2 вместе с их таблицами
h31 = heading("3.1 Объектное", "Heading 2")
h33 = heading("3.3 Кеширование", "Heading 2")
remove_between(h31._p, h33._p)
set_text(h33, "3.1 Кеширование расписания при записи на приём")

# подсказки шаблона — серый текст
for p in list(doc.paragraphs):
    if p.style.name.startswith("Heading"):
        continue
    gray = any(r.font.color is not None and r.font.color.type is not None and
               r.font.color.rgb == RGBColor(0x55, 0x55, 0x55) for r in p.runs)
    if gray and p.text.strip() not in ("ИНСТИТУТ", "КАФЕДРА", "НАПРАВЛЕНИЕ", "Вариант 3"):
        p._p.getparent().remove(p._p)

for p in list(doc.paragraphs):
    if p.text.startswith("Раздел заполняется по трём шагам"):
        p._p.getparent().remove(p._p)

# перенумерация после удаления 3.1–3.2: рисунки 7, 8 → 3, 4; таблицы 5–8 → 3–6
for p in doc.paragraphs:
    for a, b in (("Рисунок 7 –", "Рисунок 3 –"), ("Рисунок 8 –", "Рисунок 4 –"), ("Таблица 5 –", "Таблица 3 –"),
                 ("Таблица 6 –", "Таблица 4 –"), ("Таблица 7 –", "Таблица 5 –"), ("Таблица 8 –", "Таблица 6 –")):
        if p.text.startswith(a):
            set_runs(p, {a.split(" –")[0]: b.split(" –")[0]})

T = doc.tables  # 0 — что проверено, 1 — операция, 2 — кеш, 3 — смешанный, 4 — тяжёлая, 5 — граница

# ---------------------------------------------------------------- введение
hb_ok, hb_bad = last_ok(HB), first_bad(HB)
mb_ok, mb_bad = last_ok(MB), first_bad(MB)
ha_ok, ha_bad = last_ok(HA), first_bad(HA)
ma_ok, ma_bad = last_ok(MA), first_bad(MA)

cur = Cursor(heading("ВВЕДЕНИЕ"))
cur.para("Во втором задании сервис записи на приём испытывался на k6 двумя сценариями: смешанным профилем "
         "и отдельно самой тяжёлой операцией — сводкой GET /summary. Сводка держала около 6 выполнений в "
         "секунду, а процессор единственного процесса приложения на изломе стоял на 94–104 %. Профиль py-spy "
         "показал, что 75,4 % снимков сводки уходит на создание объектов Record для 260 000 строк, которые "
         "сводка выгружает из базы, и ещё 16 % — на циклы подсчёта в Python. Поэтому в этой работе я переношу "
         "подсчёт сводки в запрос, убираю запросы в цикле из журнала записей и, по варианту 3, кеширую сетку "
         "свободных слотов. Цель работы — изменить найденный затратный участок и кеширование расписания и "
         "проверить при той же нагрузке, как изменились время ответа и допустимая интенсивность сервиса.")
cur.para("Для достижения цели необходимо решить следующие задачи:")
cur.items([
    "перемерить исходную версию: тесты, один вызов сводки и оба сценария k6 из ДЗ № 2;",
    "проверить по журналу SQL, сколько запросов делает сводка и сколько строк они возвращают;",
    "разобрать план самого долгого запроса и решить, что изменить;",
    "изменить подсчёт сводки и сверить ответ, число запросов и время на тех же данных;",
    "кешировать сетку свободных слотов и проверить запись, отмену и одновременную запись;",
    "испытать новую версию теми же сценариями и ступенями k6;",
    "сопоставить результаты двух версий и объяснить, что ограничивает сервис теперь.",
])

# ---------------------------------------------------------------- 1
cell_text(T[0], 1, 1, f"github.com/Rubbeard/ksp_opt — исходная версия {BASE_COMMIT} (сдана в ДЗ № 2), "
                      f"итоговая — {COMMIT}, исправление сортировки сетки слотов после проверки — "
                      f"{FIX_COMMIT}; инструкция — README.md, раздел «Оптимизация (ДЗ 3)»")
cell_text(T[0], 2, 1,
          "Руководитель открывал сводку GET /summary — загрузка специалистов и доля отмен по 60 000 записям "
          "и 200 000 слотам. В ДЗ № 2 при 4 запросах в секунду p95 составил 181,0 мс, при 8 — 6 307,2 мс, "
          "предел — около 6 сводок в секунду. Сегодня исходная версия перемерена на той же машине: при "
          f"{hb_ok['rate']} запросах в секунду p95 = {n(hb_ok['p95'])} мс, при {hb_bad['rate']} — "
          f"{n(hb_bad['p95'])} мс, обслужено {n(hb_bad['actual_rps'], 2)} в секунду. Смешанный профиль "
          f"выдержал {mb_ok['rate']} запросов в секунду (p95 {n(mb_ok['p95'])} мс) и нарушил порог на "
          f"{mb_bad['rate']} (p95 {n(mb_bad['p95'])} мс).")
cell_text(T[0], 3, 1,
          "В профиле сводки 75,4 % снимков — разбор строк ответа asyncpg и создание Record, 16 % — циклы "
          "compute_summary. Предполагаю, что сводка выгружает в приложение все строки двух таблиц, хотя ей "
          "нужны только итоги. Проверю по журналу SQL число запросов и число строк, которые они возвращают. "
          "Если считать итоги в PostgreSQL, ожидаю, что в приложение придут единицы строк, процессор "
          "приложения освободится и предел сводки и смешанного профиля вырастет. По варианту ожидаю, что "
          "повторное чтение той же сетки слотов из кеша не будет обращаться к базе.")

cur = Cursor(T[0]._tbl)
cur.para("", indent=False)
cur.para("Условия отличаются от ДЗ № 2: та же машина, тот же стенд и учётная запись, но ноутбук сегодня "
         "работал в схеме питания «Silent», и всё стало медленнее примерно вдвое — исходная версия "
         f"держит сводку около {n(hb_bad['actual_rps'], 0)} раз в секунду вместо 6, смешанный профиль — "
         f"{mb_ok['rate']} запросов в секунду вместо 64. Поэтому исходные замеры я не беру из ДЗ № 2, а снял "
         f"заново на версии {BASE_COMMIT} в тех же условиях, что и итоговое испытание (листинг 1). Сценарии, "
         "веса профиля, длительность ступеней (30 с), наполнение базы перед каждой ступенью и порог "
         "(p95 < 500 мс, ошибок < 1 %) — как в ДЗ № 2.")
heavy_lines = [ln.split("  ресурсы")[0] for ln in (L / "03_k6_before_heavy.txt").read_text(encoding="utf-8-sig")
               .splitlines() if "факт" in ln]
cur.listing("Листинг 1 – Исходная версия: испытание GET /summary и префикс стенда",
            "> curl -s http://localhost:20003/healthz\n"
            '{"status":"ok","variant":3,"prefix":"konstantin_simonov","student":"Симонов К. В.",'
            '"group":"БИСТ-24-ПО-1"}\n'
            "> python load/dz2_run.py --scenario heavy --rates 1,2,4,8,16 --all --tag dz3_before_heavy\n"
            + "\n".join(heavy_lines))

# ---------------------------------------------------------------- 2.1
sql_log = (L / "10_summary_before_call.txt").read_text(encoding="utf-8-sig").split("== итог")[0]
sql_log = re.sub(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\.\d+ UTC \[\d+\] LOG:  ", r"\1 ", sql_log)
cap = para_by_text("Рисунок 1 –")
cur = Cursor(cap._p.getprevious())
cur.para("Действие — один вызов GET /api/summary под учётной записью konstantin_simonov на рабочем наполнении "
         "(база заполнена заново `db/seed.py work`, VACUUM ANALYZE). Входных параметров у сводки нет. На время "
         "вызова в PostgreSQL включён журнал всех запросов (log_min_duration_statement = 0), pg_stat_statements "
         "обнулён перед вызовом. Команда — `python load/dz3_measure.py call --url /api/summary`.")
cur.para(f"За один вызов в журнале {SUM_B['sql_calls']} запроса к данным. Повторов с меняющимся параметром "
         "нет — сводка не делает запросов в цикле. Но два запроса возвращают все строки таблиц: 60 000 записей "
         "и 200 000 слотов, вместе 260 000 строк; третий запрос добавляет 20 специалистов, итого в приложение "
         "приходит 260 020 строк. Четыре последних оператора (`RESET ALL`, `UNLISTEN *` и др.) "
         "asyncpg выполняет сам при возврате соединения в пул, к операции они не относятся.")
cur.para("Запросы в цикле есть в журнале записей: в ДЗ № 2 страница из 20 строк делала по три запроса на "
         "строку (специалист, услуга, слот), всего 62 запроса на вызов GET /api/appointments. Их я тоже убрал — "
         "теперь страница журнала читается одним запросом с LEFT JOIN, за вызов GET /api/appointments?page=1 "
         f"в pg_stat_statements {JOUR_A['sql_calls']} запроса (подсчёт и страница), медиана "
         f"{n(JOUR_A['med_ms'])} мс.")
cur.code(sql_log.strip(), size=7)
cur.para("", indent=False)

# ---------------------------------------------------------------- 2.2
expl_b = (L / "12_explain_before.txt").read_text(encoding="utf-8-sig")
cap = para_by_text("Рисунок 2 –")
cur = Cursor(cap._p.getprevious())
cur.para(f"Разбираю запрос к слотам — он самый долгий ({n(LOG_MS['slots'], 1)} мс в журнале на рисунке 1) и "
         "возвращает больше всего строк. Запрос к записям устроен так же. Команда — "
         "`python load/dz3_measure.py explain`, она выполняет `EXPLAIN (ANALYZE, BUFFERS)` с теми же текстами "
         "запросов.")
cur.para("Узел один — Seq Scan: PostgreSQL читает таблицу целиком (loops = 1), все 1 646 страниц берутся из "
         "общего буфера (shared hit, с диска ничего не читается), наружу выходит 200 000 строк. Под EXPLAIN "
         f"запрос к слотам выполнился за {n(EXPL_MS['slots'])} мс, к записям — за {n(EXPL_MS['appointments'])} мс; "
         f"в журнале вызова — {n(LOG_MS['slots'])} и {n(LOG_MS['appointments'])} мс. Вызов /api/summary целиком "
         f"занимает больше: медиана {n(SUM_B['med_ms'])} мс по {SUM_B['repeats']} повторам. Остальное время — "
         "передача 260 020 строк в приложение и их обработка в Python. Индекс здесь не поможет: сводке нужны "
         "все строки, и "
         "последовательное чтение для этого самый дешёвый способ. Лишнее не в способе чтения, а в том, что "
         "строки уходят в приложение.")
cur.code(expl_b.strip(), size=8)
cur.para("", indent=False)

# ---------------------------------------------------------------- 2.3
cap = para_by_text("Таблица 2 –")
cur = Cursor(cap._p.getprevious())
cur.para("Правка: подсчёт перенесён в запрос (листинг 2). Итоги по записям и слотам считаются одним запросом "
         "через `count(*) FILTER (WHERE ...)`, загрузка первых 20 специалистов — вторым, подзапросами по "
         "специалисту. Формулы долей и порядок специалистов не менялись.")
cur.listing("Листинг 2 – compute_summary после правки (app/routes.py)", """
t = await db.fetchrow(\"\"\"
    SELECT a.*, s.*
    FROM (SELECT count(*)                                     AS total_appointments,
                 count(*) FILTER (WHERE status = 'active')    AS active_count,
                 count(*) FILTER (WHERE status = 'completed') AS completed_count,
                 count(*) FILTER (WHERE status = 'cancelled') AS cancelled_count
          FROM appointments) a
    CROSS JOIN
         (SELECT count(*)                                 AS total_slots,
                 count(*) FILTER (WHERE NOT is_available) AS busy_slots
          FROM slots) s\"\"\")
specialists = await db.fetch(\"\"\"
    SELECT sp.id, sp.full_name, sp.specialization,
           (SELECT count(*) FROM slots s WHERE s.specialist_id = sp.id) AS total_slots,
           (SELECT count(*) FROM appointments a
             WHERE a.specialist_id = sp.id AND a.status IN ('active', 'completed')) AS apps
    FROM (SELECT id, full_name, specialization FROM specialists LIMIT 20) sp\"\"\")""")
expl_a = (L / "14_explain_after.txt").read_text(encoding="utf-8-sig")
part1 = expl_a.split("== after_specialists")[0].replace("== after_totals", "").strip()
part1 = "\n".join(part1.splitlines()[2:18])
part2 = expl_a.split("== after_specialists")[1]
part2 = "\n".join(ln for ln in part2.splitlines()[3:25])
cur.caption("Листинг 3 – Узлы нового плана: итоги (вверху) и подзапросы по специалистам (внизу)")
cur.code(part1 + "\n...\n" + part2, size=7)
cur.para("", indent=False)

sha = lambda s: s[:8] + "…" + s[-4:]
fill_rows(T[1], [
    ["Число обращений к базе за одну операцию",
     f"{SUM_B['sql_calls']}: записи, слоты, специалисты", f"{SUM_A['sql_calls']}: итоги, специалисты"],
    ["Число строк в ответе и контрольное значение",
     f"из базы в приложение 260 020 строк; ответ {SUM_B['bytes']} байт, sha256 {sha(SUM_B['sha256'])}",
     f"из базы 21 строка; ответ {SUM_A['bytes']} байт, sha256 {sha(SUM_A['sha256'])} — тот же"],
    ["Время операции GET /api/summary, мс",
     f"медиана {n(SUM_B['med_ms'])}, p95 {n(SUM_B['p95_ms'])} ({SUM_B['repeats']} повторов)",
     f"медиана {n(SUM_A['med_ms'])}, p95 {n(SUM_A['p95_ms'])} ({SUM_A['repeats']} повторов)"],
    ["Существенный узел плана, строки, циклы, блоки",
     f"Seq Scan on slots: rows = 200 000, loops = 1, shared hit = {n(HIT_B['slots'], 0)}; Seq Scan on "
     f"appointments: rows = 60 000, loops = 1, shared hit = {n(HIT_B['appointments'], 0)}; все строки уходят "
     f"наружу; всего {n(HIT_B['slots'] + HIT_B['appointments'], 0)} обращений к блокам",
     "итоги: Parallel Seq Scan on slots → Partial Aggregate rows = 100 000, loops = 2, hit = 1 592 и Seq Scan "
     f"on appointments hit = 888, вместе {n(HIT_A['Nested Loop'], 0)}, наружу 1 строка; по специалистам "
     "Index Only Scan rows = 1 000, loops = 20, hit = 41 и Bitmap Heap Scan rows = 252, loops = 20, "
     f"hit = 5 133, вместе {n(HIT_A['Subquery Scan on sp'], 0)}; всего "
     f"{n(sum(HIT_A.values()), 0)} обращений к блокам"],
])
cur = Cursor(T[1]._tbl)
cur.para("", indent=False)
cur.para("Оба столбца таблицы 2 — замеры одной и той же операции GET /api/summary командой "
         "`python load/dz3_measure.py call --url /api/summary`, по 20 повторов после прогрева.")
cur.para(f"Число запросов уменьшилось с {SUM_B['sql_calls']} до {SUM_A['sql_calls']}, а главное — из базы в "
         "приложение теперь приходит 21 строка вместо 260 020. Время вызова сводки упало примерно в "
         f"{n(SUM_B['med_ms'] / SUM_A['med_ms'], 0)} раз: медиана с {n(SUM_B['med_ms'])} до {n(SUM_A['med_ms'])} мс. "
         "Работы у базы при этом не меньше, а больше. Полные выборки читают почти столько же страниц: "
         f"{n(HIT_B['slots'], 0)} + {n(HIT_B['appointments'], 0)} = {n(HIT_B['slots'] + HIT_B['appointments'], 0)} "
         f"до и 1 592 + 888 = {n(HIT_A['Nested Loop'], 0)} после (база перед замерами наполнялась заново, отсюда "
         "небольшая разница в числе страниц). Но запрос по специалистам добавляет ещё "
         f"{n(HIT_A['Subquery Scan on sp'], 0)} обращений: его подзапросы выполняются 20 раз, по разу на "
         f"специалиста. Всего обращений к блокам стало {n(sum(HIT_A.values()), 0)} вместо "
         f"{n(HIT_B['slots'] + HIT_B['appointments'], 0)}. Все они из общего буфера, без чтения с диска. Выигрыш "
         "даёт не меньший объём чтения, а то, что строки больше не передаются в приложение и не разбираются "
         "в Python. Ответ сервиса "
         "совпал побайтно: размер и sha256 тела одинаковы до и после. Это же проверяет новый тест "
         "`test_summary_in_sql_matches_old_python_count`: он считает сводку прежним способом и сравнивает с "
         "ответом /api/summary.")

# ---------------------------------------------------------------- 3
h3 = heading("3 Приём по варианту")
cur = Cursor(h3)
cur.para("Вариант 3 — кеширование расписания свободных слотов. Кеш — Redis 7 (контейнер "
         "konstantin_simonov_cache), для просмотра кеша к стенду добавлен redis-commander "
         "(http://localhost:23003). Код кеша — app/cache.py, поиск слотов (GET /slots/available и страница "
         "/book) читает сетку через него. Кеш можно выключить переменной SLOTS_CACHE=0 — тогда сервис читает "
         "сетку из базы, как в ДЗ № 2.")
cur.para("Тесты контракта запускаются одной командой `docker compose exec api pytest -v`. До изменений было "
         "10 тестов, после — 14: добавлены проверки кеша, одновременной записи и совпадения сводки "
         "(tests/test_cache.py, они ходят в работающий сервис, базу и Redis). Тест журнала с заглушкой базы "
         "переписан под запрос с JOIN.")
pyt_b = (L / "01_pytest_before.txt").read_text(encoding="utf-8-sig").splitlines()
pyt_a = (L / "20_pytest_after.txt").read_text(encoding="utf-8-sig").splitlines()
pick = lambda ls: [x for x in ls if "PASSED" in x or "FAILED" in x or " passed" in x]
cur.listing(f"Листинг 4 – Тесты до ({BASE_COMMIT}) и после изменений",
            f"# до, {BASE_COMMIT}\n" + "\n".join(pick(pyt_b)) + "\n\n# после\n" + "\n".join(pick(pyt_a)), size=7)

cap = para_by_text("Рисунок 3 –")
cur = Cursor(cap._p.getprevious())
cur.para("Ключ сетки включает всё, от чего она зависит: дату, услугу (от неё зависит отбор по длительности) "
         "и специалиста. Для расписания специалиста 11 на 20.11.2026 по услуге 2 ключ такой: "
         "`konstantin_simonov:slots:d=2026-11-20:v=2:svc=2:spec=11`. Если специалист не выбран, вместо номера "
         "стоит all, если не выбрана дата — d=all. Значение — готовый JSON-ответ: услуга и список свободных "
         "слотов; срок жизни 300 с.")
cur.para("Запись появляется при первом чтении сетки (промах): сервис считает её в базе и кладёт в Redis. "
         "Повторное чтение отдаёт сохранённое значение без обращения к базе. После успешной записи на приём "
         "или отмены сервис увеличивает номер версии даты слота (`konstantin_simonov:slots:ver:<дата>`) и "
         "версии all и удаляет старые ключи этой даты — следующее чтение строит сетку заново. Сброс делается "
         "после фиксации транзакции. Номер версии в ключе нужен из-за гонки: чтение, начатое до записи, может "
         "положить в кеш старую сетку уже после удаления; с версией она ляжет под старым ключом, который никто "
         "не читает. На рисунке 3 версия 2: на эту дату уже была одна запись и одна отмена (рисунок 4).")
cur.picture(FIG / "cache_1_key.png", 16.0)

# рисунок 4 — три состояния страницы /book
crops = []
for name in ("book_1_before", "book_3_after_booking", "book_5_after_cancel"):
    im = Image.open(FIG / f"{name}.png")
    box = (64, 440, 1216, min(im.height, 940))
    im.crop(box).save(FIG / f"{name}_crop.png")
    crops.append(FIG / f"{name}_crop.png")
cap = para_by_text("Рисунок 4 –")
cur = Cursor(cap._p.getprevious())
cur.para(f"Проверка в интерфейсе (рисунок 4). Открыл /book: услуга «Повторный приём», 20.11.2026, специалист "
         f"Кузнецов Сергей (id {BOOK['specialist_id']}); первая строка — слот {BOOK['slot']} (а). Записал на него "
         "пациента через форму — сервис создал запись № 60001; та же страница сразу после записи слота уже не "
         "показывает (б). Отменил запись на её карточке — слот вернулся на место (в). Снимки сняты Playwright "
         "в Chromium, скрипт load/dz3_screens.py.")
cur.para("Другой специалист и другой период хранятся под своими ключами и не задеваются: тест "
         "`test_other_day_and_specialist_have_own_grid` проверяет, что сетки 20 и 21 ноября не пересекаются, "
         "а сетка с фильтром по специалисту содержит только его слоты. Одновременная запись: тест "
         "`test_two_concurrent_bookings_of_one_slot` запускает две записи на последний слот сетки через барьер "
         "— одна получает 201, вторая 409, слот из сетки пропадает. Блокировку строки слота (SELECT … FOR "
         "UPDATE из ДЗ № 2) кеш не обходит: запись по-прежнему проверяет слот в базе, кеш влияет только на "
         "показ. В смешанном испытании после каждой ступени слотов с двумя активными записями — 0.")
for lbl, pth in zip(("а) до записи", "б) после записи на слот " + BOOK["slot"].split(" - ")[0],
                     "в) после отмены записи"), crops):
    cur.picture(pth, 15.0)
    c = cur.para(lbl, indent=False, align="center", size=11); c.paragraph_format.space_after = Pt(4)

fill_rows(T[2], [
    ["Без кеширования (SLOTS_CACHE=0)", f"медиана {n(SL['nocache']['med_ms'])}, p95 {n(SL['nocache']['p95_ms'])}",
     str(SL["nocache"]["sql_per_call"][0])],
    ["Первое чтение с пустым кешем", f"медиана {n(SL['empty']['med_ms'])}, p95 {n(SL['empty']['p95_ms'])}",
     str(SL["empty"]["sql_per_call"][0])],
    ["Повторное чтение с заполненным кешем", f"медиана {n(SL['warm']['med_ms'])}, p95 {n(SL['warm']['p95_ms'])}",
     str(SL["warm"]["sql_per_call"][0])],
])
cap = para_by_text("Таблица 3 –")
cur = Cursor(cap._p.getprevious())
cur.para("Замер: GET /slots/available?service_id=2&date=2026-10-15&specialist_id=47, по 20 вызовов в каждом "
         "режиме, время — от запроса до последнего байта (curl в контейнере приложения), число запросов — по "
         "pg_stat_statements, обнулённому перед каждым вызовом. Для режима «пустой кеш» Redis очищается перед "
         "каждым вызовом. Режим «без кеширования» снят на сервисе, запущенном с SLOTS_CACHE=0, два других — "
         "с включённым кешем (листинг 5).")
cur.listing("Листинг 5 – Команды замера чтения расписания", """
# один специалист (таблица 3)
SLOTS_CACHE=0 docker compose up -d api
python load/dz3_measure.py slots --mode nocache --url "/slots/available?service_id=2&date=2026-10-15&specialist_id=47"
docker compose up -d api
python load/dz3_measure.py slots --mode empty --url "/slots/available?service_id=2&date=2026-10-15&specialist_id=47"
python load/dz3_measure.py slots --mode warm  --url "/slots/available?service_id=2&date=2026-10-15&specialist_id=47"
# сетка всех специалистов — те же три режима с --url "/slots/available?service_id=2&date=2026-10-15\"""")
cur = Cursor(T[2]._tbl)
cur.para("", indent=False)
cur.para(f"Таблица 3 и замеры сетки всех специалистов сняты 15.12.2026 на версии {FIX_COMMIT}. Первый замер "
         f"(14.12, версия {COMMIT}, логи `logs_dz3/3*_d507628.txt`) показал ошибку: в режимах без кеша и с "
         f"пустым кешем для сетки всех специалистов все 20 ответов были разными "
         f"({SLA_OLD['nocache']['distinct_bodies']} и {SLA_OLD['empty']['distinct_bodies']} разных sha256, "
         "размер тела тоже менялся), а из заполненного кеша — один. Запрос сортировал слоты только по времени "
         "начала и обрезал результат `LIMIT 100`. У многих слотов время одинаковое, поэтому граница среза "
         "попадала внутрь группы равных, и PostgreSQL при параллельном чтении отдавал каждый раз другой набор. "
         "Для одного специалиста равных времён нет, поэтому там ответ совпадал и тогда. Я добавил второй ключ "
         f"сортировки `ORDER BY s.start_time, s.id` (коммит {FIX_COMMIT}) и перемерил. Абсолютные времена "
         "15.12 ниже, чем 14.12: ноутбук работал в схеме питания «Turbo», а не «Silent», поэтому с числами "
         "раздела 4 их сравнивать нельзя, только режимы между собой.")
cur.para(f"Из заполненного кеша сетка читается без обращений к базе (0 запросов вместо 2) и быстрее: медиана "
         f"{n(SL['warm']['med_ms'])} мс против {n(SL['nocache']['med_ms'])} мс. С пустым кешем время чуть больше "
         f"({n(SL['empty']['med_ms'])} мс): к тем же двум запросам добавляются обращения к Redis. Выигрыш на одном "
         "специалисте мал, потому что запрос с его фильтром и так быстрый. Сетка всех специалистов на ту же "
         "дату (такие запросы шлёт k6) тяжелее — запрос читает всю таблицу слотов: без кеша медиана "
         f"{n(SLA['nocache']['med_ms'])} мс, пустой кеш {n(SLA['empty']['med_ms'])} мс, заполненный — "
         f"{n(SLA['warm']['med_ms'])} мс. После исправления тело ответа одинаково во всех 20 вызовах каждого "
         "режима и совпадает между режимами: для специалиста 47 — sha256 "
         f"{sha(SL['nocache']['sha256'][0])} ({SL['nocache']['bytes']} байт), для всех специалистов — "
         f"{sha(SLA['nocache']['sha256'][0])} ({SLA['nocache']['bytes']} байт). Кеш отдаёт ту же сетку, что "
         "и база.")

# ---------------------------------------------------------------- 4
h4 = heading("4 Сравнение")
cur = Cursor(h4)
cur.para(f"Итоговое испытание снято на коммите {COMMIT}, после того как тесты прошли (листинг 4). Машина, "
         "лимиты контейнеров, учётная запись, тест load/k6_dz2.js и профиль нагрузки — те же, что у исходного "
         "замера. Перед каждой ступенью скрипт заново наполняет базу и очищает кеш Redis (FLUSHALL), затем ждёт "
         "простоя процессора. Ступени смешанного профиля — 2, 4, 8, … запросов в секунду с удвоением, по 30 с, "
         "до первой ступени с нарушением порога; тяжёлой операции — 1, 2, 4, … Исходная версия на смешанном "
         "профиле дополнительно снята на 64, чтобы сравнить версии на одной ступени за порогом.")
cur.listing("Листинг 6 – Команды испытаний", """
# исходная версия (af21bcf)
python load/dz2_run.py --scenario mixed --rates 2,4,8,16,32,64,128 --tag dz3_before_mixed
python load/dz2_run.py --scenario mixed --rates 64 --all --tag dz3_before_mixed_64
python load/dz2_run.py --scenario heavy --rates 1,2,4,8,16 --all --tag dz3_before_heavy
# итоговая версия (d507628)
python load/dz2_run.py --scenario mixed --rates 2,4,8,16,32,64,128,256 --tag dz3_after_mixed
python load/dz2_run.py --scenario heavy --rates 1,2,4,8,16,32,64 --tag dz3_after_heavy
# внутри каждой ступени dz2_run.py запускает k6 так:
docker run --rm --network container:konstantin_simonov_app -v "$PWD/load:/scripts" \\
  -e SCENARIO=mixed -e RATE=64 -e DURATION=30s -e BASE_URL=http://localhost:8000 \\
  grafana/k6:0.55.0 run --quiet /scripts/k6_dz2.js""")


def krow(ver, s):
    return [ver, s["rate"], n(s["actual_rps"], 2), n(s["med"]), n(s["p95"]), n(s["max"]),
            n(s["error_rate"] * 100, 2), s["dropped_iterations"]]


fill_rows(T[3], [krow("До", s) for s in MB] + [krow("После", s) for s in MA])
fill_rows(T[4], [krow("До", s) for s in HB] + [krow("После", s) for s in HA])

common = max(set(s["rate"] for s in MB) & set(s["rate"] for s in MA))
mb_c, ma_c = at(MB, common), at(MA, common)
z_b, z_a = 500 - mb_c["p95"], 500 - ma_c["p95"]
fmt_sign = lambda v: ("+" if v >= 0 else "−") + n(abs(v))

cap = para_by_text("Таблица 5 –")
cur = Cursor(cap._p.getprevious())
cur.picture(FIG / "fig_mixed_p95.png", 15.5)
cur.fig_caption("Рисунок 5 – p95 смешанного профиля по ступеням до и после оптимизации")
cur.para(f"Запас до порога: до оптимизации {fmt_sign(z_b)} мс, после оптимизации {fmt_sign(z_a)} мс "
         f"(ступень {common} запросов в секунду — последняя, испытанная в обеих версиях).", indent=False)
cur.para(f"На одинаковых ступенях новая версия быстрее везде. На 32 запросах в секунду исходная версия уже за "
         f"порогом (p95 {n(at(MB, 32)['p95'])} мс), новая — {n(at(MA, 32)['p95'])} мс. На {common} исходная "
         f"обслужила только {n(mb_c['actual_rps'], 2)} запроса в секунду из {common}, k6 пропустил "
         f"{mb_c['dropped_iterations']} запросов, а p95 выполненных — {n(mb_c['p95'])} мс; новая выдержала "
         f"ступень полностью: {n(ma_c['actual_rps'], 2)} в секунду, p95 {n(ma_c['p95'])} мс, пропусков нет. "
         "Ошибок нет ни в одной версии ни на одной ступени (0 %, ответов 5xx в журнале сервиса — 0).")

cap = para_by_text("Таблица 6 –")
cur = Cursor(cap._p.getprevious())
cur.picture(FIG / "fig_heavy_p95.png", 15.5)
cur.fig_caption("Рисунок 6 – p95 GET /summary по ступеням до и после оптимизации")
cur.para(f"Сводка до правки держала {hb_ok['rate']} запроса в секунду, на {hb_bad['rate']} фактическая частота "
         f"упёрлась в {n(hb_bad['actual_rps'], 2)}, и дальше не росла (на 16 — {n(at(HB, 16)['actual_rps'], 2)}), "
         f"а p95 вырос до десятков секунд. После правки p95 сводки на 1–{ha_ok['rate']} запросах в секунду "
         f"держится на {n(min(s['p95'] for s in HA if s['thresholds_ok']))}–"
         f"{n(max(s['p95'] for s in HA if s['thresholds_ok']))} мс; порог нарушен на {ha_bad['rate']}: обслужено "
         f"{n(ha_bad['actual_rps'], 2)} в секунду, {ha_bad['dropped_iterations']} запросов пропущено, "
         f"p95 {n(ha_bad['p95'])} мс. На общей ступени 16: p95 {n(at(HB, 16)['p95'])} → {n(at(HA, 16)['p95'])} мс, "
         "ошибок 0 % в обеих версиях.")

st_mb = steady("dz3_before_mixed_64", 64)
st_hb = steady("dz3_before_heavy", hb_bad["rate"])
st_ma_ok = steady("dz3_after_mixed", ma_ok["rate"])
st_ha_ok = steady("dz3_after_heavy", ha_ok["rate"])
fill_rows(T[5], [
    ["Смешанный, до", f"{mb_ok['rate']} (p95 {n(mb_ok['p95'])} мс)",
     f"{mb_bad['rate']} (p95 {n(mb_bad['p95'])} мс)",
     f"процессор приложения: на 64 медиана {n(st_mb['app'])} %, макс. {n(st_mb['app_max'])} % одного ядра; "
     f"база — {n(st_mb['db'])} % (из 1 600 %)"],
    ["Смешанный, после", f"{ma_ok['rate']} (p95 {n(ma_ok['p95'])} мс)",
     f"{ma_bad['rate']} (p95 {n(ma_bad['p95'])} мс)",
     f"единственный процесс приложения: на 128 пул 20/20 выдан, в базе активны ≤ {DIAG_M['act']}; процессор "
     f"приложения {n(DIAG_M['app'])} %, базы {n(DIAG_M['db'])} %, всей ВМ {n(DIAG_M['vm'])} % из 1 600 %"],
    ["Тяжёлая операция, до", f"{hb_ok['rate']} (p95 {n(hb_ok['p95'])} мс)",
     f"{hb_bad['rate']} (p95 {n(hb_bad['p95'])} мс)",
     f"процессор приложения: на {hb_bad['rate']} медиана {n(st_hb['app'])} %, макс. {n(st_hb['app_max'])} % "
     f"одного ядра (полка); база — {n(st_hb['db'])} %"],
    ["Тяжёлая операция, после", f"{ha_ok['rate']} (p95 {n(ha_ok['p95'])} мс)",
     f"{ha_bad['rate']} (p95 {n(ha_bad['p95'])} мс)",
     f"процессор базы: на 64 медиана {n(DIAG_H['db'])} % (4,7 ядра), приложение — {n(DIAG_H['app'])} %; "
     f"запрос итогов — 74 мс вместо 38 мс в одиночку"],
])
set_widths(T[0], (4.5, 12.0))
set_widths(T[1], (4.0, 6.0, 6.5))
set_widths(T[2], (6.5, 6.0, 4.0))
set_widths(T[5], (3.2, 3.0, 3.0, 7.3))

cur = Cursor(T[5]._tbl)
cur.para("", indent=False)
cur.para("**Время ответа.** Отдельное действие из раздела 3 — чтение сетки из заполненного кеша — быстрее "
         f"чтения из базы на {n(SL['nocache']['med_ms'] - SL['warm']['med_ms'])} мс для одного специалиста и на "
         f"{n(SLA['nocache']['med_ms'] - SLA['warm']['med_ms'])} мс для всех специалистов (замер 15.12, схема "
         "«Turbo»; 14.12 в схеме «Silent» для всех специалистов было 30,3 → 8,1 мс). В смешанном профиле "
         f"при прежней частоте разница намного больше: на 32 запросах в секунду p95 {n(at(MB, 32)['p95'])} → "
         f"{n(at(MA, 32)['p95'])} мс, а p95 самого поиска слотов {n(at(MB, 32)['by_op']['slots']['p95'])} → "
         f"{n(at(MA, 32)['by_op']['slots']['p95'])} мс. Это заслуга не кеша, а сводки: до правки каждая сводка "
         "занимала процессор приложения на сотни миллисекунд, и остальные запросы ждали в очереди к нему.")
c64 = at(MA, 64)["cache"]
cur.para(f"Кеш под смешанной нагрузкой срабатывает редко: на 64 запросах в секунду из "
         f"{c64['hits'] + c64['misses']} поисков слотов из кеша отдано {c64['hits']} "
         f"({n(c64['hits'] / (c64['hits'] + c64['misses']) * 100, 0)} %), за ступень было {c64['invalidations']} "
         "сбросов. В профиле поиск идёт по 30 услугам и 14 датам — 420 разных ключей, и каждый читается в "
         "среднем раз в 20 с. А записи (10 % профиля) попадают ровно в эти даты, и каждая успешная запись "
         "сбрасывает сетку своей даты, то есть все 30 ключей даты, примерно раз в 2 с. Сетка почти всегда "
         "успевает устареть раньше, чем её прочтут второй раз. Кеш полезен, когда одно расписание открывают "
         "подряд много раз, как в разделе 3, а в этом профиле его эффект в общем p95 не виден.")
cur.para(f"**Предел нагрузки.** Допустимая частота смешанного профиля выросла с {mb_ok['rate']} до "
         f"{ma_ok['rate']} запросов в секунду, тяжёлой операции — с {hb_ok['rate']} до {ha_ok['rate']}. На одной "
         f"ступени ограничивающий ресурс разгрузился: на 64 запросах смешанного профиля процессор приложения "
         f"был {n(st_mb['app'])} % (макс. {n(st_mb['app_max'])} %), стал {n(steady('dz3_after_mixed', 64)['app'])} % "
         f"(макс. {n(steady('dz3_after_mixed', 64)['app_max'])} %); на {hb_bad['rate']} сводках в секунду — "
         f"{n(st_hb['app'])} % → {n(steady('dz3_after_heavy', hb_bad['rate'])['app'])} %.")
cur.para(f"Граница сдвинулась, и ограничивают теперь другие места. Сводка упирается в процессор базы: на 64 "
         f"сводках в секунду база занимает {n(DIAG_H['db'])} % (около 4,7 ядра), приложение — "
         f"{n(DIAG_H['app'])} %, а запрос итогов в среднем выполняется 74 мс вместо 38 мс в одиночку — каждый "
         "вызов по-прежнему читает обе таблицы целиком, только теперь это делает база. Смешанный профиль на "
         f"128 упирается в единственный процесс приложения: все 20 соединений пула выданы, но в базе "
         f"одновременно выполняется не больше {DIAG_M['act']} запросов; процессор приложения — "
         f"{n(DIAG_M['app'])} %, базы — {n(DIAG_M['db'])} %, вся виртуальная машина Docker — {n(DIAG_M['vm'])} % "
         "из 1 600 %, то есть свободные ядра есть. Профиль py-spy на этой ступени (повторный прогон, "
         "load/results/dz3_after_mixed_diag) показывает, что из обработчиков больше всего времени занимает "
         "отрисовка HTML-страницы журнала (27,4 % снимков на строке TemplateResponse), а 7 % снимков — проверка "
         "времени изменения файлов шаблонов (getmtime) на каждый рендер: каталог приложения смонтирован из "
         "Windows. Процесс один и работает в одном потоке, поэтому запросы ждут его, даже когда процессор "
         "занят не полностью. В ДЗ № 2 опыт с четырьмя процессами uvicorn снимал этот излом.")

# ---------------------------------------------------------------- заключение
cur = Cursor(heading("ЗАКЛЮЧЕНИЕ"))
cur.para("Гипотеза подтвердилась. Сводка тормозила не из-за запросов в цикле и не из-за плана: она делала "
         "три запроса, два из них возвращали 260 000 строк, и вместе со специалистами в приложение приходило "
         "260 020 строк. После переноса подсчёта в "
         f"PostgreSQL сводка делает {SUM_A['sql_calls']} запроса, получает 21 строку, отвечает тем же телом "
         f"(sha256 совпал) и выполняется за {n(SUM_A['med_ms'])} мс вместо {n(SUM_B['med_ms'])} мс "
         "(медианы GET /api/summary). Страница журнала записей теперь стоит 2 запроса "
         "вместо 62.")
cur.para(f"Кеш сетки слотов работает правильно: слот исчезает после записи и возвращается после отмены, другая "
         "дата и другой специалист хранятся отдельно, из двух одновременных записей на один слот проходит "
         f"одна. Повторное чтение из кеша не обращается к базе и быстрее: {n(SLA['nocache']['med_ms'])} → "
         f"{n(SLA['warm']['med_ms'])} мс для сетки всех специалистов. Но в смешанном профиле кеш попадает "
         "лишь в одном поиске из десяти, потому что записи сбрасывают сетку дат чаще, чем её перечитывают.")
cur.para(f"Разница между версиями видна начиная с малых ступеней и резко — с 32 запросов в секунду: там "
         f"исходная версия уже за порогом, а новая держит p95 {n(at(MA, 32)['p95'])} мс. Допустимая "
         f"интенсивность смешанного профиля выросла с {mb_ok['rate']} до {ma_ok['rate']} запросов в секунду, "
         f"сводки — с {hb_ok['rate']} до {ha_ok['rate']}. Теперь сводку ограничивает процессор базы "
         f"({n(DIAG_H['db'])} % на 64 сводках в секунду при {n(DIAG_H['app'])} % у приложения), а смешанный "
         "профиль — единственный процесс приложения: пул выдан целиком при свободных ядрах, в профиле на первом "
         "месте рендер журнала. Следующие шаги — несколько процессов uvicorn и отключение проверки шаблонов на "
         "каждый запрос, а для сводки — хранить итоги, а не считать их по всей таблице на каждый вызов.")

doc.save(OUT)
print("ok", OUT)
