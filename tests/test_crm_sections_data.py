"""Блок 89. CRM — разделы, у которых раньше проверялось только открытие: данные экрана = API.

Снято 28.12.2026 (BORD QA), всё только на чтение:
- «Маркетинг» → «Карта» (/admin/crm/map): GET /map/ {clients, …}; в шапке «Работают / В работе / Партнёры /
  Не на карте»; тайлы Leaflet;
- «Реестр сделок» (/admin/crm/deal-registry): GET /deals-registry/ (период — текущий год, 50 на страницу),
  «Создать / Создать на основании / Печать / Excel / Колонки»;
- «Магазин» (плагин ecom_catalog): подключённые магазины GET /ecom/sites, поиск «Что найдёт бот», каталог;
- «Объекты» и «Подбор» (плагин objects): GET /objects/; подбор — «Объект → клиенты» / «Клиент → объекты»;
- «Справочники» (плагин booking): «Позиции / Категории», GET /pos/items;
- «Сертификаты» (плагин certificates): «Рецепция / Журнал / Настройки», поиск по коду с карточки;
- «Офис звонков»: GET /call-office/live {totals}; «Переезд в BORD»: GET /migration/sources (прогон не запускаем);
- «Нагрузка» (плагин projects): /admin/crm/projects/workload;
- у «Входящих» в меню вложенные пункты («Раскрыть»): «Журнал звонков», «Все переписки», «Мессенджеры».
Плагины здесь не включаем: раздел выключенного плагина пропускается.
"""
import re

import pytest
from playwright.sync_api import Page, expect

from helpers.crm import crm_get, menu_link, open_crm, rail_groups
from helpers.rail import open_group

pytestmark = pytest.mark.requires_auth


def main(page: Page):
    return page.locator("main").first


def header(page: Page):
    return page.locator("header:visible").first


def need_plugin(page: Page, key: str):
    plugins = {p["plugin_key"]: p["is_enabled"] for p in crm_get(page, "/plugins/").json()}
    if not plugins.get(key):
        pytest.skip(f"плагин {key} в BORD QA выключен")


def open_with(page: Page, path: str, api: str):
    """Открыть раздел и вернуть JSON первого ответа api, на котором экран нарисован."""
    with page.expect_response(lambda r: r.url.split("?")[0].endswith(f"/api/crm{api}")
                              and r.request.method == "GET") as resp:
        open_crm(page, path)
    assert resp.value.ok, f"{api} → {resp.value.status}"
    return resp.value.json()


# Кейс: Карта клиентов — карта нарисована, число клиентов в шапке = /map/
def test_map_matches_api(auth_page: Page):
    data = open_with(auth_page, "/admin/crm/map", "/map/")
    expect(main(auth_page).locator(".leaflet-container")).to_be_visible()
    expect(header(auth_page)).to_contain_text(re.compile(rf"Карта\s*{len(data['clients'])}\b"))
    working = sum(c["status"] == "in_progress" for c in data["clients"])
    expect(header(auth_page)).to_contain_text(re.compile(rf"В работе\s*·\s*{working}\b"))


# Кейс: Реестр сделок — строки и порядок = /deals-registry/, счётчик в шапке = total
def test_deal_registry_matches_api(auth_page: Page):
    data = open_with(auth_page, "/admin/crm/deal-registry", "/deals-registry/")
    rows = main(auth_page).locator("tbody tr").filter(has_text=re.compile(r"D-\d+"))
    expect(rows).to_have_count(len(data["items"]))
    for row, deal in list(zip(rows.all(), data["items"]))[:15]:
        expect(row).to_contain_text(deal["number"])
        expect(row).to_contain_text(deal["status_name"])
    expect(header(auth_page)).to_contain_text(re.compile(rf"Реестр сделок\s*{data['total']}\b"))
    for name in ("Создать", "Печать", "Excel", "Колонки"):
        expect(auth_page.get_by_role("button", name=name, exact=True).first).to_be_visible()


# Кейс: Магазин — подключённые магазины ECOM = /ecom/sites, есть поиск «Что найдёт бот»
def test_shop_sites_match_api(auth_page: Page):
    need_plugin(auth_page, "ecom_catalog")
    sites = open_with(auth_page, "/admin/crm/shop", "/ecom/sites")["items"]
    for site in sites:
        expect(main(auth_page).get_by_text(site["title"], exact=True).first).to_be_visible(timeout=15_000)
    expect(header(auth_page).get_by_role("button", name="Подключить магазин")).to_be_visible()
    if sites:
        expect(main(auth_page).get_by_text("Что найдёт бот").first).to_be_visible()


# Кейс: Объекты — список и счётчик = /objects/
def test_objects_match_api(auth_page: Page):
    need_plugin(auth_page, "objects")
    data = open_with(auth_page, "/admin/crm/objects", "/objects/")
    expect(header(auth_page)).to_contain_text(re.compile(rf"Объекты\s*{data['total']}\b"))
    for obj in data["items"][:10]:
        row = main(auth_page).locator("tbody tr").filter(has_text=obj["title"]).first
        expect(row).to_contain_text(obj["status"])
    expect(header(auth_page).get_by_role("button", name="Новый объект")).to_be_visible()


# Кейс: Подбор — оба направления, объекты = API
def test_matching_modes(auth_page: Page):
    need_plugin(auth_page, "objects")
    data = open_with(auth_page, "/admin/crm/objects/matching", "/objects/")
    for name in ("Объект → клиенты", "Клиент → объекты"):
        expect(auth_page.get_by_role("button", name=name, exact=True)).to_be_visible()
    if data["items"]:
        expect(main(auth_page)).to_contain_text(data["items"][0]["title"])
        expect(main(auth_page)).to_contain_text("Подходящие клиенты")


# Кейс: Справочники — «Позиции» и «Категории», неразобранные позиции = /pos/items
def test_catalog_positions(auth_page: Page):
    need_plugin(auth_page, "booking")
    data = open_with(auth_page, "/admin/crm/catalog", "/pos/items")
    for name in ("Позиции", "Категории", "Не разобрано", "Разобрано"):
        expect(auth_page.get_by_role("button", name=re.compile(rf"^{name}"))).to_be_visible()
    if not data["total"]:
        expect(main(auth_page)).to_contain_text("Всё разобрано")


# Кейс: Сертификаты — вкладки и поиск: несуществующий код не находит сертификат
def test_certificates_unknown_code(auth_page: Page):
    need_plugin(auth_page, "certificates")
    open_crm(auth_page, "/admin/crm/booking/certificates")
    for name in ("Рецепция", "Журнал", "Настройки"):
        expect(auth_page.get_by_role("button", name=name, exact=True)).to_be_visible()
    main(auth_page).locator("input").first.fill("QA-NO-SUCH-CODE")
    main(auth_page).get_by_role("button", name="Найти", exact=True).click()
    expect(main(auth_page)).to_contain_text(re.compile("не найден", re.I))


# Кейс: Офис звонков — «принято» и «не перезвонили» = /call-office/live
def test_call_office_totals(auth_page: Page):
    totals = open_with(auth_page, "/admin/crm/office", "/call-office/live")["totals"]
    expect(header(auth_page)).to_contain_text(re.compile(rf"\b{totals['answered']}\s*принято"))
    expect(header(auth_page)).to_contain_text(re.compile(rf"\b{totals['missed_open']}\s*не перезвонили"))


# Кейс: Переезд в BORD — системы = /migration/sources, без доступа «Перенести» не запустить
def test_migration_sources(auth_page: Page):
    sources = open_with(auth_page, "/admin/crm/migration", "/migration/sources")["items"]
    for source in sources:
        expect(main(auth_page)).to_contain_text(source["title"])
    expect(main(auth_page)).to_contain_text("Сухой прогон (ничего не пишет)")
    expect(main(auth_page).get_by_role("button", name="Перенести", exact=True)).to_be_disabled()


# Кейс: Нагрузка по проектам открывается без ошибок
def test_workload_opens(auth_page: Page):
    need_plugin(auth_page, "projects")
    errors = []
    auth_page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if "/api/crm/" in r.url and r.status >= 500 else None)
    open_crm(auth_page, "/admin/crm/projects")
    menu_link(auth_page, "Нагрузка").click()
    expect(auth_page).to_have_url(re.compile(r"/admin/crm/projects/workload"))
    expect(auth_page).to_have_title(re.compile(r"Нагрузка · BORD CRM$"))
    auth_page.wait_for_timeout(1_500)  # поток событий CRM не затихает — ждём поздние ответы фиксированно
    assert not errors, errors


# Кейс: «Входящие» в меню раскрываются — «Журнал звонков», «Все переписки», «Мессенджеры»
def test_inbox_submenu(auth_page: Page):
    open_crm(auth_page)
    work = open_group(auth_page, rail_groups(auth_page).first)
    work.get_by_role("button", name="Раскрыть").first.click()
    for name, href in (("Журнал звонков", "/admin/telephony"), ("Все переписки", "/admin/crm/channels"),
                       ("Мессенджеры", "/admin/crm/inbox?type=messenger")):
        expect(work.locator(f"a[href='{href}']")).to_contain_text(name)
