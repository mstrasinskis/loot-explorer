"""The API models of the account, passkey and sign-in routes (ADR-0006, ADR-0030).

The WebAuthn options and responses travel as the JSON that the browser's `PublicKeyCredential`
makes and reads, with every byte string base64url-encoded, which py_webauthn parses and makes.
"""

from typing import Annotated, Any, Literal

from pydantic import AfterValidator, Field, StringConstraints
from pydantic_core import PydanticCustomError

from app.catalog.fields import Storable
from app.config import MAX_SIGNUP_PASSWORD_LENGTH
from app.schemas import ApiModel, StrictApiModel


class CreateAccountRequest(StrictApiModel):
    signup_password: str | None = Field(
        default=None,
        max_length=MAX_SIGNUP_PASSWORD_LENGTH,
        description="The server's sign-up password, if it has one. A server without one ignores "
        "it.",
    )


class CreateAccountResponse(ApiModel):
    token: str = Field(
        description="The account's credential, beside the passkeys that Settings adds. Only "
        "the token's replacement answers with another, and a lost token cannot be recovered."
    )
    created_at: int = Field(description="Unix milliseconds")


class AccountResponse(ApiModel):
    created_at: int = Field(description="Unix milliseconds")
    item_count: int
    signed_in_by: Literal["token", "passkey"] = Field(
        description="What the request's Bearer secret is: the account's token, or a sign-in "
        "that a passkey opened, which expires."
    )


class TokenResponse(ApiModel):
    token: str = Field(
        description="The account's new token, which only this response holds. The old one "
        "stopped working, and the passkeys and the sign-ins stay."
    )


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
    assertion: dict[str, Any] = Field(
        description="`PublicKeyCredentialRequestOptions` as JSON, for the `get()` with the new "
        "passkey that follows the creation at once, with a challenge of its own"
    )
    prf_salt: str = Field(
        description="The input of the PRF extension, base64url, the same for every passkey: "
        "`prf.eval.first` of the `get()`"
    )


class RegisterPasskeyRequest(StrictApiModel):
    label: PasskeyLabel = Field(description="What the person calls it, such as the device")
    registration: WebAuthnJson = Field(
        description="The `PublicKeyCredential` of the creation as JSON: `id`, `rawId`, `type` "
        "and `response` with `clientDataJSON` and `attestationObject`"
    )
    assertion: WebAuthnJson = Field(
        description="The `PublicKeyCredential` of the `get()` with the new passkey as JSON: "
        "`id`, `rawId`, `type` and `response` with `clientDataJSON`, `authenticatorData`, "
        "`signature` and `userHandle`"
    )
    prf: str = Field(
        description="`prf.results.first` of that `get()`, base64url: 32 bytes that only the "
        "passkey derives, which seal the account key for this passkey"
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
    prf_salt: str = Field(description="The input of the PRF extension, base64url")


class SignInRequest(StrictApiModel):
    assertion: WebAuthnJson = Field(
        description="The `PublicKeyCredential` of the `get()` as JSON, as in a registration"
    )
    prf: str = Field(description="`prf.results.first` of the `get()`, base64url")


class SignInResponse(ApiModel):
    secret: str = Field(
        description="The sign-in's secret, in the token's format: the Bearer of every request "
        "from this device until it expires or is ended. No other response holds it."
    )
    expires_at: int = Field(description="Unix milliseconds")
