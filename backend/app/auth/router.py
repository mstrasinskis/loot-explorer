"""The routes of the accounts, the passkeys and the sign-ins (ADR-0006, ADR-0030)."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Depends

from app.auth import accounts, passkeys
from app.auth.dependencies import (
    AccountKey,
    CurrentAccount,
    CurrentCredential,
    require_client_header,
)
from app.auth.schemas import (
    AccountResponse,
    CreateAccountRequest,
    CreateAccountResponse,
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
from app.db import SessionDep, SessionmakerDep
from app.dependencies import SettingsDep
from app.errors import ApiError, error_responses
from app.models import Passkey
from app.schemas import unix_ms

router = APIRouter()


@router.post(
    "/api/accounts",
    status_code=201,
    responses=error_responses("invalid_request", "forbidden", "invalid_signup_password"),
    dependencies=[Depends(require_client_header)],
)
async def create_account(
    settings: SettingsDep, session: SessionDep, body: CreateAccountRequest | None = None
) -> CreateAccountResponse:
    """Create an account. It needs no token, and its response holds the new one.

    A server with a sign-up password creates an account only for a request that sends it, and
    answers any other with 403 `invalid_signup_password`.
    """
    given = body.signup_password if body else None
    if not accounts.signup_password_matches(settings.signup_password, given):
        message = (
            "Send the sign-up password." if given is None else "The sign-up password is wrong."
        )
        raise ApiError("invalid_signup_password", message)
    account, token = await accounts.create_account(session)
    return CreateAccountResponse(token=token, created_at=unix_ms(account.created_at))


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
    )


@router.post(
    "/api/accounts/me/token",
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def replace_token(
    account: CurrentAccount, key: AccountKey, session: SessionDep
) -> TokenResponse:
    """Replace the account's token with a new one, which seals the same account key, so no data
    changes. Only this response holds it. The old token stops working at once, on every device,
    and the passkeys and the sign-ins stay: a leaked token is replaced, not the account.
    """
    return TokenResponse(token=await accounts.replace_token(session, account, key))


@router.delete(
    "/api/accounts/me",
    status_code=204,
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def delete_account(
    account: CurrentAccount,
    session: SessionDep,
    photos: PhotoStoreDep,
    background_tasks: BackgroundTasks,
    open_session: SessionmakerDep,
) -> None:
    """Delete the account with its key, items, notes, photos, vectors, sessions and usage records.

    The token stops working at once. There is no way back.
    """
    await accounts.delete_account(session, account.id)
    background_tasks.add_task(delete_queued_photos, open_session, photos, account.id)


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
    responses=error_responses("invalid_request", "unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def register_passkey(
    body: RegisterPasskeyRequest,
    account: CurrentAccount,
    key: AccountKey,
    settings: SettingsDep,
    session: SessionDep,
) -> PasskeyResponse:
    """Add a passkey to the account, from the creation's response, the response of the `get()`
    with it, and the PRF bytes that the `get()` gave, which seal the account key for this
    passkey. A `get()` that gives no PRF bytes has nothing to send here: that device's passkeys
    cannot open the catalog.

    400 `invalid_request` for a challenge that is unknown, spent or expired, a response that
    does not verify, a `get()` of another passkey, or a passkey already added.
    """
    passkey = await passkeys.register(session, settings, account, key, body, datetime.now(UTC))
    return passkey_response(passkey)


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
    responses=error_responses("unauthorized", "forbidden", "not_found"),
    dependencies=[Depends(require_client_header)],
)
async def delete_passkey(
    passkey_id: uuid.UUID, account: CurrentAccount, session: SessionDep
) -> None:
    """Remove a passkey. The sign-ins it opened stay until they expire or are ended."""
    await passkeys.delete_passkey(session, account.id, passkey_id)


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
