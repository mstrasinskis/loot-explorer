"""The API models of the profile routes: the notes about the person."""

from typing import Annotated

from pydantic import AfterValidator, Field

from app.catalog.fields import MAX_NOTES_PER_PERSON
from app.catalog.schemas import Note, NoteInput, check_unique_notes
from app.schemas import ApiModel, StrictApiModel


class ProfileInput(StrictApiModel):
    """The notes about the person, as a client saves them."""

    notes: Annotated[
        list[NoteInput],
        Field(max_length=MAX_NOTES_PER_PERSON, description="In the order they are shown"),
        AfterValidator(check_unique_notes),
    ]


class Profile(ApiModel):
    """The notes about the person, as saved."""

    notes: list[Note]
