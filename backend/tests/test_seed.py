"""The seed command: loading the seed catalog into a new account."""

import json
import logging
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncConnection

from app import seed
from app.config import Settings
from tests.conftest import bearer, joined_session
from tests.items import list_items

pytestmark = pytest.mark.anyio

SEED_ITEMS = json.loads((seed.SEED_DIR / "items.json").read_text(encoding="utf-8"))


async def test_seed_loads_into_a_new_account(
    api: httpx.AsyncClient,
    db_connection: AsyncConnection,
    make_settings: Callable[..., Settings],
    caplog: pytest.LogCaptureFixture,
) -> None:
    photos = sorted((seed.SEED_DIR / "photos").glob("*.jpg"))

    with caplog.at_level(logging.DEBUG):
        async with joined_session(db_connection) as session:
            token = await seed.load_seed(session, make_settings().photo_dir)

    # Not even redacted, because the log filter would leave the prefix.
    assert "saccus_" not in caplog.text
    items = await list_items(api, token)
    # The server adds the times, the detected snapshot and the thumbnail.
    assert [
        {key: item[key] for key in seed_item}
        for item, seed_item in zip(items, SEED_ITEMS, strict=True)
    ] == SEED_ITEMS
    assert {item["id"] for item in items if item["thumbnail"] is not None} == {
        path.stem for path in photos
    }
    for path in photos:
        response = await api.get(f"/api/items/{path.stem}/photo", headers=bearer(token))
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/jpeg"
        assert response.content == path.read_bytes()


def test_seed_items_are_checked_as_the_api_checks_a_request_body(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    items = [SEED_ITEMS[0] | {"weight": "0.3"}]
    (tmp_path / "items.json").write_text(json.dumps(items), encoding="utf-8")
    monkeypatch.setattr(seed, "SEED_DIR", tmp_path)

    with pytest.raises(ValidationError, match="weight"):
        seed.read_seed_items()
