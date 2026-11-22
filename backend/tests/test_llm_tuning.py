"""The tunings by model of app/llm/tuning.py: which tuning a chat model runs on, and that each
use of the chat model holds one for the default model."""

from collections.abc import Mapping

import pytest

from app.assistant.prompt import ASSISTANT_TUNINGS
from app.assistant.summary import SUMMARY_TUNINGS
from app.before_you_buy.prompt import BEFORE_YOU_BUY_TUNINGS
from app.config import DEFAULT_CHAT_MODEL, Settings
from app.decluttering.judgment import JUDGE_TUNINGS
from app.functions.extraction import EXTRACTION_TUNINGS
from app.llm.tuning import Tuning, tuned_for, tuning_model

OF_THE_DEFAULT = Tuning(prompt="The default model's prompt.", reasoning_effort="none")
OWN = Tuning(prompt="Another prompt.", reasoning_effort="low")
TUNINGS = {DEFAULT_CHAT_MODEL: OF_THE_DEFAULT, "another/model": OWN}


def test_a_model_runs_on_its_own_tuning_by_its_exact_id() -> None:
    assert tuned_for(TUNINGS, "another/model") is OWN
    assert tuning_model(TUNINGS, "another/model") == "another/model"
    assert tuned_for(TUNINGS, DEFAULT_CHAT_MODEL) is OF_THE_DEFAULT


@pytest.mark.parametrize("model", ["a-third/model", "another/model-2", "another/model:free"])
def test_a_model_without_a_tuning_runs_on_the_default_models(model: str) -> None:
    # A later model of a family, or a variant of a model, is another model: nothing measured it.
    assert tuned_for(TUNINGS, model) is OF_THE_DEFAULT
    assert tuning_model(TUNINGS, model) == DEFAULT_CHAT_MODEL


@pytest.mark.parametrize(
    "tunings",
    [ASSISTANT_TUNINGS, BEFORE_YOU_BUY_TUNINGS, JUDGE_TUNINGS, EXTRACTION_TUNINGS, SUMMARY_TUNINGS],
    ids=["assistant", "before-you-buy", "judge", "extraction", "summary"],
)
def test_every_use_of_the_chat_model_has_a_tuning_for_the_default_model(
    tunings: Mapping[str, Tuning],
) -> None:
    assert DEFAULT_CHAT_MODEL in tunings
    for tuning in tunings.values():
        assert tuning.prompt.strip()
        assert tuning.reasoning_effort


def test_the_default_chat_model_is_the_one_of_an_instance_that_sets_none() -> None:
    assert Settings.model_fields["chat_model"].default == DEFAULT_CHAT_MODEL
