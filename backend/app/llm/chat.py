"""The chat model of the agents, the assistant's and the Before you buy sessions': ChatOpenRouter
on an OpenRouter SDK client of our own, and the mode of an account, quick or thorough, which
picks the model (docs/adr/0038-quick-and-thorough-chats.md)."""

from dataclasses import dataclass
from typing import Annotated

import httpx
import openrouter
from fastapi import Depends, Request
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_openrouter import ChatOpenRouter
from openrouter.utils import BackoffStrategy, RetryConfig
from openrouter.utils.logger import NoOpLogger

from app.auth.dependencies import CurrentAccount
from app.config import Settings
from app.dependencies import SettingsDep
from app.errors import ApiError
from app.llm.openrouter import APP_TITLE, api_key, cost_cents
from app.schemas import Usage

# ChatOpenRouter's max_retries=0 keeps the SDK's default, which retries server errors and lost
# connections for up to an hour.
_NO_RETRIES = RetryConfig("none", BackoffStrategy(0, 0, 0, 0), retry_connection_errors=False)
# The tokens that one model call may write, its reasoning included. A turn's tool calls or its
# reply take a few hundred, so the bound is on what a call costs, not on what it says.
MAX_OUTPUT_TOKENS = 8192
# Each phase of a model call, as in httpx. The run's deadline in app/assistant/agent.py bounds the
# whole request.
MODEL_CALL_TIMEOUT_SECONDS = 30


@dataclass(frozen=True)
class ChatModel:
    """A chat model built for one use, with the OpenRouter ID that it calls, which picks the
    use's tuning and names the model in the usage."""

    id: str
    llm: BaseChatModel


def offers_chat_modes(settings: Settings) -> bool:
    """Whether the instance offers a choice of mode: a thorough model other than CHAT_MODEL."""
    return settings.thorough_chat_model != settings.chat_model


def chat_model_ids(settings: Settings) -> list[str]:
    """The IDs of the models that the chats run on, CHAT_MODEL first, each once."""
    return list(dict.fromkeys([settings.chat_model, settings.thorough_chat_model]))


def mode_model(settings: Settings, mode: str) -> str:
    """The ID of the model of the chats in `mode`: THOROUGH_CHAT_MODEL in the thorough mode, and
    CHAT_MODEL in the quick one."""
    return settings.thorough_chat_model if mode == "thorough" else settings.chat_model


def build_chat_model(
    http_client: httpx.AsyncClient,
    settings: Settings,
    model: str,
    *,
    reasoning_effort: str | None,
    timeout_seconds: float = MODEL_CALL_TIMEOUT_SECONDS,
) -> ChatOpenRouter:
    """`model`, an OpenRouter ID, at `reasoning_effort`, which the caller takes from its tuning
    for the model (app/llm/tuning.py), or at the model's own effort for None, sending through the
    app's HTTP client.

    `timeout_seconds` bounds each phase of a request, as in httpx, so the caller bounds the
    whole call with `asyncio.timeout()`. Raises ApiError without a key.
    """
    key = api_key(settings)
    client = openrouter.OpenRouter(
        api_key=key,
        # ChatOpenRouter's own client would attribute the calls to LangChain.
        x_open_router_title=APP_TITLE,
        server_url=settings.openrouter_base_url,
        async_client=http_client,
        retry_config=_NO_RETRIES,
        # Unset, the timeout of the app's client would apply, which is recognition's.
        timeout_ms=round(timeout_seconds * 1000),
        # Otherwise OPENROUTER_DEBUG makes the SDK log each request's headers, key included.
        debug_logger=NoOpLogger(),
    )
    return ChatOpenRouter(
        client=client,
        # Checked even with a client of our own, and read from the environment if left out.
        api_key=key,
        model=model,
        reasoning=None if reasoning_effort is None else {"effort": reasoning_effort},
        max_tokens=MAX_OUTPUT_TOKENS,
        # OpenRouter then skips any provider that would ignore a parameter, such as the
        # structured output.
        openrouter_provider={"require_parameters": True},
    )


def account_model(models: dict[str, ChatModel] | None, settings: Settings, mode: str) -> ChatModel:
    """The model of `models`, by their IDs, that an account in `mode` runs on. Without a key
    there are none, and the request fails with `not_configured`."""
    if models is None:
        raise ApiError("not_configured", "OPENROUTER_API_KEY is not set.")
    return models[mode_model(settings, mode)]


def get_chat_model(request: Request, account: CurrentAccount, settings: SettingsDep) -> ChatModel:
    """The assistant's model of the account's mode, among those that the lifespan in
    `app/main.py` built, which the tests override."""
    return account_model(request.app.state.assistant_models, settings, account.chat_mode)


ChatModelDep = Annotated[ChatModel, Depends(get_chat_model)]


def message_usage(message: AIMessage, model: str) -> Usage | None:
    """What OpenRouter billed for the call that returned `message`, if the response says."""
    tokens = message.usage_metadata
    if tokens is None:
        return None
    return Usage(
        model=model,
        prompt_tokens=tokens["input_tokens"],
        completion_tokens=tokens["output_tokens"],
        total_tokens=tokens["total_tokens"],
        cost_cents=cost_cents(message.response_metadata.get("cost")),
    )
