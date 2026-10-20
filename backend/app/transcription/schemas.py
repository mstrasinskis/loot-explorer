"""The response model of POST /api/transcribe."""

from pydantic import Field

from app.schemas import ApiModel, Usage


class TranscriptionResponse(ApiModel):
    text: str = Field(
        description="What the recording says, in the language it was spoken in, trimmed. Empty "
        "when the model heard no speech."
    )
    usage: Usage | None = Field(description="Null when the provider reported no usage")
