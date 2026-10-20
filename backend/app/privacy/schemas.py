"""The kinds of personal data that the privacy check of a photo names, and the response of
POST /api/photos/check."""

from typing import Literal, get_args

from pydantic import Field

from app.schemas import ApiModel, Usage

PrivacyCategory = Literal[
    "face",
    "document",
    "name",
    "address",
    "contact",
    "vehicle_plate",
    "identifying_code",
]
PRIVACY_CATEGORIES: tuple[PrivacyCategory, ...] = get_args(PrivacyCategory)


class PhotoCheckResponse(ApiModel):
    """The check found no personal data on the photo."""

    usage: Usage | None = Field(description="Null when the provider reported no usage")
