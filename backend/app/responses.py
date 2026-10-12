import json
from typing import Any

from fastapi.responses import JSONResponse
from fastapi.sse import ServerSentEvent
from pydantic import BaseModel


def _ascii_json(content: Any) -> str:
    return json.dumps(content, allow_nan=False, separators=(",", ":"))


class AsciiJSONResponse(JSONResponse):
    """JSON with every non-ASCII character escaped as \\uXXXX.

    Model output can hold lone surrogates, which JavaScript strings allow and UTF-8 cannot
    encode. Escaped, they reach the browser as they did when it called the model itself.
    """

    def render(self, content: Any) -> bytes:
        return _ascii_json(content).encode("ascii")


def ascii_event(data: BaseModel) -> ServerSentEvent:
    """A server-sent event whose data is `data` as JSON with every non-ASCII character escaped,
    as AsciiJSONResponse writes a body. FastAPI would serialize a yielded model with pydantic,
    which fails on a lone surrogate, and sends a ServerSentEvent as it is."""
    return ServerSentEvent(raw_data=_ascii_json(data.model_dump(mode="json")))
