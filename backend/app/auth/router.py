"""The routes of the accounts, the passkeys and the sign-ins (ADR-0006, ADR-0030)."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends

from app.auth import accounts, passkeys
from app.auth.dependencies import (
    AccountKey,
    CurrentAccount,
    CurrentCredential,
    confirm,
    require_client_header,
)
from app.auth.schemas import (
    AccountResponse,
    ConfirmationOptions,
    ConfirmedRequest,
    CreateAccountRequest,
    CreateAccountResponse,
    CreateAccountWithPasskeyRequest,
    CreateAccountWithPasskeyResponse,
    PasskeyList,
    PasskeyRegistrationOptions,
    PasskeyResponse,
    RegisterPasskeyRequest,
    SignInOptions,
    SignInRequest,
    SignInResponse,
    TokenResponse,
)
from app.auth.sign_ins import delete_sign_in, delete_sign_ins
from app.catalog.photo_deletions import delete_queued_photos
from app.catalog.photos import PhotoStoreDep
from app.catalog.service import count_items
from app.config import Settings
from app.db import SessionDep, SessionmakerDep
from app.dependencies import SettingsDep
from app.errors import ApiError, error_responses
from app.models import Passkey
from app.schemas import unix_ms

router = APIRouter()


def _check_signup_password(settings: Settings, given: str | None) -> None:
    """A server with a sign-up password creates an account only for a request that sends it, and
    answers any other with 403 `invalid_signup_password`."""
    if not accounts.signup_password_matches(settings.signup_password, given):
        message = (
            "Send the sign-up password." if given is None else "The sign-up password is wrong."
        )
        raise ApiError("invalid_signup_password", message)


@router.post(
    "/api/accounts",
    status_code=201,
    responses=error_responses("invalid_request", "forbidden", "invalid_signup_password"),
    dependencies=[Depends(require_client_header)],
)
async def create_account(
    settings: SettingsDep, session: SessionDep, body: CreateAccountRequest | None = None
) -> CreateAccountResponse:
    """Create an account with a token. It needs no token, and its response holds the new one.

    A server with a sign-up password creates an account only for a request that sends it, and
    answers any other with 403 `invalid_signup_password`.
    """
    _check_signup_password(settings, body.signup_password if body else None)
    account, token = await accounts.create_account(session)
    return CreateAccountResponse(token=token, created_at=unix_ms(account.created_at))


@router.post(
    "/api/accounts/with-passkey/options",
    responses=error_responses("invalid_request", "forbidden", "invalid_signup_password"),
    dependencies=[Depends(require_client_header)],
)
async def account_creation_options(
    settings: SettingsDep, session: SessionDep, body: CreateAccountRequest | None = None
) -> PasskeyRegistrationOptions:
    """The options of creating a catalog with a passkey, which needs no token: `creation` for
    `navigator.credentials.create()` with the PRF extension asked for, then `assertion` for a
    `get()` with the new passkey alone and `prf.eval.first` set to `prfSalt`, whose result
    `POST /api/accounts/with-passkey` takes. The user handle is the ID that the account will get.
    Both challenges last five minutes.

    A server with a sign-up password gives the options only for a request that sends it, and
    answers any other with 403 `invalid_signup_password`, so that no stranger starts a ceremony.
    """
    _check_signup_password(settings, body.signup_password if body else None)
    return await passkeys.creation_options(session, settings, datetime.now(UTC))


@router.post(
    "/api/accounts/with-passkey",
    status_code=201,
    responses=error_responses("invalid_request", "forbidden", "invalid_signup_password"),
    dependencies=[Depends(require_client_header)],
)
async def create_account_with_passkey(
    body: CreateAccountWithPasskeyRequest, settings: SettingsDep, session: SessionDep
) -> CreateAccountWithPasskeyResponse:
    """Create a catalog with a passkey, from the creation's response, the response of the `get()`
    with it, the PRF bytes that the `get()` gave, which seal the new account key for this
    passkey, and the passkey's name. The account has no token: its passkeys open it, and
    `POST /api/accounts/me/token` makes a backup token. The response holds the sign-in's secret
    of this device, as `POST /api/sign-ins` does.

    400 `invalid_request` for a challenge that is unknown, spent, expired or another ceremony's,
    a response that does not verify, a `get()` of another passkey, a user handle that is not the
    ID the options gave, or a passkey already added to an account. A server with a sign-up
    password needs it here too.
    """
    _check_signup_password(settings, body.signup_password)
    account, sign_in, secret = await passkeys.create_with_passkey(
        session, settings, body, datetime.now(UTC)
    )
    return CreateAccountWithPasskeyResponse(
        secret=secret,
        expires_at=unix_ms(sign_in.expires_at),
        created_at=unix_ms(account.created_at),
    )


@router.get(
    "/api/accounts/me",
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def read_account(credential: CurrentCredential, session: SessionDep) -> AccountResponse:
    """The account that the token or the sign-in belongs to."""
    return AccountResponse(
        created_at=unix_ms(credential.account.created_at),
        item_count=await count_items(session, credential.account.id),
        signed_in_by="token" if credential.sign_in is None else "passkey",
        has_token=credential.account.token_hash is not None,
    )


@router.post(
    "/api/accounts/me/token",
    responses=error_responses(
        "invalid_request", "unauthorized", "forbidden", "confirmation_required"
    ),
    dependencies=[Depends(require_client_header)],
)
async def make_token(
    credential: CurrentCredential,
    key: AccountKey,
    settings: SettingsDep,
    session: SessionDep,
    body: ConfirmedRequest | None = None,
) -> TokenResponse:
    """Make a token for the account, which seals the same account key, so no data changes: a
    backup key for a catalog created with a passkey, or a new token in place of the one the
    account had, which stops working at once, on every device. Only this response holds it. The
    passkeys and the sign-ins stay: a leaked token is replaced, not the account.

    From a sign-in, the request carries a `confirmation` by a passkey of the catalog, or gets
    403 `confirmation_required`; with the token, it needs none.
    """
    await confirm(
        session, settings, credential, body.confirmation if body else None, datetime.now(UTC)
    )
    return TokenResponse(token=await accounts.make_token(session, credential.account, key))


@router.delete(
    "/api/accounts/me/token",
    status_code=204,
    responses=error_responses(
        "invalid_request", "unauthorized", "forbidden", "confirmation_required"
    ),
    dependencies=[Depends(require_client_header)],
)
async def delete_token(
    credential: CurrentCredential,
    settings: SettingsDep,
    session: SessionDep,
    body: ConfirmedRequest | None = None,
) -> None:
    """Remove the account's token, so that its passkeys alone open the catalog, from a sign-in
    with a `confirmation` by a passkey of the catalog, or 403 `confirmation_required`. 400
    `invalid_request` when the request carries the token itself, which cannot remove itself, or
    when the account has no passkey, so that the token is its only key.
    """
    if credential.sign_in is None:
        raise ApiError(
            "invalid_request",
            "The token cannot remove itself. Sign in with a passkey to remove it.",
        )
    await confirm(
        session, settings, credential, body.confirmation if body else None, datetime.now(UTC)
    )
    await accounts.delete_token(session, credential.account)


@router.delete(
    "/api/accounts/me",
    status_code=204,
    responses=error_responses(
        "invalid_request", "unauthorized", "forbidden", "confirmation_required"
    ),
    dependencies=[Depends(require_client_header)],
)
async def delete_account(
    credential: CurrentCredential,
    settings: SettingsDep,
    session: SessionDep,
    photos: PhotoStoreDep,
    background_tasks: BackgroundTasks,
    open_session: SessionmakerDep,
    body: ConfirmedRequest | None = None,
) -> None:
    """Delete the account with its key, items, notes, photos, vectors, sessions and usage records.

    The token, the passkeys and the sign-ins stop working at once. There is no way back. From a
    sign-in, the request carries a `confirmation` by a passkey of the catalog, or gets 403
    `confirmation_required`; with the token, it needs none.
    """
    account_id = credential.account.id
    await confirm(
        session, settings, credential, body.confirmation if body else None, datetime.now(UTC)
    )
    await accounts.delete_account(session, account_id)
    background_tasks.add_task(delete_queued_photos, open_session, photos, account_id)


def passkey_response(passkey: Passkey) -> PasskeyResponse:
    return PasskeyResponse(
        id=str(passkey.id),
        label=passkey.label,
        created_at=unix_ms(passkey.created_at),
        last_used_at=None if passkey.last_used_at is None else unix_ms(passkey.last_used_at),
    )


@router.post(
    "/api/passkeys/options",
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def passkey_options(
    account: CurrentAccount, settings: SettingsDep, session: SessionDep
) -> PasskeyRegistrationOptions:
    """The options of adding a passkey: `creation` for `navigator.credentials.create()` with the
    PRF extension asked for, then `assertion` for a `get()` with the new passkey alone and
    `prf.eval.first` set to `prfSalt`, whose result `POST /api/passkeys` takes. Both challenges
    last five minutes.
    """
    return await passkeys.registration_options(session, settings, account, datetime.now(UTC))


@router.post(
    "/api/passkeys",
    status_code=201,
    responses=error_responses(
        "invalid_request", "unauthorized", "forbidden", "confirmation_required"
    ),
    dependencies=[Depends(require_client_header)],
)
async def register_passkey(
    body: RegisterPasskeyRequest,
    credential: CurrentCredential,
    key: AccountKey,
    settings: SettingsDep,
    session: SessionDep,
) -> PasskeyResponse:
    """Add a passkey to the account, from the creation's response, the response of the `get()`
    with it, and the PRF bytes that the `get()` gave, which seal the account key for this
    passkey. A `get()` that gives no PRF bytes has nothing to send here: that device's passkeys
    cannot open the catalog. From a sign-in, the request carries a `confirmation` by a passkey
    the catalog has, or gets 403 `confirmation_required`; with the token, it needs none.

    400 `invalid_request` for a challenge that is unknown, spent or expired, a response that
    does not verify, a `get()` of another passkey, or a passkey already added.
    """
    now = datetime.now(UTC)
    await confirm(session, settings, credential, body.confirmation, now)
    passkey = await passkeys.register(session, settings, credential.account, key, body, now)
    return passkey_response(passkey)


@router.post(
    "/api/passkeys/confirmations/options",
    responses=error_responses("invalid_request", "unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def confirmation_options(
    account: CurrentAccount, settings: SettingsDep, session: SessionDep
) -> ConfirmationOptions:
    """The options of confirming a request from a sign-in with a passkey of the catalog:
    `request` for `navigator.credentials.get()` with the catalog's passkeys alone and no PRF,
    whose `PublicKeyCredential` as JSON goes as `confirmation` in the request it confirms, within
    five minutes, once. The requests that need one from a sign-in: `POST` and `DELETE
    /api/accounts/me/token`, `DELETE /api/accounts/me`, `POST /api/passkeys` and `DELETE
    /api/passkeys/{passkey_id}`; the token needs none.

    400 `invalid_request` for a catalog without a passkey, whose token alone changes its keys.
    """
    return await passkeys.confirmation_options(session, settings, account, datetime.now(UTC))


@router.get(
    "/api/passkeys",
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def list_passkeys(account: CurrentAccount, session: SessionDep) -> PasskeyList:
    """The account's passkeys, oldest first."""
    rows = await passkeys.list_passkeys(session, account.id)
    return PasskeyList(passkeys=[passkey_response(passkey) for passkey in rows])


@router.delete(
    "/api/passkeys/{passkey_id}",
    status_code=204,
    responses=error_responses(
        "invalid_request", "unauthorized", "forbidden", "confirmation_required", "not_found"
    ),
    dependencies=[Depends(require_client_header)],
)
async def delete_passkey(
    passkey_id: uuid.UUID,
    credential: CurrentCredential,
    settings: SettingsDep,
    session: SessionDep,
    body: ConfirmedRequest | None = None,
) -> None:
    """Remove a passkey. The sign-ins it opened stay until they expire or are ended. From a
    sign-in, the request carries a `confirmation` by a passkey of the catalog, this one
    included, or gets 403 `confirmation_required`; with the token, it needs none. 400
    `invalid_request` for the last passkey of an account without a token, the only key to the
    catalog."""
    await confirm(
        session, settings, credential, body.confirmation if body else None, datetime.now(UTC)
    )
    await passkeys.delete_passkey(session, credential.account, passkey_id)


@router.post(
    "/api/sign-ins/options",
    responses=error_responses("forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def sign_in_options(settings: SettingsDep, session: SessionDep) -> SignInOptions:
    """The options of a sign-in by a passkey, for `navigator.credentials.get()` with
    `prf.eval.first` set to `prfSalt`. It needs no token: the passkey names the account. The
    challenge lasts five minutes.
    """
    return await passkeys.sign_in_options(session, settings, datetime.now(UTC))


@router.post(
    "/api/sign-ins",
    status_code=201,
    responses=error_responses("invalid_request", "unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def sign_in(
    body: SignInRequest, settings: SettingsDep, session: SessionDep
) -> SignInResponse:
    """Sign in with a passkey: open a sign-in of this device, whose secret the response holds and
    every request then carries as the Bearer, until it expires or is ended. It needs no token.

    401 `unauthorized` for a passkey the server does not know, a signature that does not verify
    or PRF bytes that do not open the account key; 400 `invalid_request` for a challenge that is
    unknown, spent or expired.
    """
    opened, secret = await passkeys.sign_in(session, settings, body, datetime.now(UTC))
    return SignInResponse(secret=secret, expires_at=unix_ms(opened.expires_at))


@router.delete(
    "/api/sign-ins/current",
    status_code=204,
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def end_sign_in(credential: CurrentCredential, session: SessionDep) -> None:
    """End the sign-in that the request carries: sign out on this device. A request that carries
    the token ends nothing."""
    if credential.sign_in is not None:
        await delete_sign_in(session, credential.sign_in.id)
        await session.commit()


@router.delete(
    "/api/sign-ins",
    status_code=204,
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def end_sign_ins(account: CurrentAccount, session: SessionDep) -> None:
    """End every sign-in of the account: sign out everywhere. The token and the passkeys stay."""
    await delete_sign_ins(session, account.id)
    await session.commit()
