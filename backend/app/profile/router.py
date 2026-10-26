from datetime import UTC, datetime

from fastapi import APIRouter, Depends

from app.auth.dependencies import AccountKey, CurrentAccount, require_client_header
from app.catalog.content import OpenNote
from app.catalog.notes import read_notes, related_item_problems, replace_notes
from app.catalog.schemas import Note
from app.db import SessionDep
from app.errors import error_responses, invalid_request
from app.profile.schemas import Profile, ProfileInput

router = APIRouter()


def _profile(stored: list[OpenNote]) -> Profile:
    return Profile(notes=[Note.model_validate(note, from_attributes=True) for note in stored])


@router.get(
    "/api/profile",
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def read_profile(account: CurrentAccount, key: AccountKey, session: SessionDep) -> Profile:
    """The notes about the person, in their order."""
    return _profile(await read_notes(session, key, account.id, None))


@router.put(
    "/api/profile",
    responses=error_responses("invalid_request", "unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def save_profile(
    profile: ProfileInput, account: CurrentAccount, key: AccountKey, session: SessionDep
) -> Profile:
    """Replace the notes about the person. The server sets the times, and the notes that the
    request repeats keep their creation times and sources."""
    problems = await related_item_problems(session, account.id, profile.notes, None)
    if problems:
        raise invalid_request(problems)
    await replace_notes(session, key, account.id, None, profile.notes, datetime.now(UTC))
    await session.commit()
    return _profile(await read_notes(session, key, account.id, None))
