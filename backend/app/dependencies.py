"""Dependencies that the API's routers share."""

from typing import Annotated

from fastapi import Header

from app.errors import ApiError

CLIENT_HEADER_VALUE = "saccus"


def require_client_header(
    x_requested_with: Annotated[
        str | None,
        Header(description=f"Must be `{CLIENT_HEADER_VALUE}`. Requests without it get 403."),
    ] = None,
) -> None:
    # A custom header makes the browser send a CORS preflight, which the allowlist rejects,
    # so other sites cannot post forms here and spend the OpenRouter credits.
    if x_requested_with != CLIENT_HEADER_VALUE:
        raise ApiError("forbidden", f"Send the X-Requested-With: {CLIENT_HEADER_VALUE} header.")
