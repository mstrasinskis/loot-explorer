"""The API models of the account, password, passkey and sign-in routes (ADR-0034).

The WebAuthn options and responses travel as the JSON that the browser's `PublicKeyCredential`
makes and reads, with every byte string base64url-encoded, which py_webauthn parses and makes.
"""

from typing import Annotated, Any, Literal

from pydantic import AfterValidator, Field, StringConstraints
from pydantic_core import PydanticCustomError

from app.auth.names import MAX_NAME_LENGTH, MIN_NAME_LENGTH
from app.auth.passwords import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from app.catalog.fields import Storable
from app.config import MAX_SIGNUP_PASSWORD_LENGTH
from app.schemas import ApiModel, StrictApiModel


def _check_trimmed(value: str) -> str:
    if value != value.strip():
        raise PydanticCustomError("untrimmed_name", "A name must not start or end with a space")
    return value


# As the item's fields, the name is rejected rather than normalized: the frontend trims it.
AccountName = Annotated[
    str,
    StringConstraints(min_length=MIN_NAME_LENGTH, max_length=MAX_NAME_LENGTH),
    Storable,
    AfterValidator(_check_trimmed),
]
# A password as a creation or a change sets it: no rule on what its characters are.
NewPassword = Annotated[
    str,
    StringConstraints(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH),
    Storable,
]
# A password as a sign-in or a confirmation sends it: a wrong one is wrong, whatever its length.
GivenPassword = Annotated[str, StringConstraints(max_length=MAX_PASSWORD_LENGTH), Storable]


class CreateAccountRequest(StrictApiModel):
    name: AccountName = Field(
        description="The person's choice, unique on the instance whatever its case. No email "
        "address: nothing sends mail."
    )
    password: NewPassword
    signup_password: str | None = Field(
        default=None,
        max_length=MAX_SIGNUP_PASSWORD_LENGTH,
        description="The instance's sign-up password, if it has one. An instance without one "
        "ignores it.",
    )


class PasswordSignInRequest(StrictApiModel):
    name: str = Field(max_length=MAX_NAME_LENGTH)
    password: GivenPassword


class SignInResponse(ApiModel):
    """The response's `loot_sign_in` cookie carries the sign-in's secret, which no body holds."""

    expires_at: int = Field(description="Unix milliseconds")


# The modes of an account's chats, the assistant and the Before you buy sessions, each on a
# model of its own (docs/adr/0038-quick-and-thorough-chats.md)
ChatMode = Literal["quick", "thorough"]


class AccountResponse(ApiModel):
    name: str
    created_at: int = Field(description="Unix milliseconds")
    item_count: int
    signed_in_by: Literal["password", "passkey"] = Field(
        description="What opened the request's sign-in: the password or a passkey"
    )
    chat_mode: ChatMode | None = Field(
        description="The mode of the assistant and the Before you buy sessions that the account "
        "chose, `thorough` by default, or null when the instance offers no choice"
    )


class ChatModeRequest(StrictApiModel):
    chat_mode: ChatMode


class ConfirmedRequest(StrictApiModel):
    """A request that outlives a sign-in: it carries the current password."""

    password: GivenPassword | None = Field(
        default=None,
        description="The account's current password, whichever way the sign-in opened. Without "
        "it, or with a wrong one, the request gets 403 `invalid_password`.",
    )


class ChangePasswordRequest(ConfirmedRequest):
    new_password: NewPassword


MAX_LABEL_LENGTH = 40


def _check_label_not_blank(value: str) -> str:
    if not value.strip():
        raise PydanticCustomError("blank_label", "A passkey needs a name")
    return value


# As the item's fields, the label is rejected rather than normalized: the frontend trims it.
PasskeyLabel = Annotated[
    str,
    StringConstraints(max_length=MAX_LABEL_LENGTH),
    Storable,
    AfterValidator(_check_label_not_blank),
]

WebAuthnJson = Annotated[
    dict[str, Any], Field(description="WebAuthn's JSON, as the browser makes it")
]


class PasskeyRegistrationOptions(ApiModel):
    creation: dict[str, Any] = Field(
        description="`PublicKeyCredentialCreationOptions` as JSON, for `navigator.credentials."
        "create()`, with a challenge that lasts five minutes"
    )


class RegisterPasskeyRequest(ConfirmedRequest):
    label: PasskeyLabel = Field(description="What the person calls it, such as the device")
    registration: WebAuthnJson = Field(
        description="The `PublicKeyCredential` of the creation as JSON: `id`, `rawId`, `type` "
        "and `response` with `clientDataJSON` and `attestationObject`"
    )


class PasskeyResponse(ApiModel):
    id: str
    label: str
    created_at: int = Field(description="Unix milliseconds")
    last_used_at: int | None = Field(description="Unix milliseconds of the last sign-in, or null")


class PasskeyList(ApiModel):
    passkeys: list[PasskeyResponse]


class SignInOptions(ApiModel):
    request: dict[str, Any] = Field(
        description="`PublicKeyCredentialRequestOptions` as JSON, for `navigator.credentials."
        "get()` with any passkey of the site, with a challenge that lasts five minutes"
    )


class SignInRequest(StrictApiModel):
    assertion: WebAuthnJson = Field(
        description="The `PublicKeyCredential` of the `get()` as JSON: `id`, `rawId`, `type` and "
        "`response` with `clientDataJSON`, `authenticatorData`, `signature` and `userHandle`"
    )


# The longest one-time code that a person may type: its sixteen characters, with a space or two
# between its groups (app/auth/one_time_codes.py)
MAX_TYPED_CODE_LENGTH = 40


class CodeSignInOptionsRequest(StrictApiModel):
    name: str = Field(
        max_length=MAX_NAME_LENGTH, description="The account's name, whatever its case"
    )
    code: str = Field(
        max_length=MAX_TYPED_CODE_LENGTH,
        description="The account's one-time code as the person typed it: either case, with or "
        "without the spaces or hyphens between its groups",
    )


class CodeSignInRequest(StrictApiModel):
    label: PasskeyLabel = Field(
        description="What the person calls the new passkey, such as the device"
    )
    registration: WebAuthnJson = Field(
        description="The `PublicKeyCredential` of the creation with the options of "
        "`POST /api/sign-ins/code/options`, as JSON"
    )


class PasswordResetRequest(StrictApiModel):
    assertion: WebAuthnJson = Field(
        description="The `PublicKeyCredential` of the `get()` with the options of "
        "`POST /api/password-resets/options`, as a sign-in's"
    )
    new_password: NewPassword
