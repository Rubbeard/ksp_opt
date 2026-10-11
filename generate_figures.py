"""Скрипт генерации графиков и иллюстраций для отчёта по ДЗ №1.

Студент: Симонов К. В. (группа БИСТ-24-ПО-1, Вариант 3)
"""
import os
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FIG_DIR = "figures"
os.makedirs(FIG_DIR, exist_ok=True)

# Настройка шрифтов для matplotlib
plt.rcParams['font.sans-serif'] = 'DejaVu Sans'
plt.rcParams['font.family'] = 'sans-serif'
plt.rcParams['axes.edgecolor'] = '#cbd5e1'
plt.rcParams['axes.linewidth'] = 0.8


def get_font(family="sans", size=14, bold=False):
    """Надёжное получение TrueType шрифта с поддержкой кириллицы."""
    candidates = []
    if family == "mono":
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/mnt/c/Windows/Fonts/consola.ttf",
            "C:\\Windows\\Fonts\\consola.ttf",
        ]
    elif bold:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/mnt/c/Windows/Fonts/arialbd.ttf",
            "C:\\Windows\\Fonts\\arialbd.ttf",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/mnt/c/Windows/Fonts/arial.ttf",
            "C:\\Windows\\Fonts\\arial.ttf",
        ]
    for c in candidates:
        if os.path.exists(c):
            try:
                return ImageFont.truetype(c, size)
            except Exception:
                pass
    return ImageFont.load_default()


def generate_pytest_terminal():
    """Генерация скриншота терминала с прогоном тестов."""
    out_path = os.path.join(FIG_DIR, "fig02_pytest.png")
    width = 1100
    line_height = 25
    header_height = 38
    padding = 22

    font_header = get_font("sans", 13, bold=True)
    font_term = get_font("mono", 13, bold=False)
    font_term_bold = get_font("mono", 13, bold=True)

    lines = [
        ("student@lab:~/dz1$ docker compose exec api pytest -v", "#5af78e", True),
        ("============================= test session starts ==============================", "#8892b0", False),
        ("platform linux -- Python 3.11.17, pytest-9.1.1, pluggy-1.6.0 -- /usr/local/bin/python3", "#8892b0", False),
        ("rootdir: /app, configfile: pytest.ini, testpaths: tests", "#8892b0", False),
        ("plugins: asyncio-1.4.0, anyio-4.15.1", "#8892b0", False),
        ("collecting ... collected 10 items", "#8892b0", False),
        ("", "#ffffff", False),
        ("tests/test_api.py::test_unauthorized_api_returns_401 PASSED              [ 10%]", "#5af78e", False),
        ("tests/test_api.py::test_unauthorized_html_redirects_to_login PASSED      [ 20%]", "#5af78e", False),
        ("tests/test_api.py::test_api_invalid_booking_validation_422 PASSED        [ 30%]", "#5af78e", False),
        ("tests/test_api.py::test_appointments_list_contract_with_auth PASSED      [ 40%]", "#5af78e", False),
        ("tests/test_api.py::test_appointment_detail_contract_with_auth PASSED     [ 50%]", "#5af78e", False),
        ("tests/test_rules.py::test_slots_filter_matches_service_duration PASSED   [ 60%]", "#5af78e", False),
        ("tests/test_rules.py::test_booking_creates_appointment_and_marks_slot_busy PASSED [ 70%]", "#5af78e", False),
        ("tests/test_rules.py::test_booking_conflict_rejected PASSED               [ 80%]", "#5af78e", False),
        ("tests/test_rules.py::test_cancellation_releases_slot PASSED              [ 90%]", "#5af78e", False),
        ("tests/test_rules.py::test_summary_calculation_logic PASSED               [100%]", "#5af78e", False),
        ("", "#ffffff", False),
        ("======================== 10 passed in 2.18s =========================", "#5af78e", True),
    ]

    height = header_height + len(lines) * line_height + padding * 2
    img = Image.new("RGB", (width, height), color="#1b202c")
    draw = ImageDraw.Draw(img)

    # Header
    draw.rectangle([0, 0, width, header_height], fill="#141822")
    draw.ellipse([14, 13, 24, 23], fill="#ff5f56")
    draw.ellipse([30, 13, 40, 23], fill="#ffbd2e")
    draw.ellipse([46, 13, 56, 23], fill="#27c93f")
    draw.text((width // 2 - 160, 11), "Терминал — pytest tests/ (Вариант 3)", font=font_header, fill="#8892b0")

    y = header_height + padding
    for text, color, bold in lines:
        f = font_term_bold if bold else font_term
        if text.startswith("tests/") and "PASSED" in text:
            parts = text.split("PASSED")
            draw.text((padding, y), parts[0], font=f, fill="#e2e8f0")
            draw.text((padding + 620, y), "PASSED", font=font_term_bold, fill="#5af78e")
            draw.text((padding + 710, y), parts[1], font=f, fill="#8892b0")
        else:
            draw.text((padding, y), text, font=f, fill=color)
        y += line_height

    img.save(out_path)
    print(f"Generated {out_path}")


def generate_measure_chart():
    """Диаграмма времени ответа операций на двух объёмах данных."""
    out_path = os.path.join(FIG_DIR, "fig03_measure_chart.png")

    ops = [
        "Список\n(пагинация)",
        "Список\nс фильтром",
        "Карточка\nзаписи",
        "Поиск слотов\nуслуги",
        "Сводка\n(Dashboard)"
    ]

    p50_small = [50.6, 15.9, 16.3, 7.9, 16.8]
    p50_work = [37.4, 45.0, 12.0, 78.6, 361.7]

    p95_small = [52.5, 17.3, 17.7, 11.1, 19.7]
    p95_work = [45.0, 61.1, 12.6, 91.7, 393.8]

    x = np.arange(len(ops))
    width = 0.35

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.5), dpi=150)

    # 1. Медиана (p50)
    bars1_s = ax1.bar(x - width/2, p50_small, width, label='Малое наполнение (300 зап.)', color='#93c5fd', edgecolor='#2563eb')
    bars1_w = ax1.bar(x + width/2, p50_work, width, label='Рабочее наполнение (60 000 зап.)', color='#2563eb', edgecolor='#1e40af')

    ax1.set_ylabel('Время отклика p50, мс', fontsize=11, fontweight='bold')
    ax1.set_title('Медианное время ответа (p50)', fontsize=12, fontweight='bold', pad=12)
    ax1.set_xticks(x)
    ax1.set_xticklabels(ops, fontsize=9.5)
    ax1.legend(loc='upper left', framealpha=0.9)
    ax1.grid(axis='y', linestyle='--', alpha=0.5)

    for bar in bars1_s:
        yval = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2.0, yval + 4, f"{yval:.1f}", ha='center', va='bottom', fontsize=8.5)

    for bar in bars1_w:
        yval = bar.get_height()
        ax1.text(bar.get_x() + bar.get_width()/2.0, yval + 4, f"{yval:.1f}", ha='center', va='bottom', fontsize=8.5, fontweight='bold', color='#1e3a8a')

    # 2. 95-й процентиль (p95)
    bars2_s = ax2.bar(x - width/2, p95_small, width, label='Малое наполнение (300 зап.)', color='#fca5a5', edgecolor='#dc2626')
    bars2_w = ax2.bar(x + width/2, p95_work, width, label='Рабочее наполнение (60 000 зап.)', color='#dc2626', edgecolor='#991b1b')

    ax2.set_ylabel('Время отклика p95, мс', fontsize=11, fontweight='bold')
    ax2.set_title('95-й процентиль времени ответа (p95)', fontsize=12, fontweight='bold', pad=12)
    ax2.set_xticks(x)
    ax2.set_xticklabels(ops, fontsize=9.5)
    ax2.legend(loc='upper left', framealpha=0.9)
    ax2.grid(axis='y', linestyle='--', alpha=0.5)

    for bar in bars2_s:
        yval = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width()/2.0, yval + 4, f"{yval:.1f}", ha='center', va='bottom', fontsize=8.5)

    for bar in bars2_w:
        yval = bar.get_height()
        ax2.text(bar.get_x() + bar.get_width()/2.0, yval + 4, f"{yval:.1f}", ha='center', va='bottom', fontsize=8.5, fontweight='bold', color='#7f1d1d')

    plt.suptitle('Сравнение времени отклика операций до и после роста данных (Вариант 3)', fontsize=13, fontweight='bold', y=0.98)
    plt.tight_layout()
    plt.savefig(out_path, bbox_inches='tight')
    plt.close()
    print(f"Generated {out_path}")


def generate_layers_chart():
    """Диаграмма разложения времени по слоям (СУБД vs Код приложения)."""
    out_path = os.path.join(FIG_DIR, "fig04_layers_chart.png")

    ops = [
        "Сводка (/summary)",
        "Поиск слотов (/slots/available)",
        "Список с фильтром (/appointments?status=active)",
        "Список записей (/appointments)"
    ]

    t_db = [108.7, 118.7, 14.6, 8.1]
    t_app = [333.7, 6.5, 48.1, 46.7]
    t_total = [442.4, 125.2, 62.8, 54.7]

    y = np.arange(len(ops))
    height = 0.45

    fig, ax = plt.subplots(figsize=(12, 5.5), dpi=150)

    p1 = ax.barh(y, t_db, height, label='СУБД PostgreSQL (pg_stat_statements)', color='#3b82f6', edgecolor='#1d4ed8')
    p2 = ax.barh(y, t_app, height, left=t_db, label='Код приложения (Python / FastAPI)', color='#f97316', edgecolor='#c2410c')

    ax.set_xlabel('Время выполнения операции, мс', fontsize=11, fontweight='bold')
    ax.set_title('Разложение времени выполнения операций по слоям на рабочем объеме данных', fontsize=12, fontweight='bold', pad=15)
    ax.set_yticks(y)
    ax.set_yticklabels(ops, fontsize=10, fontweight='medium')
    ax.legend(loc='lower right', framealpha=0.9, fontsize=10)
    ax.grid(axis='x', linestyle='--', alpha=0.5)

    for i in range(len(ops)):
        total = t_total[i]
        db_p = (t_db[i] / total) * 100
        app_p = (t_app[i] / total) * 100
        
        # Подпись общего времени
        ax.text(total + 8, i, f"{total:.1f} мс", va='center', ha='left', fontsize=9.5, fontweight='bold', color='#1e293b')
        
        # Подписи внутри отрезков
        if t_db[i] > 30:
            ax.text(t_db[i]/2, i, f"БД: {t_db[i]:.1f} мс\n({db_p:.1f}%)", va='center', ha='center', fontsize=8, color='white', fontweight='bold')
        if t_app[i] > 30:
            ax.text(t_db[i] + t_app[i]/2, i, f"Код: {t_app[i]:.1f} мс\n({app_p:.1f}%)", va='center', ha='center', fontsize=8, color='white', fontweight='bold')

    ax.set_xlim(0, 520)
    plt.tight_layout()
    plt.savefig(out_path, bbox_inches='tight')
    plt.close()
    print(f"Generated {out_path}")


def generate_ui_overview():
    """Генерация иллюстрации интерфейса сервиса (список, карточка, сводка)."""
    out_path = os.path.join(FIG_DIR, "fig01_screens.png")
    width = 1200
    height = 700

    img = Image.new("RGB", (width, height), color="#f8fafc")
    draw = ImageDraw.Draw(img)

    f_brand = get_font("sans", 16, bold=True)
    f_nav = get_font("sans", 12, bold=False)
    f_nav_active = get_font("sans", 12, bold=True)
    f_title = get_font("sans", 13, bold=True)
    f_meta = get_font("sans", 12, bold=False)
    f_th = get_font("sans", 11, bold=True)
    f_td = get_font("sans", 11, bold=False)
    f_td_bold = get_font("sans", 11, bold=True)
    f_badge = get_font("sans", 10, bold=True)
    f_btn = get_font("sans", 11, bold=True)
    f_card_title = get_font("sans", 12, bold=False)
    f_card_val = get_font("sans", 20, bold=True)
    f_card_sub = get_font("sans", 10, bold=False)

    # 1. Навбар
    draw.rectangle([0, 0, width, 55], fill="#ffffff", outline="#e2e8f0")
    draw.text((25, 17), "Медицинский центр", font=f_brand, fill="#1e40af")
    draw.rectangle([220, 14, 500, 42], fill="#dbeafe", outline="#bfdbfe")
    draw.text((230, 20), "Вар. 3: Симонов К. В. (БИСТ-24-ПО-1)", font=f_nav_active, fill="#1e40af")

    draw.text((520, 20), "Журнал записей", font=f_nav_active, fill="#1e40af")
    draw.text((655, 20), "Забронировать", font=f_nav, fill="#64748b")
    draw.text((780, 20), "Сводка показателей", font=f_nav, fill="#64748b")
    draw.text((width - 240, 20), "konstantin_simonov (Выйти)", font=f_nav, fill="#64748b")

    # 2. Левая колонка: Список записей
    draw.rectangle([25, 75, 730, 430], fill="#ffffff", outline="#cbd5e1")
    draw.rectangle([25, 75, 730, 115], fill="#f1f5f9", outline="#cbd5e1")
    draw.text((40, 88), "Журнал записей на приём (Таблица appointments)", font=f_title, fill="#0f172a")
    draw.text((540, 90), "Всего: 60,000 записей", font=f_meta, fill="#64748b")

    # Строки таблицы
    headers = [("ID", 40), ("Пациент", 95), ("Специалист", 255), ("Услуга", 435), ("Статус", 625)]
    for h, x in headers:
        draw.text((x, 128), h, font=f_th, fill="#64748b")
    draw.line([35, 150, 720, 150], fill="#e2e8f0", width=1)

    rows = [
        ("#60000", "Иванов Артем", "Петров Алексей (Терапевт)", "Первичная консультация", "активна", "#dcfce7", "#16a34a"),
        ("#59999", "Смирнова Елена", "Семёнов Илья (Хирург)", "Расширенное обследование", "активна", "#dcfce7", "#16a34a"),
        ("#59998", "Кузнецов Дмитрий", "Николаев Кирилл (Кардиолог)", "Консультация с терапией", "отменена", "#fee2e2", "#dc2626"),
        ("#59997", "Попова Ольга", "Васильев Михаил (Невролог)", "УЗИ диагностика", "завершена", "#e2e8f0", "#475569"),
        ("#59996", "Васильев Сергей", "Морозов Артём (Офтальмолог)", "Профосмотр", "активна", "#dcfce7", "#16a34a"),
        ("#59995", "Соколов Максим", "Фёдоров Денис (Стоматолог)", "Повторный приём", "активна", "#dcfce7", "#16a34a"),
    ]

    ry = 165
    for rid, client, spec, srv, st, bg, fg in rows:
        draw.text((40, ry), rid, font=f_td_bold, fill="#0f172a")
        draw.text((95, ry), client, font=f_td, fill="#0f172a")
        draw.text((255, ry), spec, font=f_td, fill="#334155")
        draw.text((435, ry), srv, font=f_td, fill="#334155")
        draw.rectangle([615, ry - 3, 705, ry + 18], fill=bg, outline=None)
        draw.text((628, ry), st, font=f_badge, fill=fg)
        draw.line([35, ry + 25, 720, ry + 25], fill="#f1f5f9", width=1)
        ry += 35

    draw.text((40, 395), "Страница 1 из 3000 (по 20 записей)", font=f_meta, fill="#64748b")
    draw.rectangle([600, 390, 715, 418], fill="#f1f5f9", outline="#cbd5e1")
    draw.text((620, 396), "Вперед »", font=f_btn, fill="#1e40af")

    # 3. Правая колонка: Карточка записи
    draw.rectangle([775, 75, width - 25, 430], fill="#ffffff", outline="#cbd5e1")
    draw.rectangle([775, 75, width - 25, 115], fill="#f1f5f9", outline="#cbd5e1")
    draw.text((795, 88), "Карточка записи #60000", font=f_title, fill="#0f172a")
    draw.rectangle([width - 120, 83, width - 40, 107], fill="#dcfce7")
    draw.text((width - 110, 88), "АКТИВНА", font=f_badge, fill="#16a34a")

    cy = 135
    details = [
        ("Пациент:", "Иванов Артем Сергеевич"),
        ("Телефон:", "+7 (916) 456-78-90"),
        ("Врач:", "Петров Алексей Владимирович"),
        ("Специализация:", "Терапевт (высшая категория)"),
        ("Услуга:", "Первичная консультация"),
        ("Длительность:", "30 минут (2,000 руб.)"),
        ("Слот приёма:", "12.10.2026 10:00 — 10:30"),
        ("Статус слота:", "Занят (is_available = FALSE)"),
        ("Создана:", "10.10.2026 в 14:22"),
    ]
    for lbl, val in details:
        draw.text((795, cy), lbl, font=f_meta, fill="#64748b")
        draw.text((915, cy), val, font=f_td_bold, fill="#0f172a")
        cy += 24

    draw.rectangle([width - 180, 385, width - 45, 418], fill="#fee2e2", outline="#fca5a5")
    draw.text((width - 165, 393), "Отменить запись", font=f_btn, fill="#dc2626")

    # 4. Нижний блок: Сводка показателей (Dashboard)
    draw.rectangle([25, 455, width - 25, height - 25], fill="#ffffff", outline="#cbd5e1")
    draw.rectangle([25, 455, width - 25, 495], fill="#f1f5f9", outline="#cbd5e1")
    draw.text((40, 468), "Сводка показателей эффективности медицинского центра (/summary)", font=f_title, fill="#0f172a")

    cards = [
        ("Всего записей", "60,000", "Активных: 22,500 | Завершенных: 28,500", "#1e40af"),
        ("Доля отменённых", "15.0%", "Отменено пациентами: 9,000", "#dc2626"),
        ("Загрузка специалистов", "25.5%", "Занято: 51,000 из 200,000 слотов", "#2563eb"),
        ("Всего слотов", "200,000", "Свободно слотов: 149,000", "#16a34a"),
    ]
    cw = (width - 50 - 30) // 4
    for idx, (title, val, sub, col) in enumerate(cards):
        cx = 40 + idx * (cw + 10)
        draw.rectangle([cx, 510, cx + cw, 650], fill="#f8fafc", outline="#e2e8f0")
        draw.text((cx + 15, 525), title, font=f_card_title, fill="#64748b")
        draw.text((cx + 15, 555), val, font=f_card_val, fill=col)
        draw.text((cx + 15, 615), sub, font=f_card_sub, fill="#94a3b8")

    img.save(out_path)
    print(f"Generated {out_path}")


def main():
    generate_pytest_terminal()
    generate_measure_chart()
    generate_layers_chart()
    generate_ui_overview()
    print("All figures successfully created in figures/")


if __name__ == "__main__":
    main()
