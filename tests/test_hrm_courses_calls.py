"""Блок 88. HRM — «Мои курсы», назначение курсов, журнал звонков кандидатов, фильтр «Приём / увольнение».

Снято 28.12.2026 в видимом MCP-браузере:
- «Мои курсы» (/admin/my-courses, пункт меню с 12.2026): вкладка «Мои» = GET /training/my/courses — карточки
  «<название> · Нужно пройти / … · v<версия> · обязательный · N из M уроков», в шапке — их число; клик
  открывает курс (без уроков — «Уроков пока нет»); «Команда» = GET /training/team/progress {people: [{name, courses}]};
- «Обучение» → «Назначение»: «Назначить курс» (Всем / Отделу / Должности / Людям), «Правила назначения» =
  GET /training/rules («Правил нет»), галочка «Не давать лиды и звонки сотрудникам, не допущенным к продажам» =
  /training/sales-routing-setting. Ничего не назначаем: назначение уходит живым людям уведомлением;
- журнал звонков (/admin/recruitment/calls) и увольнения (/admin/recruitment/dismissals) — плагин «Журнал звонков
  кандидатов» (recruit_calls); выключен — экран говорит, где его включить; включён — в шапке «Рекрутинга»
  добавляются вкладки «Звонки» и «Увольнения». «Звонки»: «Список / Воронка / Настройки журнала», форма «Новый
  звонок», строки = GET /recruit/calls. «Увольнения»: плитки = /recruit/dismissals/stats, «Реестр: N» =
  /recruit/dismissals. Записи не создаём: звонок заводит кандидата и задачу «перезвонить»;
- «Сотрудники» → «Приём / увольнение»: периоды «Принят на работу», «Уволен», «Transfer intern (переведён)».
"""
import re

import pytest
from playwright.sync_api import Page, expect

from helpers.hrm import hrm_get, hrm_json, hrm_put, items, open_hrm, screen_tab, screen_title

pytestmark = pytest.mark.requires_auth


def main(page: Page):
    return page.locator("main")


# Кейс: «Мои курсы» → «Мои» — карточки, версии, прогресс и счётчик в шапке = API
def test_my_courses_match_api(auth_page: Page):
    courses = hrm_json(hrm_get(auth_page, "/training/my/courses"))
    open_hrm(auth_page, "/admin/my-courses")
    cards = main(auth_page).get_by_role("button").filter(has_text=re.compile(r"\d+ из \d+ уроков"))
    expect(cards).to_have_count(len(courses))
    if courses:
        expect(screen_title(auth_page)).to_have_text(re.compile(rf"Мои курсы\s*{len(courses)}$"))
    for c in courses:
        card = cards.filter(has_text=c["title"]).first
        expect(card).to_contain_text(f"{c['lessons_done']} из {c['lessons_total']} уроков")
        expect(card).to_contain_text(f"v{c['version']}")
        if c["is_mandatory"]:
            expect(card).to_contain_text("обязательный")


# Кейс: Курс открывается из списка — название, версия, уроки (или «Уроков пока нет»)
def test_my_course_opens(auth_page: Page):
    courses = hrm_json(hrm_get(auth_page, "/training/my/courses"))
    if not courses:
        pytest.skip("тест-учётке не назначено ни одного курса")
    course = courses[0]
    open_hrm(auth_page, "/admin/my-courses")
    titles = main(auth_page).get_by_text(course["title"], exact=True)
    expect(titles).to_have_count(1)
    titles.click()
    expect(titles).to_have_count(2)  # карточка в списке и заголовок открытого курса
    if not course["lessons_total"]:
        expect(main(auth_page)).to_contain_text("Уроков пока нет")


# Кейс: «Мои курсы» → «Команда» — каждый человек и его курсы = API
def test_team_progress_matches_api(auth_page: Page):
    open_hrm(auth_page, "/admin/my-courses")
    with auth_page.expect_response(lambda r: r.url.endswith("/training/team/progress")) as resp:
        screen_tab(auth_page, "Команда").click()
    people = resp.value.json()["people"]
    assert people, "в «Команде» никого, хотя курс назначен"
    for person in people:
        expect(main(auth_page)).to_contain_text(person["name"])
        for c in person["courses"]:
            expect(main(auth_page)).to_contain_text(c["title"])


# Кейс: «Обучение» → «Назначение» — кому назначить, правила и запрет лидов без допуска = API (ничего не назначаем)
def test_training_assignment_tab(auth_page: Page):
    rules = hrm_json(hrm_get(auth_page, "/training/rules"))
    routing = hrm_json(hrm_get(auth_page, "/training/sales-routing-setting"))["enabled"]
    open_hrm(auth_page, "/admin/training")
    screen_tab(auth_page, "Назначение").click()
    for text in ("Назначить курс", "Правила назначения", "Добавить правило"):
        expect(main(auth_page)).to_contain_text(text)
    if not rules:
        expect(main(auth_page)).to_contain_text("Правил нет")
    box = main(auth_page).get_by_role("checkbox", name=re.compile("Не давать лиды и звонки"))
    expect(box).to_be_checked(checked=routing)


# Кейс: Плагин звонков выключен — «Журнал звонков» и «Увольнения» говорят, где его включить
@pytest.mark.writes_data
def test_calls_plugin_off(auth_page: Page):
    before = hrm_json(hrm_get(auth_page, "/plugins"))
    try:
        if before["recruit_calls"]:
            hrm_put(auth_page, "/plugins", {**before, "recruit_calls": False})
        for path, text in (("calls", "Журнал звонков выключен"), ("dismissals", "Увольнения — часть журнала звонков")):
            open_hrm(auth_page, f"/admin/recruitment/{path}")
            expect(main(auth_page)).to_contain_text(text)
            expect(main(auth_page)).to_contain_text("Настройки → Плагины")
    finally:
        if before["recruit_calls"]:
            hrm_put(auth_page, "/plugins", before)


@pytest.fixture
def calls_on(auth_page: Page):
    before = hrm_json(hrm_get(auth_page, "/plugins"))
    hrm_put(auth_page, "/plugins", {**before, "recruit_calls": True})
    yield
    hrm_put(auth_page, "/plugins", before)


# Кейс: Плагин звонков включён — вкладки «Звонки» и «Увольнения», форма звонка и строки журнала = API
@pytest.mark.writes_data
def test_calls_journal_matches_api(calls_on, auth_page: Page):
    with auth_page.expect_response(lambda r: r.url.split("?")[0].endswith("/recruit/calls")
                                   and r.request.method == "GET") as resp:
        open_hrm(auth_page, "/admin/recruitment/calls")
    calls = items(resp.value.json())
    for name in ("Звонки", "Увольнения"):
        expect(auth_page.locator("header:visible").get_by_text(name, exact=True)).to_be_visible()
    for name in ("Список", "Воронка", "Настройки журнала", "Сохранить звонок"):
        expect(main(auth_page).get_by_role("button", name=name, exact=True)).to_be_visible()
    expect(main(auth_page).get_by_title("Позвонить через АТС")).to_have_count(len([c for c in calls if c["phone"]]))
    for c in calls[:5]:
        if c["candidate_name"]:
            expect(main(auth_page)).to_contain_text(c["candidate_name"])


# Кейс: «Увольнения» — «Реестр: N», люди и плитки = /recruit/dismissals и /stats
@pytest.mark.writes_data
def test_dismissals_match_api(calls_on, auth_page: Page):
    with auth_page.expect_response(lambda r: "/recruit/dismissals/stats" in r.url) as stats, \
         auth_page.expect_response(lambda r: r.url.split("?")[0].endswith("/api/hrm/recruit/dismissals")) as lst:
        open_hrm(auth_page, "/admin/recruitment/dismissals")
    rows, counters = items(lst.value.json()), stats.value.json()["counters"]
    expect(main(auth_page)).to_contain_text(f"Реестр: {len(rows)}")
    for r in rows[:10]:
        expect(main(auth_page).locator("tbody tr").filter(has_text=r["person_name"]).first).to_be_visible()
    for label, key in (("Увольнений", "total"), ("Уволены компанией", "fired"), ("Уехали за границу", "abroad"),
                       ("Обзвонено", "called"), ("Не дозвонились", "unreachable"), ("Без причины", "no_reason")):
        expect(main(auth_page)).to_contain_text(f"{label}\n{counters[key]}\n", use_inner_text=True)


# Кейс: «Сотрудники» → «Приём / увольнение» — три периода, «Сбросить» и «Применить»
def test_hire_dismissal_filter(auth_page: Page):
    open_hrm(auth_page, "/admin/employees")
    main(auth_page).get_by_role("button", name="Приём / увольнение").click()
    for text in ("Принят на работу", "Уволен", "Transfer intern (переведён)"):
        expect(main(auth_page).get_by_text(text, exact=True)).to_be_visible()
    for name in ("Сбросить", "Применить"):
        expect(main(auth_page).get_by_role("button", name=name, exact=True)).to_be_visible()
