"""The built frontend, served by the backend from STATIC_DIR, on the one origin of the app
(docs/adr/0033-one-image-with-sqlite.md).

Without STATIC_DIR, as in development, where the dev server serves the frontend and proxies
/api, the backend serves none, and nothing here applies.
"""

import os

from fastapi import FastAPI
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.responses import FileResponse, Response
from starlette.routing import get_route_path
from starlette.staticfiles import NotModifiedResponse, StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# A script on the page could send requests with the sign-in's cookie, so only the site's own
# scripts run, and the page connects to its own origin alone. Radix injects <style> elements, so
# inline styles are allowed. The thumbnails and the photos come from the API, on the same origin,
# and the icons of index.css are data URLs.
CONTENT_SECURITY_POLICY: str = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline'",
        "img-src 'self' data:",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)
SECURITY_HEADERS = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}
# Under an https BASE_URL, a browser that has opened the instance once goes there over HTTPS
# alone for a year, a link or a typed address over plain HTTP included, so that no network on
# the way sees the cookie or a code. Only for the instance's own host, not its subdomains, which
# may be other sites of the same owner. A browser ignores it over plain HTTP, as on localhost.
STRICT_TRANSPORT_SECURITY = "max-age=31536000"
# Vite names the files of assets/ by their content's hash, so a file there never changes.
HASHED_ASSETS_CACHE = "public, max-age=31536000, immutable"
# index.html and the files of public/ keep their names, so a browser asks again each time, and an
# unchanged file comes back as 304.
UNHASHED_CACHE = "no-cache"
# The content types of the kinds of file that the build holds, named here rather than left to
# the host's table: python:3.13-slim has none, and Python's own lacks the fonts. With nosniff, a
# browser refuses a script or a style sheet of another type. Any other file gets the host's.
MEDIA_TYPES = {
    ".html": "text/html",
    ".js": "text/javascript",
    ".css": "text/css",
    ".svg": "image/svg+xml",
    ".webmanifest": "application/manifest+json",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
}


def is_api_path(path: str) -> bool:
    return path == "/api" or path.startswith("/api/")


class Frontend(StaticFiles):
    """The build's files, which answer the GET and HEAD requests that no route of the API
    answers. A file of the build comes as it is; any other path outside /api that names no file,
    an app route such as /item/<id>, gets index.html, and the app routes itself. A path that names
    a file the build lacks, such as /assets/old.js, gets 404, and so does every path under /api,
    which stays the API's. StaticFiles serves nothing outside the directory, through `..` or a
    link."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        route_path = get_route_path(scope)
        if is_api_path(route_path):
            raise HTTPException(404)
        try:
            response = await super().get_response(path, scope)
        except HTTPException as error:
            # The last part of an app route has no dot, as its IDs are UUIDs, and the root's is
            # empty.
            if error.status_code != 404 or "." in route_path.rsplit("/", 1)[-1]:
                raise
            response = await super().get_response("index.html", scope)
            path = "index.html"
        response.headers["Cache-Control"] = (
            HASHED_ASSETS_CACHE if path.startswith("assets" + os.sep) else UNHASHED_CACHE
        )
        return response

    def file_response(
        self,
        full_path: os.PathLike[str] | str,
        stat_result: os.stat_result,
        scope: Scope,
        status_code: int = 200,
    ) -> Response:
        # StaticFiles' own, with the type of the build's kinds of file named
        media_type = MEDIA_TYPES.get(os.path.splitext(full_path)[1].lower())
        response = FileResponse(
            full_path, status_code=status_code, stat_result=stat_result, media_type=media_type
        )
        if self.is_not_modified(response.headers, Headers(scope=scope)):
            return NotModifiedResponse(response.headers)
        return response


class SecurityHeaders:
    """Adds the site's Content Security Policy and two more headers to every response of the
    instance, the API's too, since the API shares the site's origin, and with `strict_transport`
    HSTS."""

    def __init__(self, app: ASGIApp, strict_transport: bool) -> None:
        self.app = app
        self.headers = SECURITY_HEADERS | (
            {"Strict-Transport-Security": STRICT_TRANSPORT_SECURITY} if strict_transport else {}
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in self.headers.items():
                    headers.setdefault(name, value)
            await send(message)

        await self.app(scope, receive, send_with_headers)


def serve_frontend(app: FastAPI, directory: os.PathLike[str], strict_transport: bool) -> None:
    """Serve the build in `directory` for what no route answers, with the security headers on
    every response, HSTS among them when `strict_transport`, as under an https BASE_URL. A route
    that matches a path but not its method keeps answering 405, as the router tries the routes
    before its default."""
    app.router.default = Frontend(directory=directory)
    app.add_middleware(SecurityHeaders, strict_transport=strict_transport)
