"""Меню систем BORD — узкая полоса слева (редизайн ~12.12.2026), общее для ядра (app), HRM и CRM.

В полосе — кнопки групп; клик раскрывает список пунктов (элемент из aria-controls: bord-nav-flyout в ядре и HRM,
crm-nav-flyout в CRM). Группа с единственным пунктом — сразу ссылка («Маркетинг» в CRM). Прежний aside остался
мобильным меню и на десктопе скрыт: get_by_role в нём ничего не находит, и проверка «пункта нет» проходила бы впустую.
Подпись пункта — первый span: дальше идут счётчики («Задачи 11 11»).
"""
import re

from playwright.sync_api import Locator, Page, expect

GROUP = "button[aria-haspopup='menu'][aria-controls$='-nav-flyout']"


def rail(page: Page) -> Locator:
    return page.locator("nav:visible").filter(has=page.locator(GROUP))


def rail_groups(page: Page) -> Locator:
    return rail(page).locator(GROUP)


def open_group(page: Page, button: Locator) -> Locator:
    """Раскрыть группу (кнопка из rail_groups) и вернуть список её пунктов."""
    if button.get_attribute("aria-expanded") != "true":
        button.click()
    expect(button).to_have_attribute("aria-expanded", "true")
    flyout = page.locator(f"#{button.get_attribute('aria-controls')}")
    expect(flyout.locator("a[href]").first).to_be_visible()
    return flyout


def _label(link: Locator) -> str:
    return link.locator("span").first.inner_text().strip()


def menu_items(page: Page) -> dict[str, list[tuple[str, str]]]:
    """Всё меню, как его видит человек: {группа: [(пункт, адрес)]}; пункт без группы — под своим же именем."""
    expect(rail_groups(page).first).to_be_visible()
    result = {}
    # прямые дети блока групп: кнопки и ссылки в порядке показа (логотип, язык и «Инструкции» — вне его)
    for entry in rail_groups(page).first.locator("xpath=..").locator("> button, > a").all():
        label = _label(entry)
        if entry.get_attribute("aria-controls"):
            result[label] = [(_label(a), a.get_attribute("href")) for a in open_group(page, entry).locator("a[href]").all()]
        else:
            result[label] = [(label, entry.get_attribute("href"))]
    page.keyboard.press("Escape")
    return result


def menu_names(page: Page) -> list[str]:
    return [name for links in menu_items(page).values() for name, _ in links]


def menu_link(page: Page, name: str) -> Locator:
    """Открыть группу с пунктом name и вернуть его ссылку. Пункты плагинов появляются не сразу — до 3 обходов."""
    expect(rail_groups(page).first).to_be_visible()
    label = page.locator("span").filter(has_text=re.compile(rf"^\s*{re.escape(name)}\s*$"))
    for _ in range(3):
        for i in range(rail_groups(page).count()):
            link = open_group(page, rail_groups(page).nth(i)).locator("a[href]").filter(has=label)
            if link.count():
                return link.first
        page.wait_for_timeout(1_000)
    raise AssertionError(f"в меню нет пункта «{name}»: {menu_items(page)}")
