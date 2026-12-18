# -*- coding: utf-8 -*-
"""Курсовая работа по ОКСП: три отчёта ДЗ, сведённые в шаблон кафедры.

Содержимое разделов переносится из готовых отчётов ДЗ 1–3 (текст, таблицы, рисунки, листинги) без
перепечатки. Рисунки, таблицы и листинги нумеруются по главам (1.3, 2.4, …), ссылки в тексте
переводятся на новые номера; ссылки на методички не меняются.
"""
import copy
import io
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

TEMPLATE = "ОКСП. Шаблон курсовой работы.docx"
OUT = "Курсовая работа. Симонов К. В.docx"
SRC = {1: "Отчёт. ДЗ 1. Симонов К. В.docx", 2: "Отчёт. ДЗ 2. Симонов К. В.docx", 3: "Отчёт. ДЗ 3. Симонов К. В.docx"}

doc = Document(TEMPLATE)

# ---------------------------------------------------------------- титул и задание
t0 = doc.tables[0]


def put(cell, text):
    p = cell.paragraphs[0] if cell.paragraphs else cell.add_paragraph()
    for r in p.runs[1:]:
        r._r.getparent().remove(r._r)
    if p.runs:
        p.runs[0].text = text
    else:
        p.add_run(text)


def sdt_fill(sdt, text):
    """Заполнить поле-подсказку шаблона текстом и снять само поле (содержимое остаётся на месте)."""
    content = sdt.find(qn("w:sdtContent"))
    runs = list(content.iter(qn("w:r")))
    for r in runs[1:]:
        r.getparent().remove(r)
    r = runs[0]
    rpr = r.find(qn("w:rPr"))
    if rpr is not None:
        for tag in ("w:highlight", "w:rStyle", "w:shd"):
            e = rpr.find(qn(tag))
            if e is not None:
                rpr.remove(e)
    ts = list(r.iter(qn("w:t")))
    ts[0].text = text
    ts[0].set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    for t in ts[1:]:
        t.getparent().remove(t)
    parent = sdt.getparent()
    for ch in list(content):
        sdt.addprevious(ch)
    parent.remove(sdt)


SDT = list(doc.element.body.iter(qn("w:sdt")))
FILL = {0: "1", 1: "Симонов К. В.", 2: "1", 3: " Симонову Константину Владиславовичу"}
for i, sdt in enumerate(SDT):
    if i in FILL:
        sdt_fill(sdt, FILL[i])
HINTS = [s for s in SDT if s.getparent() is not None and s.getparent().tag == qn("w:body")]  # убрать после переноса


# ---------------------------------------------------------------- перенос из отчётов
def label(text):
    return [p for p in doc.paragraphs if p.text.strip() == text][0]


def heading1(d, start):
    return [p for p in d.paragraphs if p.style.name == "Heading 1" and p.text.strip().startswith(start)][0]


def body_between(d, start_el, stop_el):
    """Элементы тела после start_el и до stop_el (не включая), без sectPr."""
    out, el = [], start_el.getnext()
    while el is not None and el is not stop_el:
        if el.tag != qn("w:sectPr"):
            out.append(el)
        el = el.getnext()
    return out


REF = re.compile(r"(?P<w>[Тт]аблиц\w*|[Рр]исун\w*|[Лл]истинг\w*)\s+(?P<a>\d+)"
                 r"(?:(?P<sep>\s*[–-]\s*|\s+и\s+)(?P<b>\d+))?(?![.,]\d)")


def num(word, n, k):
    """Новый номер: таблица 1 отчётов ДЗ 1–2 («Вариант и стенд») заменена таблицей В.1 введения,
    поэтому остальные их таблицы сдвигаются на единицу."""
    n = int(n)
    if word.lower().startswith("таблиц") and k in (1, 2):
        return "В.1" if n == 1 else f"{k}.{n - 1}"
    return f"{k}.{n}"


def renumber_text(s, k):
    """Таблица 3 → Таблица k.3, «рисунки 3 и 4» → «рисунки k.3 и k.4»; подразделы — по главе."""
    s = REF.sub(lambda m: f"{m['w']} {num(m['w'], m['a'], k)}" +
                (f"{m['sep']}{num(m['w'], m['b'], k)}" if m["b"] else ""), s)
    if k == 2:  # подразделы отчёта ДЗ 2: 3.1 → 2.3.1 (кроме ссылок на методичку)
        s = re.sub(r"(подраздел\w*)\s+(\d\.\d)(?!\s+методички)", rf"\1 {k}.\2", s)
    if k == 3:  # «раздел 3» отчёта ДЗ 3 — подраздел 3.3 курсовой
        s = re.sub(r"\bраздел(а|е|)\s+(\d)\b(?!\.)", lambda m: f"подраздел{m[1]} 3.{m[2]}", s)
    s = s.replace("Цель работы достигнута", "Цель этапа достигнута")
    return s


def fix_runs(el, k):
    """Перенумерация по абзацам: номер может быть разбит на несколько фрагментов текста."""
    paras = [el] if el.tag == qn("w:p") else list(el.iter(qn("w:p")))
    for p in paras:
        ts = [t for t in p.iter(qn("w:t"))]
        full = "".join(t.text or "" for t in ts)
        new = renumber_text(full, k)
        if new == full:
            continue
        # сначала пробуем по фрагментам — так сохраняется оформление
        for t in ts:
            if t.text:
                t.text = renumber_text(t.text, k)
        if "".join(t.text or "" for t in ts) != new:  # номер был разбит между фрагментами
            ts[0].text = new
            ts[0].set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            for t in ts[1:]:
                t.text = ""


def copy_images(el, src_doc):
    for blip in el.iter(qn("a:blip")):
        rid = blip.get(qn("r:embed"))
        if not rid:
            continue
        blob = src_doc.part.related_parts[rid].blob
        new_rid, _ = doc.part.get_or_add_image(io.BytesIO(blob))
        blip.set(qn("r:embed"), new_rid)


def sub_title(text):
    """Подзаголовок третьего уровня в том же виде, что подразделы шаблона (жирный «Текст записки»)."""
    p = doc.add_paragraph(style="Текст записки")
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(6)
    r = p.add_run(text)
    r.bold = True
    return p._p


def borders(tbl):
    pr = tbl.find(qn("w:tblPr"))
    b = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "4"); e.set(qn("w:color"), "000000")
        b.append(e)
    old = pr.find(qn("w:tblBorders"))
    if old is not None:
        pr.remove(old)
    pr.append(b)


def transfer(k, src_doc, elements, anchor_el, sub_prefix):
    """Скопировать элементы отчёта ДЗ k после anchor_el; Heading 2 отчёта → «k.x.y Название»."""
    cur = anchor_el
    names = {s.style_id: s.name for s in src_doc.styles}
    for el in elements:
        if el.tag == qn("w:p"):
            style = el.find(qn("w:pPr") + "/" + qn("w:pStyle"))
            sid = style.get(qn("w:val")) if style is not None else ""
            if names.get(sid) == "Heading 2":
                text = "".join(t.text or "" for t in el.iter(qn("w:t")))
                m = re.match(r"(\d+)\.(\d+)\s+(.*)", text)
                new = sub_title(f"{sub_prefix}.{m[2]} {m[3]}" if m else text)
                cur.addnext(new); cur = new
                continue
        new = copy.deepcopy(el)
        fix_runs(new, k)
        copy_images(new, src_doc)
        if new.tag == qn("w:tbl"):
            borders(new)
        cur.addnext(new); cur = new
        # в отчёте ДЗ 1 рисунки были без подписей — подписываем их здесь
        if k == 1 and new.tag == qn("w:p") and list(new.iter(qn("a:blip"))):
            cap = DZ1_FIG.pop(0)
            p = doc.add_paragraph(style="Текст записки")
            p.paragraph_format.first_line_indent = Cm(0)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.add_run(cap)
            cur.addnext(p._p); cur = p._p
    return cur


DZ1_FIG = ["Рисунок 1.1 – Экраны сервиса: журнал записей, карточка записи и сводка",
           "Рисунок 1.2 – Результат запуска модульных тестов",
           "Рисунок 1.3 – Время ответа операций на малом и рабочем наполнении (p50 и p95)",
           "Рисунок 1.4 – Разложение времени операций между базой данных и кодом приложения"]


def h1_elements(d, start):
    h = heading1(d, start)._p
    nxt = h.getnext()
    while nxt is not None and not (nxt.tag == qn("w:p") and nxt.find(qn("w:pPr") + "/" + qn("w:pStyle")) is not None
                                   and nxt.find(qn("w:pPr") + "/" + qn("w:pStyle")).get(qn("w:val")) in ("Heading1", "1")):
        nxt = nxt.getnext()
    return body_between(d, h, nxt)


PLAN = {
    1: [("1.1 Сервис, стенд и данные", "1 Сервис", "1.1"), ("1.2 Измерения", "2 Измерения", "1.2"),
        ("1.3 Гипотезы об узких местах", "3 Гипотезы", "1.3"), ("Выводы по первому этапу", "ЗАКЛЮЧЕНИЕ", "1.4")],
    2: [("2.1 Профиль нагрузки и тест", "1 Профиль", "2.1"), ("2.2 Результаты испытаний", "2 Испытания", "2.2"),
        ("2.3 Ресурсы и профиль", "3 Ресурсы", "2.3"), ("2.4 Направление оптимизации", "4 Гипотезы", "2.4"),
        ("Выводы по второму этапу", "ЗАКЛЮЧЕНИЕ", "2.5")],
    3: [("3.1 Исходные данные и гипотеза", "1 Исходные", "3.1"), ("3.2 Работа с базой данных", "2 Работа", "3.2"),
        ("3.3 Приём оптимизации по варианту", "3 Приём", "3.3"),
        ("3.4 Сравнение производительности до и после оптимизации", "4 Сравнение", "3.4")],
}

srcs = {k: Document(f) for k, f in SRC.items()}
for k, items in PLAN.items():
    for lab, h1, prefix in items:
        anchor = [p for p in doc.paragraphs if p.text.strip().startswith(lab[:30])][0]
        transfer(k, srcs[k], h1_elements(srcs[k], h1), anchor._p, prefix)


# ---------------------------------------------------------------- введение: вариант и репозиторий
def para(text, after, bold=False, indent=True):
    p = doc.add_paragraph(style="Текст записки")
    if not indent:
        p.paragraph_format.first_line_indent = Cm(0)
    r = p.add_run(text); r.bold = bold
    after.addnext(p._p)
    return p._p


anchor = label("Индивидуальный вариант и репозиторий")._p
cur = para("Работа выполнена по варианту 3 «Запись на приём к специалисту». Сервис записывает пациентов к "
           "врачам-специалистам: поиск свободных слотов нужной длительности, запись без наложений, журнал записей, "
           "карточка записи с отменой и сводка загрузки специалистов и доли отмен. Запись отклоняется, если слот "
           "занят (409) или короче нормы услуги (400). Три этапа работы соответствуют трём домашним заданиям: "
           "глава 1 — ДЗ № 1, глава 2 — ДЗ № 2, глава 3 — ДЗ № 3.", anchor)
cap = para("Таблица В.1 – Вариант и стенд", cur, indent=False)
rows = [("Параметр", "Значение"),
        ("Вариант и предметная область", "Вариант 3 — «Запись на приём к специалисту»"),
        ("Личный префикс", "konstantin_simonov"),
        ("Репозиторий", "github.com/Rubbeard/ksp_opt (инструкция — README.md)"),
        ("Серверная часть", "Python 3.11, FastAPI, Uvicorn, asyncpg; PostgreSQL 16 с pg_stat_statements; "
                            "Redis 7 — кеш сетки слотов (этап 3)"),
        ("Инструменты", "k6 v0.55.0 (grafana/k6), py-spy 0.4.4, Docker Desktop (WSL2)"),
        ("Версии кода", "этап 1 — f3f42d8; этап 2 — af21bcf; этап 3 — d507628, исправление сортировки "
                        "сетки слотов — 9372e7c")]
tb = doc.add_table(rows=len(rows), cols=2)
tb.style = doc.styles["Table Grid"]
for i, (a, b) in enumerate(rows):
    for j, v in enumerate((a, b)):
        c = tb.cell(i, j); c.width = Cm(5.0 if j == 0 else 12.0)
        p = c.paragraphs[0]; p.paragraph_format.first_line_indent = Cm(0)
        r = p.add_run(v); r.font.size = Pt(11); r.bold = i == 0
cap.addnext(tb._tbl)
para("", tb._tbl)

# ---------------------------------------------------------------- заключение
# по подсказке шаблона — текст заключения ДЗ 3 целиком
z = [p for p in doc.paragraphs if p.style.name == "Heading 1" and p.text.strip() == "ЗАКЛЮЧЕНИЕ"][0]._p
transfer(3, srcs[3], h1_elements(srcs[3], "ЗАКЛЮЧЕНИЕ"), z, "3.5")

# поля-подсказки шаблона («Вставить …») больше не нужны
for s in HINTS:
    s.getparent().remove(s)
doc.save(OUT)
print("ok", OUT)
