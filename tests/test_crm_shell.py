"""Блок 20. CRM — вход и разделы: crm.bord.one/admin.

Снято 27.10.2026:
- вход только по SSO из app.bord.one (helpers/crm.py), в шапке организация
  «BORD QA · enterprise» и кнопка пользователя «maxim.turcan1»;
- меню слева: Работа (Сделки, Клиенты, Задачи, Календарь), Настройка (Рабочие
  процессы, Шаблоны заказа — с 12.11, Автоматизации), Аналитика (Отчёты, Офис звонков — с 17.11, Отчёт по времени, Мониторинг),
  Администрирование (Оплата и подписки → app.bord.one/admin/subscription/billing
  в новой вкладке — с 04.11 вместо «Баланс ИИ-анализа», старый /admin/crm/wallet
  уводит туда же; Команда, Настройки, Плагины, Документация → help.bord.one/crm/). Разделы плагинов (Лиды, Компании,
  Проекты, Бронирование…) в BORD QA выключены и в меню не видны;
- заголовок вкладки — «<Раздел> · BORD CRM»;
- язык RU/RO/EN внизу меню → PUT /api/crm/user-prefs/me {ui_lang} (хранится
  на сервере у пользователя, поэтому тест возвращает RU в любом исходе).
"""
import re

import pytest
from playwright.sync_api import Page, Response, expect

from helpers.crm import CRM, crm_get, crm_put, crm_title, open_crm, sidebar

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
_names = list(SECTIONS.values())
MENU = _names[:_names.index("Команда")] + ["Оплата и подписки"] + _names[_names.index("Команда"):] + ["Документация"]


# Кейс: CRM открывается из сессии BORD с организацией BORD QA
@pytest.mark.smoke
def test_crm_opens_with_org(auth_page: Page):
    open_crm(auth_page)

    assert auth_page.url.startswith(CRM + "/admin"), f"увело на {auth_page.url}"
    expect(auth_page.locator("input[type=password]")).to_have_count(0)
    expect(auth_page.get_by_title("Организация: BORD QA", exact=False)).to_be_visible()
    me = crm_get(auth_page, "/user-prefs/me")
    assert me.ok, f"API CRM не пускает с токеном SSO: {me.status}"


# Кейс: Меню CRM — все разделы ядра на месте
def test_crm_menu(auth_page: Page):
    open_crm(auth_page)

    links = sidebar(auth_page).locator("nav a")
    # с 08.11 «Входящие» — первый пункт ядра, со счётчиком непрочитанных («Входящие36»);
    # плагин «Проекты», если он включён в BORD QA, добавляет «Проекты» и «Нагрузка»
    menu = [re.compile(r"^Входящие[\d+]*$")] + MENU  # счётчик до «99+»
    # с ~20.11 «Свободные задачи» — пункт ядра сразу после «Задач»; у «Задач» счётчики («Задачи34»)
    at = menu.index("Задачи")
    menu[at:at + 1] = [re.compile(r"^Задачи[\d+]*$"), "Свободные задачи"]
    plugins = {p["plugin_key"]: p["is_enabled"] for p in crm_get(auth_page, "/plugins/").json()}
    # с 10.11 так же плагин «Объекты» (включён в BORD QA) — «Объекты» и «Подбор» сразу после «Календаря»
    at = menu.index("Календарь") + 1
    if plugins.get("projects"):
        menu[at:at] = ["Проекты", "Нагрузка"]
    if plugins.get("objects"):
        menu[at:at] = ["Объекты", "Подбор"]
    # плагины, которые в BORD QA включают и другие (25.11 включены): «Лиды» после «Входящих»,
    # «Магазин» (каталог ECOM) после «Сделок», «Чат-бот» после «Автоматизаций»
    # «Бронирование» (11.12 включён в BORD QA; блок test_crm_booking включает его сам) — 4 пункта
    # перед «Рабочими процессами», у «Бронирования» счётчик («Бронирование6»)
    if plugins.get("booking"):
        at = menu.index("Рабочие процессы")
        menu[at:at] = [re.compile(r"^Бронирование\d*$"), "Цены", "Заведения и залы", "Справочники"]
    if plugins.get("chat_bot"):
        menu.insert(menu.index("Автоматизации") + 1, "Чат-бот")
    if plugins.get("ecom_catalog"):
        menu.insert(menu.index("Реестр сделок") + 1, "Магазин")
    if plugins.get("leads"):
        menu.insert(1, "Лиды")
    expect(links).to_have_text(menu)
    expect(sidebar(auth_page).get_by_role("link", name="Документация")).to_have_attribute(
        "href", "https://help.bord.one/crm/")
    expect(sidebar(auth_page).get_by_role("link", name="Оплата и подписки")).to_have_attribute("href", BILLING)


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

    sidebar(auth_page).get_by_role("link", name="Клиенты", exact=True).click()
    expect(auth_page).to_have_url(CRM + "/admin/crm/contacts")
    expect(auth_page).to_have_title(crm_title("Клиенты · BORD CRM"))
    sidebar(auth_page).locator('nav a[href="/admin/crm/tasks"]').click()  # в имени ссылки счётчики и «Мои»
    expect(auth_page).to_have_url(CRM + "/admin/crm/tasks")


# Кейс: Язык интерфейса RU → EN → RU, выбор хранится у пользователя
def test_crm_language_switch(auth_page: Page):
    open_crm(auth_page, "/admin/crm/contacts")
    menu = sidebar(auth_page)
    try:
        with auth_page.expect_response(lambda r: "/user-prefs/me" in r.url and r.request.method == "PUT") as resp:
            menu.get_by_role("button", name="EN", exact=True).click()
        assert resp.value.ok, f"смена языка: {resp.value.status}"
        expect(menu.get_by_role("link", name="Deals", exact=True)).to_be_visible()
        expect(auth_page).to_have_title(crm_title("Clients · BORD CRM"))
        assert crm_get(auth_page, "/user-prefs/me").json().get("ui_lang") == "en"

        menu.get_by_role("button", name="RU", exact=True).click()
        expect(menu.get_by_role("link", name="Сделки", exact=True)).to_be_visible()
    finally:
        crm_put(auth_page, "/user-prefs/me", {"ui_lang": "ru"})
