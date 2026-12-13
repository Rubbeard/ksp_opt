"""Снимки интерфейсов для отчёта ДЗ 3 (Playwright, настоящий браузер Chromium).

    python load/dz3_screens.py book    # страница записи: до брони, после брони, после отмены
    python load/dz3_screens.py cache   # redis-commander: ключ сетки и значение
"""
import json
import sys
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://localhost:20003"
UI = "http://localhost:23003"
OUT = Path("figures_dz3"); OUT.mkdir(exist_ok=True)
DAY, SERVICE = "2026-11-20", 2


def api_token():
    req = urllib.request.Request(f"{BASE}/api/login", method="POST", headers={"Content-Type": "application/json"},
                                 data=json.dumps({"username": "konstantin_simonov", "password": "secret123"}).encode())
    return json.load(urllib.request.urlopen(req))["token"]


def first_specialist():
    req = urllib.request.Request(f"{BASE}/slots/available?service_id={SERVICE}&date={DAY}",
                                 headers={"Authorization": f"Bearer {api_token()}"})
    return json.load(urllib.request.urlopen(req))["available_slots"][0]["specialist_id"]


def book(page):
    spec = first_specialist()
    url = f"{BASE}/book?service_id={SERVICE}&date={DAY}&specialist_id={spec}"
    page.goto(f"{BASE}/login")
    page.fill("input[name=username]", "konstantin_simonov")
    page.fill("input[name=password]", "secret123")
    page.click("button[type=submit]")
    page.wait_for_load_state()
    page.goto(url)
    page.screenshot(path=OUT / "book_1_before.png", full_page=True)
    row = page.locator("tbody tr").first
    slot_text = row.locator("td").nth(2).inner_text()
    print("слот:", slot_text, "специалист", spec)
    row.locator("button").click()
    page.fill("input[name=client_name]", "konstantin_simonov Проверка кеша")
    page.fill("input[name=client_phone]", "+7 (900) 000-00-00")
    page.click("#bookingModal button[type=submit]")
    page.wait_for_load_state()
    card_url = page.url
    print("карточка:", card_url)
    page.screenshot(path=OUT / "book_2_card.png", full_page=True)
    page.goto(url)
    page.screenshot(path=OUT / "book_3_after_booking.png", full_page=True)
    page.goto(card_url)
    page.once("dialog", lambda d: d.accept())
    page.locator("form[action$='/cancel'] button").click()
    page.wait_for_load_state()
    page.screenshot(path=OUT / "book_4_card_cancelled.png", full_page=True)
    page.goto(url)
    page.screenshot(path=OUT / "book_5_after_cancel.png", full_page=True)
    (OUT / "book_info.json").write_text(json.dumps({"slot": slot_text, "specialist_id": spec, "card": card_url,
                                                    "url": url}, ensure_ascii=False), encoding="utf-8")


def cache(page):
    info = json.loads((OUT / "book_info.json").read_text(encoding="utf-8"))
    # открыть ту же сетку, чтобы она оказалась в кеше
    req = urllib.request.Request(f"{BASE}/slots/available?service_id={SERVICE}&date={DAY}"
                                 f"&specialist_id={info['specialist_id']}",
                                 headers={"Authorization": f"Bearer {api_token()}"})
    urllib.request.urlopen(req).read()
    page.goto(UI)
    page.wait_for_timeout(2000)
    # дерево ключей redis-commander делит ключ по «:» — раскрываем папки по пути ключа
    ver = urllib.request.urlopen(urllib.request.Request(f"{BASE}/healthz")).read()  # noqa: прогрев
    import subprocess
    v = subprocess.run(["docker", "exec", "konstantin_simonov_cache", "redis-cli", "GET",
                        f"konstantin_simonov:slots:ver:{DAY}"], capture_output=True, text=True).stdout.strip() or "0"
    for seg in ["konstantin_simonov", "slots", f"d={DAY}", f"v={v}", f"svc={SERVICE}"]:
        anchor = page.locator("a.jstree-anchor").filter(has_text=f"{seg}:*").first
        anchor.locator("xpath=..").locator("> i.jstree-ocl").click()
        page.wait_for_timeout(800)
    page.locator("a.jstree-anchor").filter(has_text=f"spec={info['specialist_id']}").first.click()
    page.wait_for_timeout(2000)
    page.screenshot(path=OUT / "cache_1_key.png", full_page=True)
    print(page.locator("a.jstree-anchor").all_inner_texts())


with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1280, "height": 800})
    {"book": book, "cache": cache}[sys.argv[1]](page)
    b.close()
