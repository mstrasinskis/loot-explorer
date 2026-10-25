"""The target of a session, found for the person: the candidates among the catalog, or among
the items the request names, read with their replacements, the shortlist of them, and the
target that the assessment's verdicts choose. The route runs the steps one by one, so that it
can report each (app/decluttering/router.py)."""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.crypto import Key
from app.decluttering.assessment import choose_target, target_of
from app.decluttering.catalog import read_catalog
from app.decluttering.rendering import ActiveTrial, CatalogItem, CatalogNote
from app.decluttering.schemas import Assessment, Target
from app.decluttering.sessions import settled_items
from app.decluttering.shortlist import Candidate, read_candidates, shortlist
from app.decluttering.trials import active_trials
from app.errors import FieldError, invalid_request
from app.search.replacements import find_replacements
from app.search.vectors import read_function_embeddings


@dataclass(frozen=True)
class Candidates:
    """What the search step read: the catalog with the notes about the person and the active
    trials, and the candidates, the shortlist of them, or the one item the request chose, with
    its replacements, whatever they cover."""

    items: list[CatalogItem]
    profile_notes: list[CatalogNote]
    trials: list[ActiveTrial]
    listed: list[Candidate]
    # True when the request chose one item, which is the target whatever the assessment says
    chosen: bool


async def read_shortlist(
    session: AsyncSession,
    key: Key,
    account_id: uuid.UUID,
    item_ids: Sequence[uuid.UUID] | None,
    *,
    model: str,
    threshold: float,
    now: datetime,
) -> Candidates:
    """The candidates of a run: among the whole catalog, or among `item_ids`, which must be the
    account's, otherwise 400 `invalid_request` with the code `unknown_item`. One item is the
    candidate itself, with the replacements the search finds for it, even none. The items in
    a trial and the settled ones are no candidates, and the items in a trial replace nothing.
    The caller ends the transaction."""
    items, profile_notes = await read_catalog(session, key, account_id)
    trials = await active_trials(session, key, account_id)
    in_trials = {trial.item_id for trial in trials}
    by_id = {item.id: item for item in items}
    if item_ids is not None:
        unknown = [item_id for item_id in item_ids if item_id not in by_id]
        if unknown:
            message = f"{len(unknown)} of the items are not in the catalog"
            problem = FieldError(field="body.itemIds", code="unknown_item", message=message)
            raise invalid_request([problem])
    vectors = await read_function_embeddings(session, key, account_id, model)
    if item_ids is not None and len(item_ids) == 1:
        item = by_id[item_ids[0]]
        replacements = find_replacements(
            vectors, item.id, item.functions, threshold=threshold, excluded=in_trials
        )
        return Candidates(items, profile_notes, trials, [Candidate(item, replacements)], True)
    among = items if item_ids is None else [by_id[item_id] for item_id in item_ids]
    settled = await settled_items(session, account_id, now)
    candidates = read_candidates(
        vectors, among, threshold=threshold, in_trials=in_trials, settled=settled
    )
    return Candidates(items, profile_notes, trials, shortlist(candidates), False)


def pick_target(
    candidates: Candidates, assessments: Mapping[uuid.UUID, Assessment]
) -> Target | None:
    """The target among the candidates: the chosen item with its assessment, whatever its
    verdict, or the first of the shortlist that the assessment is confident about, else the
    first it is tentative about, else None."""
    if candidates.chosen:
        [candidate] = candidates.listed
        assessment = assessments.get(candidate.item.id)
        return None if assessment is None else target_of(candidate, assessment)
    return choose_target(candidates.listed, assessments)
