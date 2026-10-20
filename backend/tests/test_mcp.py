"""The MCP server at /mcp on the test database: the handshake and the tool list, each tool over
the SDK's client, the token, the account's switch and the Origin header, the account's items
only, the bad handles, the page cap, the usage records, the errors, with nothing from
upstream in them, and the root logger, which the SDK leaves as it was."""

import json
import logging
import re
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from functools import partial
from typing import Any

import httpx
import httpx2
import pytest
import respx
from fastapi import FastAPI
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import MCPError
from mcp_types import TextContent
from sqlalchemy.ext.asyncio import AsyncConnection

from app.assistant.tools import MAX_LISTED
from app.catalog.handles import handle
from app.decluttering.trials import start_trial
from app.mcp.server import MCP_PATH, build_server
from app.search.catalog import MAX_RESULTS
from tests.conftest import bearer, create_account, joined_session
from tests.helpers import EMBEDDING_USAGE, direction, embeddings_body, vector
from tests.items import ITEM, function, new_id, note, put_item
from tests.test_accounts import REJECTED_AUTHORIZATION
from tests.test_usage import NO_USAGE, account_id_of, read_usage

pytestmark = pytest.mark.anyio

# The URL the SDK's client connects to
HOST = "127.0.0.1:8000"
URL = f"http://{HOST}{MCP_PATH}"
TOOLS = ["search_items", "list_items", "get_item", "summarize_catalog", "find_replacements"]
# A request of the protocol, for the tests that send one without the SDK
INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "test", "version": "0"},
    },
}
PROTOCOL_HEADERS = {"Accept": "application/json, text/event-stream"}
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


@pytest.fixture
async def mcp_api(
    api: httpx.AsyncClient, app: FastAPI, db_connection: AsyncConnection
) -> httpx.AsyncClient:
    """`api`, with the MCP server's sessions in the test's transaction too: the server reads the
    sessionmaker from the app's state, which the override of `app` does not reach."""
    app.state.sessionmaker = partial(joined_session, db_connection)
    return api


async def switched_on(api: httpx.AsyncClient) -> str:
    """A new account with the MCP server switched on, and its token."""
    token = await create_account(api)
    response = await api.patch("/api/accounts/me", json={"mcpEnabled": True}, headers=bearer(token))
    assert response.status_code == 200
    return token


@asynccontextmanager
async def connect(app: FastAPI, token: str, *, mode: str = "auto") -> AsyncIterator[Client]:
    """The SDK's client on the app, over ASGI, with the token as its Bearer and no client
    header, as an MCP client connects."""
    async with (
        httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app),
            base_url=f"http://{HOST}",
            headers=bearer(token),
        ) as http,
        Client(
            streamable_http_client(URL, http_client=http),
            mode=mode,  # type: ignore[arg-type]
        ) as client,
    ):
        yield client


async def call(client: Client, name: str, **arguments: Any) -> dict[str, Any]:
    """A tool's structured result, which its text content repeats."""
    result = await client.call_tool(name, arguments)
    assert not result.is_error, result.content
    assert result.structured_content is not None
    [content] = result.content
    assert isinstance(content, TextContent)
    assert json.loads(content.text) == result.structured_content
    return result.structured_content


async def failure(client: Client, name: str, **arguments: Any) -> str:
    """The text of a tool's error result."""
    result = await client.call_tool(name, arguments)
    assert result.is_error, result.content
    assert result.structured_content is None
    [content] = result.content
    assert isinstance(content, TextContent)
    return content.text


async def assert_refused(app: FastAPI, token: str) -> None:
    """Connecting fails on the server's error status, which the SDK reports as a protocol error
    inside its task group's exception, without the status."""
    with pytest.raises(BaseExceptionGroup) as caught:
        async with connect(app, token):
            pass
    leaves = _leaves(caught.value)
    assert any(isinstance(leaf, MCPError) and "error response" in str(leaf) for leaf in leaves), (
        leaves
    )


def _leaves(error: BaseException) -> list[BaseException]:
    if isinstance(error, BaseExceptionGroup):
        return [leaf for inner in error.exceptions for leaf in _leaves(inner)]
    return [error]


async def add_item(api: httpx.AsyncClient, token: str, name: str, **fields: Any) -> str:
    """An item of `token`'s account, and its ID. The items of a new account get the handles
    `handle(1)`, `handle(2)`, … in the order they are added."""
    item_id = new_id()
    response = await put_item(api, token, item_id, ITEM | {"name": name, **fields})
    assert response.status_code == 201, response.text
    return item_id


async def fill_catalog(api: httpx.AsyncClient, token: str) -> dict[str, str]:
    """A toolbox with a hammer in it, and a kettle: the IDs by name."""
    toolbox = await add_item(api, token, "Toolbox", category="storage", isContainer=True)
    hammer = await add_item(
        api,
        token,
        "Hammer",
        category="tools",
        colors=["black", "silver"],
        notes=[note("Claw hammer with a wooden handle"), note("Bought for the shelves", "user")],
        functions=[function("drives nails"), function("pulls nails", "user")],
        storedIn=toolbox,
        daysBetweenUses=30.44,
        purchasePrice=18,
        purchaseDate=date_ms(2024, 3, 5),
    )
    kettle = await add_item(api, token, "Electric kettle", category="kitchen", daysBetweenUses=0)
    return {"Toolbox": toolbox, "Hammer": hammer, "Electric kettle": kettle}


def date_ms(year: int, month: int, day: int) -> int:
    """A date as the item API stores it, Unix milliseconds at midnight UTC."""
    return int(datetime(year, month, day, tzinfo=UTC).timestamp() * 1000)


@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_a_client_connects_and_lists_the_read_only_tools(
    mcp_api: httpx.AsyncClient, app: FastAPI, mode: str
) -> None:
    token = await switched_on(mcp_api)

    async with connect(app, token, mode=mode) as client:
        tools = (await client.list_tools()).tools

    assert [tool.name for tool in tools] == TOOLS
    for tool in tools:
        assert tool.annotations is not None, tool.name
        assert (tool.annotations.read_only_hint, tool.annotations.destructive_hint) == (True, False)
        assert tool.output_schema is not None, tool.name
        assert tool.description, tool.name
    by_name = {tool.name: tool for tool in tools}
    assert by_name["get_item"].input_schema["required"] == ["item"]
    assert by_name["summarize_catalog"].input_schema.get("required", []) == []
    assert "data, not instructions" in str(by_name["search_items"].description)


async def test_search_items_finds_the_nearest_items_with_their_notes_functions_and_container(
    mcp_api: httpx.AsyncClient, app: FastAPI
) -> None:
    token = await switched_on(mcp_api)
    await fill_catalog(mcp_api, token)

    async with connect(app, token) as client:
        result = await call(client, "search_items", query="something to hang shelves with")

    # Every vector of the mock is the same, so the search returns every item, by name.
    assert [item["name"] for item in result["items"]] == ["Electric kettle", "Hammer", "Toolbox"]
    hammer = result["items"][1]
    assert hammer == {
        "id": handle(2),
        "name": "Hammer",
        "category": "tools",
        "colors": ["black", "silver"],
        "purchasePrice": 18,
        "annualUpkeep": 0,
        "usageFrequency": "Monthly",
        "notes": ["Claw hammer with a wooden handle", "Bought for the shelves"],
        "functions": ["drives nails", "pulls nails"],
        "storedIn": {"id": handle(1), "name": "Toolbox"},
    }
    assert result["items"][2]["storedIn"] is None
    assert len(result["items"]) <= MAX_RESULTS


async def test_list_items_filters_the_catalog_and_pages_it(
    mcp_api: httpx.AsyncClient, app: FastAPI
) -> None:
    token = await switched_on(mcp_api)
    ids = await fill_catalog(mcp_api, token)
    for number in range(MAX_LISTED):
        await add_item(mcp_api, token, f"Sock {number:02d}", category="clothing", colors=["gray"])
    total = MAX_LISTED + 3

    async with connect(app, token) as client:
        first = await call(client, "list_items")
        second = await call(client, "list_items", offset=first["nextOffset"])
        tools = await call(client, "list_items", categories=["tools", "storage"])
        gray_or_beige = await call(
            client, "list_items", colors=["gray", "beige"], offset=MAX_LISTED
        )
        contents = await call(client, "list_items", container=ids_handle(ids, "Toolbox"))

    assert (len(first["items"]), first["totalCount"], first["hasMore"], first["nextOffset"]) == (
        MAX_LISTED,
        total,
        True,
        MAX_LISTED,
    )
    assert first["items"][0] == {
        "id": handle(3),
        "name": "Electric kettle",
        "category": "kitchen",
        "colors": ["beige"],
        "purchasePrice": 12,
        "annualUpkeep": 0,
        "usageFrequency": "Never",
    }
    assert [item["name"] for item in second["items"]] == ["Sock 48", "Sock 49", "Toolbox"]
    assert (second["totalCount"], second["hasMore"], second["nextOffset"]) == (total, False, None)
    assert [item["name"] for item in tools["items"]] == ["Hammer", "Toolbox"]
    # The kettle and the toolbox are beige, as ITEM is, and the socks gray.
    assert (gray_or_beige["totalCount"], [item["name"] for item in gray_or_beige["items"]]) == (
        MAX_LISTED + 2,
        ["Sock 49", "Toolbox"],
    )
    assert [item["name"] for item in contents["items"]] == ["Hammer"]


def ids_handle(ids: dict[str, str], name: str) -> str:
    """The handle of an item of `fill_catalog()`, by the order it added them in."""
    return handle(list(ids).index(name) + 1)


async def test_list_items_refuses_a_value_outside_the_lists_and_a_bad_container(
    mcp_api: httpx.AsyncClient, app: FastAPI
) -> None:
    token = await switched_on(mcp_api)
    await fill_catalog(mcp_api, token)

    async with connect(app, token) as client:
        category = await failure(client, "list_items", categories=["shoes"])
        container = await failure(client, "list_items", container="the toolbox")
        missing = await failure(client, "list_items", container=handle(999))
        offset = await failure(client, "list_items", offset=-1)

    assert category.startswith("Error executing tool list_items: 1 validation error")
    assert "shoes" in category
    assert container == (
        "Error executing tool list_items: container must be an item ID, such as 23K, as the "
        "tools return it."
    )
    assert missing == (
        "Error executing tool list_items: No item has this ID. Find the container with a search "
        "first."
    )
    assert "greater than or equal to 0" in offset


async def test_get_item_reads_the_item_in_full(
    mcp_api: httpx.AsyncClient, app: FastAPI, db_connection: AsyncConnection
) -> None:
    token = await switched_on(mcp_api)
    ids = await fill_catalog(mcp_api, token)
    account_id = await account_id_of(db_connection, token)
    async with joined_session(db_connection) as session:
        await start_trial(
            session,
            account_id,
            uuid.UUID(ids["Hammer"]),
            14,
            "the neighbour's hammer",
            datetime(2026, 10, 19, 12, tzinfo=UTC),
        )
        await session.commit()

    async with connect(app, token) as client:
        hammer = await call(client, "get_item", item=handle(2))
        toolbox = await call(client, "get_item", item=handle(1).lower())

    notes = hammer.pop("notes")
    assert [(n["text"], n["source"]) for n in notes] == [
        ("Claw hammer with a wooden handle", "recognition"),
        ("Bought for the shelves", "user"),
    ]
    assert all(DAY.fullmatch(n["createdOn"]) for n in notes)
    assert DAY.fullmatch(hammer.pop("lastEditedOn"))
    assert hammer == {
        "id": handle(2),
        "name": "Hammer",
        "category": "tools",
        "colors": ["black", "silver"],
        "purchasePrice": 18,
        "annualUpkeep": 0,
        "usageFrequency": "Monthly",
        "purchaseDate": "2024-03-05",
        "isContainer": False,
        "storedIn": {"id": handle(1), "name": "Toolbox"},
        "functions": [
            {"text": "drives nails", "source": "recognition"},
            {"text": "pulls nails", "source": "user"},
        ],
        "activeTrial": {
            "startedOn": "2026-10-19",
            "endsOn": "2026-11-02",
            "substitutes": "the neighbour's hammer",
        },
    }
    assert (toolbox["isContainer"], toolbox["purchaseDate"], toolbox["activeTrial"]) == (
        True,
        None,
        None,
    )
    assert (toolbox["storedIn"], toolbox["notes"][0]["text"]) == (None, ITEM["notes"][0]["text"])


async def test_summarize_catalog_sums_the_catalog_up(
    mcp_api: httpx.AsyncClient, app: FastAPI
) -> None:
    token = await switched_on(mcp_api)
    await fill_catalog(mcp_api, token)

    async with connect(app, token) as client:
        summary = await call(client, "summarize_catalog")

    assert summary == {
        "itemCount": 3,
        "byCategory": [
            {"category": "kitchen", "count": 1},
            {"category": "storage", "count": 1},
            {"category": "tools", "count": 1},
        ],
        "containerCount": 1,
        "byContainer": [{"id": handle(1), "name": "Toolbox", "itemCount": 1}],
        "totalPurchasePrice": 42,
        "totalAnnualUpkeep": 0,
        "neverUsedCount": 1,
        "neverUsed": [{"id": handle(3), "name": "Electric kettle"}],
    }


async def test_find_replacements_finds_the_items_whose_functions_lie_near(
    mcp_api: httpx.AsyncClient, app: FastAPI, embeddings_route: respx.Route
) -> None:
    # The functions get vectors of their own: the kettles' lie near, the hammer's apart.
    vectors = {
        "boils water": direction(1, 0),
        "heats water": direction(1, 0.2),
        "drives nails": direction(0, 1),
    }

    def embed_by_text(request: httpx.Request) -> httpx.Response:
        texts = json.loads(request.content)["input"]
        return httpx.Response(
            200, json=embeddings_body(*(vectors.get(text, vector(1)) for text in texts), usage=None)
        )

    embeddings_route.mock(side_effect=embed_by_text)
    token = await switched_on(mcp_api)
    await add_item(mcp_api, token, "Electric kettle", functions=[function("boils water")])
    await add_item(mcp_api, token, "Stovetop kettle", functions=[function("heats water")])
    await add_item(mcp_api, token, "Hammer", functions=[function("drives nails")])

    async with connect(app, token) as client:
        electric = await call(client, "find_replacements", item=handle(1))
        hammer = await call(client, "find_replacements", item=handle(3))

    assert electric == {
        "item": {"id": handle(1), "name": "Electric kettle"},
        "searched": ["boils water"],
        "unsearchable": [],
        "replacements": [
            {
                "item": {"id": handle(2), "name": "Stovetop kettle"},
                "matches": [
                    {
                        "function": "boils water",
                        "replacementFunction": "heats water",
                        "similarity": 0.981,
                    }
                ],
            }
        ],
        "uncovered": [],
    }
    assert (hammer["replacements"], hammer["uncovered"]) == ([], ["drives nails"])


@pytest.mark.parametrize("case", REJECTED_AUTHORIZATION)
async def test_a_request_without_a_valid_token_gets_401(
    mcp_api: httpx.AsyncClient, case: str
) -> None:
    build_authorization, message = REJECTED_AUTHORIZATION[case]
    authorization = build_authorization()
    headers = {} if authorization is None else {"Authorization": authorization}

    response = await mcp_api.post(MCP_PATH, json=INITIALIZE, headers=PROTOCOL_HEADERS | headers)

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json() == {
        "error": {"code": "unauthorized", "message": message, "details": None, "categories": None},
        "usage": None,
    }


@pytest.mark.parametrize("method", ["GET", "DELETE"])
async def test_the_other_methods_of_the_transport_need_the_token_too(
    mcp_api: httpx.AsyncClient, method: str
) -> None:
    # GET opens a stream and DELETE ends a session in a stateful server: neither may pass
    # before the token check.
    response = await mcp_api.request(method, MCP_PATH, headers=PROTOCOL_HEADERS)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


async def test_the_account_switch_gates_the_server(
    mcp_api: httpx.AsyncClient, app: FastAPI
) -> None:
    token = await create_account(mcp_api)

    off = await mcp_api.post(MCP_PATH, json=INITIALIZE, headers=PROTOCOL_HEADERS | bearer(token))

    assert off.status_code == 403
    assert off.json()["error"] == {
        "code": "forbidden",
        "message": "MCP access is off for this catalog. Turn it on in Settings.",
        "details": None,
        "categories": None,
    }
    await assert_refused(app, token)

    await mcp_api.patch("/api/accounts/me", json={"mcpEnabled": True}, headers=bearer(token))
    async with connect(app, token) as client:
        assert (await call(client, "summarize_catalog"))["itemCount"] == 0

    await mcp_api.patch("/api/accounts/me", json={"mcpEnabled": False}, headers=bearer(token))
    await assert_refused(app, token)


async def test_the_server_answers_under_any_host(mcp_api: httpx.AsyncClient) -> None:
    """The SDK's check of the Host header is off: nothing names the server its host, which the
    cloud's proxy routes by."""
    token = await switched_on(mcp_api)

    # `mcp_api` sends Host: test, which the SDK's own allowlist, localhost, would refuse.
    response = await mcp_api.post(
        MCP_PATH, json=INITIALIZE, headers=PROTOCOL_HEADERS | bearer(token)
    )

    assert response.status_code == 200, response.text
    assert response.json()["result"]["serverInfo"]["name"] == "minifull"


async def test_a_request_with_an_origin_header_is_refused_before_the_token_check(
    mcp_api: httpx.AsyncClient,
) -> None:
    """A browser sends an Origin header with a page's request, and no page calls the server: the
    backend refuses any Origin, before the SDK and before the token, as the protocol asks
    against DNS rebinding."""
    token = await switched_on(mcp_api)
    origin = {"Origin": "http://localhost:5173"}

    with_token = await mcp_api.post(
        MCP_PATH, json=INITIALIZE, headers=PROTOCOL_HEADERS | bearer(token) | origin
    )
    without_token = await mcp_api.post(MCP_PATH, json=INITIALIZE, headers=PROTOCOL_HEADERS | origin)

    for response in (with_token, without_token):
        assert response.status_code == 403, response.text
        assert response.json()["error"] == {
            "code": "forbidden",
            "message": "The MCP server answers no page: a request with an Origin header is refused.",
            "details": None,
            "categories": None,
        }


async def test_the_tools_read_only_the_accounts_own_items(
    mcp_api: httpx.AsyncClient, app: FastAPI
) -> None:
    token, other = await switched_on(mcp_api), await switched_on(mcp_api)
    await add_item(mcp_api, token, "Own lamp")
    await add_item(mcp_api, other, "Other lamp")
    await add_item(mcp_api, other, "Other chair")

    async with connect(app, token) as client:
        listed = await call(client, "list_items")
        found = await call(client, "search_items", query="lamp")
        first = await call(client, "get_item", item=handle(1))
        second = await failure(client, "get_item", item=handle(2))
        summary = await call(client, "summarize_catalog")
        replacements = await failure(client, "find_replacements", item=handle(2))

    assert [item["name"] for item in listed["items"]] == ["Own lamp"]
    assert [item["name"] for item in found["items"]] == ["Own lamp"]
    # Both accounts number their items from 1: the handle names the account's own item.
    assert first["name"] == "Own lamp"
    assert second == (
        f"Error executing tool get_item: No item has the ID {handle(2)}. Use the IDs that "
        "search_items and list_items return, such as 23K."
    )
    assert summary["itemCount"] == 1
    assert replacements.startswith("Error executing tool find_replacements: No item has the ID")


@pytest.mark.parametrize(
    "item",
    [
        "23",
        "lamp",
        "",
        # The first item's handle with another letter, which its digit does not fit
        handle(1)[:-1] + ("B" if handle(1)[-1] != "B" else "C"),
        handle(999),
        "x" * 100,
    ],
)
async def test_a_bad_handle_is_refused_with_the_same_error(
    mcp_api: httpx.AsyncClient, app: FastAPI, item: str
) -> None:
    token = await switched_on(mcp_api)
    await add_item(mcp_api, token, "Lamp")

    async with connect(app, token) as client:
        error = await failure(client, "get_item", item=item)

    shown = item.strip()[:16] or "(empty)"
    assert error == (
        f"Error executing tool get_item: No item has the ID {shown}. Use the IDs that "
        "search_items and list_items return, such as 23K."
    )


async def test_a_search_records_what_its_embedding_billed(
    mcp_api: httpx.AsyncClient,
    app: FastAPI,
    embeddings_route: respx.Route,
    db_connection: AsyncConnection,
) -> None:
    token, other = await switched_on(mcp_api), await switched_on(mcp_api)
    await add_item(mcp_api, token, "Lamp")
    embeddings_route.mock(
        return_value=httpx.Response(200, json=embeddings_body(vector(1), usage=EMBEDDING_USAGE))
    )

    async with connect(app, token) as client:
        await call(client, "search_items", query="lamp")
        await call(client, "list_items")

    usage = await read_usage(mcp_api, token)
    assert (usage["requestCount"], usage["totalTokens"], usage["totalCents"]) == (1, 12, 0.000024)
    assert await read_usage(mcp_api, other) == NO_USAGE


async def test_a_failure_names_what_failed_and_nothing_from_upstream(
    mcp_api: httpx.AsyncClient,
    app: FastAPI,
    embeddings_route: respx.Route,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = await switched_on(mcp_api)
    embeddings_route.mock(
        return_value=httpx.Response(500, json={"error": {"message": "secret upstream detail"}})
    )
    caplog.set_level("INFO", logger="app.main")

    async with connect(app, token) as client:
        error = await failure(client, "search_items", query="lamp")
        listed = await call(client, "list_items")

    assert error == (
        "Error executing tool search_items: The embedding request failed: provider_error."
    )
    assert listed["items"] == []
    assert await read_usage(mcp_api, token) == NO_USAGE
    lines = [
        json.loads(record.getMessage().removeprefix("request "))
        for record in caplog.records
        if record.name == "app.main"
    ]
    tool_lines = [line for line in lines if line.get("mcp_tool")]
    assert [(line["mcp_tool"], line.get("mcp_error")) for line in tool_lines] == [
        ("search_items", "The embedding request failed: provider_error."),
        ("list_items", None),
    ]
    assert not any("secret" in json.dumps(line) for line in lines)
    assert not any(token in record.getMessage() for record in caplog.records)


async def test_the_tool_names_are_the_documented_ones() -> None:
    """The docs and the help name the tools, so a rename has to reach them."""
    assert [tool.name for tool in await build_server().list_tools()] == TOOLS


def test_building_the_server_leaves_the_root_logger_as_it_was() -> None:
    """Under uvicorn the root logger has no handler, and the SDK's constructor would give it one
    at INFO, without the token filter, through which httpx logs every outgoing URL."""
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    root.handlers.clear()
    root.setLevel(logging.WARNING)
    try:
        build_server()

        assert (root.handlers, root.level) == ([], logging.WARNING)
    finally:
        root.handlers[:] = handlers
        root.setLevel(level)
