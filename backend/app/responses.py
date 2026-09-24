import json
from typing import Any

from fastapi.responses import JSONResponse


class AsciiJSONResponse(JSONResponse):
    """JSON with every non-ASCII character escaped as \\uXXXX.

    Model output can hold lone surrogates, which JavaScript strings allow and UTF-8 cannot
    encode. Escaped, they reach the browser as they did when it called the model itself.
    """

    def render(self, content: Any) -> bytes:
        return json.dumps(content, allow_nan=False, separators=(",", ":")).encode("ascii")
