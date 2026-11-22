"""The stored verdicts of the search for replaceable things: what the judge said of a pair of an
account's items, with the hash of what it read (app/decluttering/judgment.py), sealed by the
account's key in its row (ADR-0028). A later search judges only the pairs without a verdict under
today's hash. Every query filters by the account."""

import uuid
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import datetime

from pydantic import BaseModel, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import models
from app.crypto import Key, place, seal_json, unseal_json
from app.db import lock_database
from app.decluttering.judgment import Verdict

PairKey = tuple[uuid.UUID, uuid.UUID]


@dataclass(frozen=True)
class StoredVerdict:
    """A verdict with the hash of what the judge read when it gave it."""

    verdict: Verdict
    input_hash: str


class _Payload(BaseModel):
    """A row's sealed JSON."""

    job: str
    first_only: str
    second_only: str
    first_can_go: bool
    second_can_go: bool
    input_hash: str


async def read_verdicts(
    session: AsyncSession, key: Key, account_id: uuid.UUID
) -> dict[PairKey, StoredVerdict]:
    """The account's stored verdicts, opened, by their pairs. A row whose JSON another version of
    the app wrote in another shape is left out, as a pair not judged yet. Raises SealError."""
    rows = await session.scalars(
        select(models.PairVerdict).where(models.PairVerdict.account_id == account_id)
    )
    verdicts: dict[PairKey, StoredVerdict] = {}
    for row in rows:
        opened = unseal_json(key, row.verdict, place("pair_verdicts", "verdict", row.id))
        try:
            payload = _Payload.model_validate(opened).model_dump()
        except ValidationError:
            continue
        input_hash = payload.pop("input_hash")
        verdicts[row.first_item_id, row.second_item_id] = StoredVerdict(
            Verdict(**payload), input_hash
        )
    return verdicts


async def store_verdicts(
    session: AsyncSession,
    key: Key,
    account_id: uuid.UUID,
    verdicts: Mapping[PairKey, StoredVerdict],
    now: datetime,
) -> int:
    """Store the verdicts, each in place of its pair's earlier one, under the database's write
    lock, and return how many were stored. A pair of which an item was deleted meanwhile is left
    out. The caller commits."""
    await lock_database(session)
    item_ids = {item_id for pair in verdicts for item_id in pair}
    present = set(
        await session.scalars(
            select(models.Item.id).where(
                models.Item.account_id == account_id, models.Item.id.in_(item_ids)
            )
        )
    )
    stored = 0
    for (first, second), verdict in verdicts.items():
        if first not in present or second not in present:
            continue
        await session.execute(
            delete(models.PairVerdict).where(
                models.PairVerdict.account_id == account_id,
                models.PairVerdict.first_item_id == first,
                models.PairVerdict.second_item_id == second,
            )
        )
        row_id = uuid.uuid4()
        payload = asdict(verdict.verdict) | {"input_hash": verdict.input_hash}
        session.add(
            models.PairVerdict(
                id=row_id,
                account_id=account_id,
                first_item_id=first,
                second_item_id=second,
                verdict=seal_json(key, payload, place("pair_verdicts", "verdict", row_id)),
                created_at=now,
            )
        )
        stored += 1
    await session.flush()
    return stored
