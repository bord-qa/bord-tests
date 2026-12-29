"""Блок 90. Меню app.bord.one (обычный вид) — рельс с группами, снято 28.12.2026 (BORD QA, владелец).

С 12.2026 вместо бокового меню — рельс: прямые пункты и группы со всплывающим списком
(#bord-nav-flyout, helpers/rail.py — общий с CRM и HRM). Старые адреса «Сотрудников», «Доступов»,
«Ролей» и «Подписки» ведут в «Команду» и «Биллинг». Только чтение.
"""
import re

import pytest
from playwright.sync_api import Page, expect

from helpers.rail import menu_items, menu_link, rail

pytestmark = pytest.mark.requires_auth

GROUPS = {
    "Служба инцидентов": {"Инциденты": "/admin/security/incidents", "Хранилище улик": "/admin/security/incidents/vault"},
    "Финансы": {"Обзор": "/admin/finance", "Документы": "/admin/finance/invoices", "Долги": "/admin/finance/debtors"},
    "Контрагенты": {"Все контрагенты": "/admin/counterparties", "Продукты": "/admin/products"},
    "Настройки": {"Компания": "/admin/settings/company", "Команда": "/admin/team", "Журнал действий": "/admin/audit",
                  "Интеграции": "/admin/integrations", "Утренняя сводка": "/admin/settings/digest",
                  "Запросы в BORD": "/admin/feature-requests", "Модули": "/admin/catalog", "Биллинг": "/admin/billing",
                  "Кастомные поля": "/admin/settings/custom-fields", "Public API": "/admin/developers",
                  "ECOM": "/admin/integrations/ecom"},
}
DIRECT = ("/admin/tasks", "/admin/security", "/admin/domains")
MOVED = {"/admin/users": "/admin/team", "/admin/access": "/admin/team?tab=roles",
         "/admin/roles": "/admin/team", "/admin/subscription": "/admin/billing"}


@pytest.fixture
def home(auth_page: Page):
    auth_page.goto("/admin")
    expect(rail(auth_page)).to_be_visible(timeout=20_000)
    return auth_page


# Кейс: Группы меню и их пункты — названия и адреса
def test_menu_groups(home: Page):
    items = menu_items(home)
    for group, expected in GROUPS.items():
        assert group in items, f"нет группы «{group}»: {list(items)}"
        assert dict(items[group]) == expected, group
    for href in DIRECT:
        expect(rail(home).locator(f"a[href='{href}']").first).to_be_visible()


# Кейс: Клик по пункту меню открывает его раздел
@pytest.mark.parametrize("name", ["Документы", "Продукты", "Команда", "Биллинг"])
def test_menu_link_opens_section(home: Page, name: str):
    href = next(items[name] for items in GROUPS.values() if name in items)
    menu_link(home, name).click()
    expect(home).to_have_url(re.compile(re.escape(href) + r"(\?|$)"), timeout=20_000)
    expect(home.locator("main").first).not_to_be_empty()


# Кейс: Старые адреса разделов ведут на новые
@pytest.mark.parametrize("old", list(MOVED))
def test_old_address_redirects(auth_page: Page, old: str):
    auth_page.goto(old)
    expect(auth_page).to_have_url(re.compile(re.escape(MOVED[old]) + r"([?&]|$)"), timeout=20_000)
