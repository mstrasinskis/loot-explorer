"""The passkey routes and the sign-in (ADR-0030)."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends

from app.accounts.sign_ins import delete_sign_in, delete_sign_ins
from app.db import SessionDep
from app.dependencies import (
    AccountKey,
    CurrentAccount,
    CurrentCredential,
    SettingsDep,
    require_client_header,
)
from app.errors import error_responses
from app.models import Passkey
from app.passkeys import service
from app.passkeys.schemas import (
    PasskeyList,
    PasskeyRegistrationOptions,
    PasskeyResponse,
    RegisterPasskeyRequest,
    SignInOptions,
    SignInRequest,
    SignInResponse,
)
from app.schemas import unix_ms

router = APIRouter()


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
    return await service.registration_options(session, settings, account, datetime.now(UTC))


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
    passkey = await service.register(session, settings, account, key, body, datetime.now(UTC))
    return passkey_response(passkey)


@router.get(
    "/api/passkeys",
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def list_passkeys(account: CurrentAccount, session: SessionDep) -> PasskeyList:
    """The account's passkeys, oldest first."""
    passkeys = await service.list_passkeys(session, account.id)
    return PasskeyList(passkeys=[passkey_response(passkey) for passkey in passkeys])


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
    await service.delete_passkey(session, account.id, passkey_id)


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
    return await service.sign_in_options(session, settings, datetime.now(UTC))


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
    opened, secret = await service.sign_in(session, settings, body, datetime.now(UTC))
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
