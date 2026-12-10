"""What the app tunes for a chat model, kept by the model's OpenRouter ID
(docs/adr/0037-tunings-by-model.md). Each use of CHAT_MODEL, the assistant, the Before you buy
sessions, the judge of the search for replaceable things, the extraction of the functions and the
summary of the assistant's conversation, keeps its prompt and its reasoning effort in a tuning per
model, beside the code that calls the model. A change of CHAT_MODEL so changes them with it, and
work on one model's prompt leaves another's as it was."""

from collections.abc import Mapping
from dataclasses import dataclass, replace

from app.config import DEFAULT_CHAT_MODEL


@dataclass(frozen=True)
class Tuning:
    """A use of the chat model as tuned for one model: its prompt and its reasoning effort, or
    None for the model's own default effort."""

    prompt: str
    reasoning_effort: str | None


def tuning_model(tunings: Mapping[str, object], model: str) -> str:
    """The model whose tuning `model` runs on: its own, by its exact ID, or the default chat
    model's. A prompt tuned for one model is no other's, a later model of its family included,
    until a run has measured it there."""
    return model if model in tunings else DEFAULT_CHAT_MODEL


def tuned_for[T: Tuning](tunings: Mapping[str, T], model: str) -> T:
    """The tuning that `model` runs on: its own, or the default chat model's prompt at the model's
    own default reasoning effort. An effort is a value that one model was measured at, and
    another may lack it: a model whose reasoning cannot be turned off refuses the assistant's
    `none`, and every request of the use would fail."""
    if model in tunings:
        return tunings[model]
    return replace(tunings[DEFAULT_CHAT_MODEL], reasoning_effort=None)


def reasoning_field(tuning: Tuning) -> dict[str, object]:
    """The `reasoning` of a request body at the tuning's effort, or none at the model's own."""
    if tuning.reasoning_effort is None:
        return {}
    return {"reasoning": {"effort": tuning.reasoning_effort}}
