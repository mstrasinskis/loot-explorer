"""The cookie that carries a browser's sign-in, `loot_sign_in`, which no script of the page can
read, and which the browser sends by itself, an `<img>` and a download's link included.

A browser replaces a cookie only under the same name, domain and path, so the routes that open a
sign-in and those that end one write it here alone.
"""

from datetime import datetime
from urllib.parse import urlsplit

from fastapi import Response

from app.config import Settings

SIGN_IN_COOKIE = "loot_sign_in"
# Only the API reads it, so the requests for the frontend's files carry none.
SIGN_IN_COOKIE_PATH = "/api"
# The end of a sign-in drops the browser's HTTP cache, which holds the account's pictures.
CLEAR_SITE_DATA = '"cache"'


def _write_sign_in_cookie(
    response: Response, settings: Settings, secret: str, max_age: int
) -> None:
    response.set_cookie(
        SIGN_IN_COOKIE,
        secret,
        max_age=max_age,
        path=SIGN_IN_COOKIE_PATH,
        # Only over HTTPS, as BASE_URL says, so that an instance at http://localhost keeps its
        # sign-ins in a browser that stores no Secure cookie from a plain origin.
        secure=urlsplit(settings.base_url).scheme == "https",
        httponly=True,
        samesite="lax",
    )


def set_sign_in_cookie(
    response: Response, settings: Settings, secret: str, expires_at: datetime, now: datetime
) -> None:
    """Have the browser keep the sign-in's secret until the sign-in expires."""
    _write_sign_in_cookie(response, settings, secret, int((expires_at - now).total_seconds()))


def end_sign_in_cookie(response: Response, settings: Settings) -> None:
    """Expire the sign-in's cookie, and have the browser drop its cache, the pictures with it."""
    _write_sign_in_cookie(response, settings, "", 0)
    response.headers["Clear-Site-Data"] = CLEAR_SITE_DATA
