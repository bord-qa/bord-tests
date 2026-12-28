"""Блок 20. CRM — вход и разделы: crm.bord.one/admin.

Снято 27.10.2026:
- вход только по SSO из app.bord.one (helpers/crm.py), в шапке организация
  «BORD QA · enterprise» и кнопка пользователя «maxim.turcan1»;
- меню — полоса групп слева (редизайн ~12.12, helpers/rail.py): Работа, Брони, Проекты и поддержка, Маркетинг
  (сразу ссылка), Настройка, Аналитика, Администрирование; пункты — в списке по клику. Пункты и группы плагинов
  видны, только когда плагин включён (expected_menu). «Классическое меню» внизу возвращает подписанную панель;
- заголовок вкладки — «<Раздел> · BORD CRM»;
- язык RU/RO/EN в шапке → PUT /api/crm/user-prefs/me {ui_lang} (хранится
  на сервере у пользователя, поэтому тест возвращает RU в любом исходе).
"""
import re

import pytest
from playwright.sync_api import Page, Response, expect

from helpers.crm import CRM, crm_get, crm_put, crm_title, menu_items, menu_link, open_crm

pytestmark = pytest.mark.requires_auth

# раздел → заголовок вкладки
SECTIONS = {
    "/admin/crm/deals": "Сделки",
    "/admin/crm/deal-registry": "Реестр сделок",  # с 12.2026, ядро
    "/admin/crm/contacts": "Клиенты",
    "/admin/crm/tasks": "Задачи",
    "/admin/calendar": "Календарь",
    "/admin/crm/processes": "Рабочие процессы",
    "/admin/crm/order-templates": "Шаблоны заказа",  # с 12.11, ядро (не плагин)
    "/admin/crm/automations": "Автоматизации",
    "/admin/crm/reports": "Отчёты",
    "/admin/crm/office": "Офис звонков",  # с 17.11
    "/admin/crm/time-report": "Отчёт по времени",
    "/admin/crm/monitoring": "Мониторинг",
    "/admin/crm/team": "Команда",
    "/admin/crm/settings": "Настройки",
    "/admin/crm/migration": "Переезд в BORD",  # с 12.2026, ядро
    "/admin/plugins": "Плагины",
}
BILLING = "https://app.bord.one/admin/subscription/billing"
DOCS = "https://help.bord.one/crm/"


def expected_menu(on: dict) -> dict[str, list[str]]:
    """Меню по группам: пункты ядра и включённых плагинов (плагины в BORD QA включают и другие люди)."""
    def pick(*entries):  # строка — пункт ядра, (плагин, пункт) — пункт плагина
        return [e if isinstance(e, str) else e[1] for e in entries if isinstance(e, str) or on.get(e[0])]

    groups = {
        "Работа": pick("Входящие", ("leads", "Лиды"), "Сделки", "Реестр сделок", ("ecom_catalog", "Магазин"), "Клиенты",
                       "Задачи", "Свободные задачи", "Календарь", ("objects", "Объекты"), ("objects", "Подбор")),
        "Брони": pick(("booking", "Бронирование"), ("certificates", "Сертификаты"), ("booking", "Цены"),
                      ("booking", "Заведения и залы")),
        "Проекты и поддержка": pick(("projects", "Проекты"), ("projects", "Нагрузка")),
        "Маркетинг": ["Маркетинг"],
        "Настройка": pick(("booking", "Справочники"), "Рабочие процессы", "Шаблоны заказа", "Автоматизации",
                          ("chat_bot", "Чат-бот")),
        "Аналитика": ["Отчёты", "Офис звонков", "Отчёт по времени", "Мониторинг"],
        "Администрирование": ["Оплата и подписки", "Команда", "Настройки", "Переезд в BORD", "Плагины", "Документация"],
    }
    return {group: names for group, names in groups.items() if names}


# Кейс: CRM открывается из сессии BORD с организацией BORD QA
@pytest.mark.smoke
def test_crm_opens_with_org(auth_page: Page):
    open_crm(auth_page)

    assert auth_page.url.startswith(CRM + "/admin"), f"увело на {auth_page.url}"
    expect(auth_page.locator("input[type=password]")).to_have_count(0)
    expect(auth_page.get_by_title("Организация: BORD QA", exact=False)).to_be_visible()
    me = crm_get(auth_page, "/user-prefs/me")
    assert me.ok, f"API CRM не пускает с токеном SSO: {me.status}"


# Кейс: Меню CRM — группы полосы слева и их пункты: ядро + включённые плагины; адреса разделов верные
def test_crm_menu(auth_page: Page):
    open_crm(auth_page)
    plugins = {p["plugin_key"]: p["is_enabled"] for p in crm_get(auth_page, "/plugins/").json()}

    menu = menu_items(auth_page)

    assert {group: [name for name, _ in links] for group, links in menu.items()} == expected_menu(plugins)
    hrefs = {name: href for links in menu.values() for name, href in links}
    assert {title: hrefs[title] for title in SECTIONS.values()} == {title: path for path, title in SECTIONS.items()}
    assert (hrefs["Документация"], hrefs["Оплата и подписки"]) == (DOCS, BILLING)


# Кейс: Раздел CRM открывается без ошибок API
@pytest.mark.parametrize("path", list(SECTIONS), ids=list(SECTIONS.values()))
def test_crm_section_opens(auth_page: Page, path):
    errors: list[str] = []

    def on_response(resp: Response):
        if "/api/" in resp.url and resp.status >= 500:
            errors.append(f"{resp.status} {resp.request.method} {resp.url}")

    auth_page.on("response", on_response)
    auth_page.goto(CRM + path)
    expect(auth_page).to_have_title(crm_title(f"{SECTIONS[path]} · BORD CRM"), timeout=20_000)
    # данные раздела догружаются после заголовка; поток событий не затихает,
    # поэтому ждём не тишины в сети, а фиксированное окно на поздние ответы
    auth_page.wait_for_timeout(2_500)

    assert not errors, "API ответил 5xx:\n" + "\n".join(errors)
    expect(auth_page.get_by_text("Ошибка 500")).to_have_count(0)


# Кейс: Переход по меню открывает раздел
def test_crm_menu_navigation(auth_page: Page):
    open_crm(auth_page, "/admin/crm/reports")

    menu_link(auth_page, "Клиенты").click()
    expect(auth_page).to_have_url(CRM + "/admin/crm/contacts")
    expect(auth_page).to_have_title(crm_title("Клиенты · BORD CRM"))
    menu_link(auth_page, "Задачи").click()
    expect(auth_page).to_have_url(CRM + "/admin/crm/tasks")


# Кейс: Язык интерфейса RU → EN → RU, выбор хранится у пользователя
def test_crm_language_switch(auth_page: Page):
    open_crm(auth_page, "/admin/crm/contacts")
    header = auth_page.locator("header:visible").first  # RU / RO / EN с 12.2026 в шапке (были внизу меню)
    try:
        with auth_page.expect_response(lambda r: "/user-prefs/me" in r.url and r.request.method == "PUT") as resp:
            header.get_by_role("button", name="EN", exact=True).click()
        assert resp.value.ok, f"смена языка: {resp.value.status}"
        expect(menu_link(auth_page, "Deals")).to_be_visible()
        expect(auth_page).to_have_title(crm_title("Clients · BORD CRM"))
        assert crm_get(auth_page, "/user-prefs/me").json().get("ui_lang") == "en"

        header.get_by_role("button", name="RU", exact=True).click()
        expect(menu_link(auth_page, "Сделки")).to_be_visible()
    finally:
        crm_put(auth_page, "/user-prefs/me", {"ui_lang": "ru"})
