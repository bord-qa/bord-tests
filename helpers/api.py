"""Запросы к API платформы от имени вошедшего пользователя.

Ответы API — эталон для сверки экранов (как __NUXT__ в ECOM) и способ прибрать за тестом.
Запрос идёт из того же контекста, что и страница, — API видит ту же организацию, что и интерфейс.

Как фронт авторизуется (снято с бандла 01.12.2026, chunk 7315):
- с ~28.11.2026 сессия — httpOnly-кука `bord_session` (app.bord.one) + читаемая кука `bord_csrf`;
  в localStorage токена больше НЕТ (`admin_token` фронт сам удаляет), хотя в теле ответа
  входа поле `token` ещё приходит;
- каждый запрос в /api/* — заголовок `X-Bord-Auth-Mode: cookie`, на запись ещё
  `X-CSRF-Token: <bord_csrf>`;
- сессия короткая (`session_expires_in` в ответе входа), фронт продлевает её
  POST /api/admin/auth/session/refresh — делаем так же один раз при 401;
- исключение — прокси систем /api/crm/, /api/finance/, /api/hrm/ на app.bord.one: туда только
  Bearer «модульного» токена из POST /api/admin/auth/session/module-token (см. _module_token).

Старый способ (Bearer из localStorage `admin_token`) оставлен запасным: если BORD вернёт
токен, хелпер продолжит работать без правок. Ровно эта смена способа уронила ~270 тестов
ночных 28–30.11, поэтому «как войти в API» решается здесь и только здесь.
"""
import time

from playwright.sync_api import APIResponse, Page

APP = "https://app.bord.one"
REFRESH = "/api/admin/auth/session/refresh"
MODULE_TOKEN = "/api/admin/auth/session/module-token"
MODULE_PATHS = ("/api/crm/", "/api/finance/", "/api/hrm/")
SESSION_COOKIE = "bord_session"
CSRF_COOKIE = "bord_csrf"


def _cookie(page: Page, name: str) -> str | None:
    return next((c["value"] for c in page.context.cookies(APP) if c["name"] == name), None)


def auth_headers(page: Page) -> dict:
    """Заголовки, с которыми фронт ходит в API (без проверки, что сессия есть)."""
    token = page.evaluate("() => localStorage.getItem('admin_token')") if page.url.startswith(APP) else None
    if token:
        return {"Authorization": f"Bearer {token}"}
    headers = {"X-Bord-Auth-Mode": "cookie"}
    csrf = _cookie(page, CSRF_COOKIE)
    if csrf:
        headers["X-CSRF-Token"] = csrf
    return headers


def _module_token(page: Page, force: bool = False) -> str:
    """Bearer для /api/crm|finance|hrm/ на app.bord.one: кука туда не пускает («Missing or invalid
    Authorization header»), фронт берёт короткий токен POST /session/module-token (живёт expires_in,
    обычно 900 с) — кэшируем на контексте страницы и берём новый за 90 с до конца."""
    ctx = page.context
    cached = getattr(ctx, "_bord_module_token", None)
    if cached and not force and time.time() < cached[1]:
        return cached[0]
    resp = page.request.post(APP + MODULE_TOKEN, headers=auth_headers(page))
    assert resp.ok, f"{MODULE_TOKEN} → {resp.status}: {resp.text()[:200]}"
    body = resp.json()
    ctx._bord_module_token = (body["token"], time.time() + (body.get("expires_in") or 900) - 90)
    return body["token"]


def _headers(page: Page, path: str = "") -> dict:
    headers = auth_headers(page)
    if "Authorization" not in headers and path.startswith(MODULE_PATHS):
        return {"Authorization": f"Bearer {_module_token(page)}"}
    assert "Authorization" in headers or _cookie(page, SESSION_COOKIE), (
        "нет сессии BORD (ни admin_token в localStorage, ни куки bord_session): страница не вошла в BORD")
    return headers


def _send(page: Page, method: str, path: str, data: dict | None = None) -> APIResponse:
    def once():
        kwargs = {"headers": _headers(page, path)}
        if data is not None:
            kwargs["data"] = data
        return page.request.fetch(APP + path, method=method, **kwargs)

    resp = once()
    if resp.status == 401 and path.startswith(MODULE_PATHS) and _cookie(page, SESSION_COOKIE):
        _module_token(page, force=True)
        resp = once()
    if resp.status == 401 and _cookie(page, SESSION_COOKIE):
        # Сессия истекла посреди теста (долгий прогон на одном входе) — продлеваем, как фронт.
        refreshed = page.request.post(APP + REFRESH, headers=auth_headers(page))
        if refreshed.ok:
            resp = once()
    return resp


def has_session(page: Page) -> bool:
    """Вошла ли страница в BORD — по ответу API, а не по месту хранения токена."""
    if "Authorization" not in auth_headers(page) and not _cookie(page, SESSION_COOKIE):
        return False
    return page.request.get(APP + "/api/subscription", headers=auth_headers(page)).status == 200


def api_get(page: Page, path: str) -> APIResponse:
    return _send(page, "GET", path)


def api_post(page: Page, path: str, data: dict) -> APIResponse:
    return _send(page, "POST", path, data)


def api_delete(page: Page, path: str) -> APIResponse:
    return _send(page, "DELETE", path)


def api_put(page: Page, path: str, data: dict) -> APIResponse:
    return _send(page, "PUT", path, data)


def api_patch(page: Page, path: str, data: dict) -> APIResponse:
    return _send(page, "PATCH", path, data)
