"""The chat model for the assistant: ChatOpenRouter on an OpenRouter SDK client of our own."""

from typing import Annotated

import httpx
import openrouter
from fastapi import Depends, Request
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_openrouter import ChatOpenRouter
from openrouter.utils import BackoffStrategy, RetryConfig
from openrouter.utils.logger import NoOpLogger

from app.config import Settings
from app.errors import ApiError
from app.llm.openrouter import APP_TITLE, api_key, cost_cents
from app.schemas import Usage

# ChatOpenRouter's max_retries=0 keeps the SDK's default, which retries server errors and lost
# connections for up to an hour.
_NO_RETRIES = RetryConfig("none", BackoffStrategy(0, 0, 0, 0), retry_connection_errors=False)
# The lowest reasoning effort of CHAT_MODEL. A switch to a model without `none`, such as a Gemini
# Flash model, whose lowest is `low`, changes this too.
REASONING_EFFORT = "none"
# The tokens that one model call may write, its reasoning included. A turn's tool calls or its
# reply take a few hundred, so the bound is on what a call costs, not on what it says.
MAX_OUTPUT_TOKENS = 8192
# Each phase of a model call, as in httpx. The run's deadline in app/assistant/agent.py bounds the
# whole request.
MODEL_CALL_TIMEOUT_SECONDS = 30


def build_chat_model(
    http_client: httpx.AsyncClient,
    settings: Settings,
    *,
    timeout_seconds: float = MODEL_CALL_TIMEOUT_SECONDS,
    reasoning_effort: str = REASONING_EFFORT,
) -> ChatOpenRouter:
    """CHAT_MODEL at `reasoning_effort`, sending through the app's HTTP client.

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
        model=settings.chat_model,
        reasoning={"effort": reasoning_effort},
        max_tokens=MAX_OUTPUT_TOKENS,
        # OpenRouter then skips any provider that would ignore a parameter, such as the
        # structured output.
        openrouter_provider={"require_parameters": True},
    )


def get_chat_model(request: Request) -> BaseChatModel:
    """The model that the lifespan in `app/main.py` built, which the tests override. Without a
    key there is none, and the request fails with `not_configured`."""
    model: BaseChatModel | None = request.app.state.chat_model
    if model is None:
        raise ApiError("not_configured", "OPENROUTER_API_KEY is not set.")
    return model


ChatModelDep = Annotated[BaseChatModel, Depends(get_chat_model)]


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
