"""The routes of the accounts, the passkeys, the one-time codes and the sign-ins (ADR-0034,
ADR-0043)."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import accounts, one_time_codes, passkeys
from app.auth.cookie import end_sign_in_cookie, set_sign_in_cookie
from app.auth.dependencies import CurrentAccount, CurrentCredential, require_client_header
from app.auth.schemas import (
    AccountOptionsRequest,
    AccountResponse,
    ChatModeRequest,
    CodeSignInOptionsRequest,
    CodeSignInRequest,
    ConfirmedRequest,
    CreateAccountRequest,
    OneTimeCodeResponse,
    PasskeyList,
    PasskeyRegistrationOptions,
    PasskeyResponse,
    RegisterPasskeyRequest,
    SignInOptions,
    SignInRequest,
    SignInResponse,
)
from app.auth.sign_ins import delete_sign_in, delete_sign_ins
from app.catalog.photos import PhotoStoreDep
from app.catalog.service import count_items
from app.config import Settings
from app.db import SessionDep
from app.dependencies import SettingsDep
from app.errors import ApiError, error_responses
from app.llm.chat import offers_chat_modes
from app.models import Account, Passkey, SignIn
from app.schemas import unix_ms

router = APIRouter()


def sign_in_response(
    response: Response, settings: Settings, sign_in: SignIn, secret: str, now: datetime
) -> SignInResponse:
    """The body of a new sign-in, with its secret in the response's cookie alone."""
    set_sign_in_cookie(response, settings, secret, sign_in.expires_at, now)
    return SignInResponse(expires_at=unix_ms(sign_in.expires_at))


@router.post(
    "/api/accounts/options",
    responses=error_responses(
        "invalid_request", "forbidden", "invalid_signup_password", "signup_closed", "name_taken"
    ),
    dependencies=[Depends(require_client_header)],
)
async def account_options(
    body: AccountOptionsRequest, settings: SettingsDep, session: SessionDep
) -> PasskeyRegistrationOptions:
    """The options of the passkey that creates a catalog, for `navigator.credentials.create()`,
    with a resident key and user verification required, the ID that the account will get as the
    user handle and the name as the user's name. It needs no sign-in, and creates nothing:
    `POST /api/accounts` does. The challenge lasts five minutes.

    Sign-up closes once the instance has a catalog: without a sign-up password, a creation after
    the first gets 403 `signup_closed`; with one, every creation sends it here, or gets 403
    `invalid_signup_password`. 409 `name_taken` for a name that the instance has, whatever its
    case.
    """
    return await passkeys.account_creation_options(
        session, settings, body.name, body.signup_password, datetime.now(UTC)
    )


@router.post(
    "/api/accounts",
    status_code=201,
    responses=error_responses(
        "invalid_request", "forbidden", "invalid_signup_password", "signup_closed", "name_taken"
    ),
    dependencies=[Depends(require_client_header)],
)
async def create_account(
    body: CreateAccountRequest, response: Response, settings: SettingsDep, session: SessionDep
) -> SignInResponse:
    """Create a catalog with the passkey that the options of `POST /api/accounts/options` made,
    under the name that they took: the account, its first passkey, by its label, and a sign-in of
    this device, whose secret the response's `loot_sign_in` cookie holds, so the catalog opens.
    It needs no sign-in.

    The rules of sign-up and the name are checked again: 403 `signup_closed` or
    `invalid_signup_password` as for the options, and 409 `name_taken` for a name taken since,
    after which the device's passkey stays unused. 400 `invalid_request` for a challenge that is
    unknown, spent or expired, or a response that does not verify.
    """
    now = datetime.now(UTC)
    sign_in, secret = await passkeys.create_account(session, settings, body, now)
    return sign_in_response(response, settings, sign_in, secret, now)


@router.get(
    "/api/accounts/me",
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def read_account(
    account: CurrentAccount, settings: SettingsDep, session: SessionDep
) -> AccountResponse:
    """The account that the sign-in belongs to, and the mode of the account's chats while the
    instance offers a choice of it."""
    return AccountResponse(
        name=account.name,
        created_at=unix_ms(account.created_at),
        item_count=await count_items(session, account.id),
        chat_mode=account.chat_mode if offers_chat_modes(settings) else None,
    )


@router.put(
    "/api/accounts/me/chat-mode",
    status_code=204,
    responses=error_responses("invalid_request", "unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def set_chat_mode(
    body: ChatModeRequest, account: CurrentAccount, session: SessionDep
) -> None:
    """Choose the mode of the account's assistant and Before you buy sessions, on every device,
    from their next message: `quick`, on `CHAT_MODEL`, or `thorough`, on `THOROUGH_CHAT_MODEL`,
    which takes longer and costs more. The judge of the search for replaceable things and the
    extraction of the functions stay on `CHAT_MODEL`. A mode chosen while the instance offers no
    choice is kept, and applies once it does.
    """
    await accounts.set_chat_mode(session, account.id, body.chat_mode)


@router.delete(
    "/api/accounts/me",
    status_code=204,
    responses=error_responses("invalid_request", "unauthorized", "forbidden", "unconfirmed"),
    dependencies=[Depends(require_client_header)],
)
async def delete_account(
    account: CurrentAccount,
    session: SessionDep,
    photos: PhotoStoreDep,
    response: Response,
    settings: SettingsDep,
    body: ConfirmedRequest | None = None,
) -> None:
    """Delete the account with its items, notes, photos, vectors, sessions and usage records,
    confirmed by a passkey of the account in `confirmation`, or 403 `unconfirmed`.

    The passkeys and the sign-ins stop working at once. There is no way back. The response
    expires the sign-in's cookie, and has the browser clear its cache, which holds the pictures.
    """
    await confirm(session, settings, account, body)
    await accounts.delete_account(session, photos, account.id)
    end_sign_in_cookie(response, settings)


async def confirm(
    session: AsyncSession, settings: Settings, account: Account, body: ConfirmedRequest | None
) -> None:
    """The passkey's confirmation that a request which changes what outlives a sign-in carries,
    checked before anything else."""
    confirmation = None if body is None else body.confirmation
    await passkeys.confirm(session, settings, account, confirmation, datetime.now(UTC))


@router.post(
    "/api/confirmations/options",
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def confirmation_options(
    account: CurrentAccount, settings: SettingsDep, session: SessionDep
) -> SignInOptions:
    """The options of a confirmation by a passkey of the account, for `navigator.credentials.
    get()` with only the account's passkeys allowed, under a challenge that one confirmation
    spends: a passkey's adding or removal, a code for a new device or the catalog's deletion
    carries the assertion as its `confirmation`. The challenge lasts five minutes.
    """
    return await passkeys.confirmation_options(session, settings, account, datetime.now(UTC))


@router.post(
    "/api/one-time-codes",
    status_code=201,
    responses=error_responses("invalid_request", "unauthorized", "forbidden", "unconfirmed"),
    dependencies=[Depends(require_client_header)],
)
async def create_one_time_code(
    account: CurrentAccount,
    settings: SettingsDep,
    session: SessionDep,
    body: ConfirmedRequest | None = None,
) -> OneTimeCodeResponse:
    """A one-time code that brings in a new device, which types it with the account's name on the
    start screen and makes a passkey of its own (ADR-0043). It lives ten minutes, serves once and
    replaces the account's last code, and ends no sign-in. A passkey of the account confirms the
    request in `confirmation`, or it gets 403 `unconfirmed`. Nothing stores the code but its
    hash, and the response alone holds it.
    """
    await confirm(session, settings, account, body)
    code, expires_at = await one_time_codes.set_device_code(session, account.id, datetime.now(UTC))
    return OneTimeCodeResponse(
        code=one_time_codes.show_code(code), name=account.name, expires_at=unix_ms(expires_at)
    )


def passkey_response(passkey: Passkey) -> PasskeyResponse:
    return PasskeyResponse(
        id=str(passkey.id),
        label=passkey.label,
        backed_up=passkey.backed_up,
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
    """The options of adding a passkey, `creation` for `navigator.credentials.create()`, with a
    resident key and user verification required, the account's passkeys excluded, the account's
    ID as the user handle and its name as the user's name. The challenge lasts five minutes.
    """
    return await passkeys.registration_options(session, settings, account, datetime.now(UTC))


@router.post(
    "/api/passkeys",
    status_code=201,
    responses=error_responses("invalid_request", "unauthorized", "forbidden", "unconfirmed"),
    dependencies=[Depends(require_client_header)],
)
async def register_passkey(
    body: RegisterPasskeyRequest,
    account: CurrentAccount,
    settings: SettingsDep,
    session: SessionDep,
) -> PasskeyResponse:
    """Add a passkey to the account, from the creation's response and a label, confirmed by
    another passkey of the account in `confirmation`, or 403 `unconfirmed`.

    400 `invalid_request` for a challenge that is unknown, spent or expired, a response that
    does not verify, or a passkey already added.
    """
    await confirm(session, settings, account, body)
    passkey = await passkeys.register(session, settings, account, body, datetime.now(UTC))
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
    responses=error_responses(
        "invalid_request", "unauthorized", "forbidden", "unconfirmed", "not_found", "last_passkey"
    ),
    dependencies=[Depends(require_client_header)],
)
async def delete_passkey(
    passkey_id: uuid.UUID,
    account: CurrentAccount,
    settings: SettingsDep,
    session: SessionDep,
    body: ConfirmedRequest | None = None,
) -> None:
    """Remove a passkey, confirmed by a passkey of the account in `confirmation`, the one removed
    included, or 403 `unconfirmed`. 409 `last_passkey` for the account's last: its deletion is
    how an account ends. The sign-ins it opened stay until they expire or are ended."""
    await confirm(session, settings, account, body)
    await passkeys.delete_passkey(session, account, passkey_id)


@router.post(
    "/api/sign-ins/options",
    responses=error_responses("forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def sign_in_options(settings: SettingsDep, session: SessionDep) -> SignInOptions:
    """The options of a sign-in by a passkey, for `navigator.credentials.get()`. It needs no
    sign-in: the passkey names the account. The challenge lasts five minutes.
    """
    return await passkeys.sign_in_options(session, settings, datetime.now(UTC))


@router.post(
    "/api/sign-ins",
    status_code=201,
    responses=error_responses("invalid_request", "unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def sign_in(
    body: SignInRequest, response: Response, settings: SettingsDep, session: SessionDep
) -> SignInResponse:
    """Sign in with a passkey: open a sign-in of this device, whose secret the response's
    `loot_sign_in` cookie holds, which the browser then sends with every request to `/api` until
    the sign-in expires or is ended. A script sends the secret as the Bearer.

    401 `unauthorized` for a passkey the server does not know or a signature that does not
    verify; 400 `invalid_request` for a challenge that is unknown, spent or expired.
    """
    now = datetime.now(UTC)
    opened, secret = await passkeys.sign_in(session, settings, body, now)
    return sign_in_response(response, settings, opened, secret, now)


@router.post(
    "/api/sign-ins/code/options",
    responses=error_responses("invalid_request", "unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def code_sign_in_options(
    body: CodeSignInOptionsRequest, settings: SettingsDep, session: SessionDep
) -> PasskeyRegistrationOptions:
    """The options of the passkey that this device makes as it signs in with the account's
    one-time code, such as a recovery code that whoever runs the instance printed (ADR-0043), for
    `navigator.credentials.create()`, as adding a passkey's are. It needs no sign-in, and spends
    no code: `POST /api/sign-ins/code` does. The challenge lasts five minutes.

    401 `unauthorized` for an unknown name and for a code that is wrong or expired alike.
    """
    now = datetime.now(UTC)
    found = await one_time_codes.find_code(session, body.name, body.code, now)
    if found is None:
        raise ApiError("unauthorized", "The name or the code is wrong, or the code expired.")
    account, code_hash = found
    return await passkeys.code_sign_in_options(session, settings, account, code_hash, now)


@router.post(
    "/api/sign-ins/code",
    status_code=201,
    responses=error_responses("invalid_request", "unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def sign_in_with_code(
    body: CodeSignInRequest, response: Response, settings: SettingsDep, session: SessionDep
) -> SignInResponse:
    """Sign in with a one-time code (ADR-0043): add the passkey that the creation made, by its
    label, spend the code, and open a sign-in of this device, whose secret the response's
    `loot_sign_in` cookie holds, as a sign-in's. A recovery code ends every other sign-in of the
    account, so that a recovery by someone else is seen at once; a code from Settings ends none.

    400 `invalid_request` for a challenge that is unknown, spent or expired, a response that does
    not verify, or a passkey already added, which spend no code; 401 `unauthorized` for a code
    spent, replaced or expired since the options.
    """
    now = datetime.now(UTC)
    opened, secret = await passkeys.sign_in_with_code(session, settings, body, now)
    return sign_in_response(response, settings, opened, secret, now)


@router.delete(
    "/api/sign-ins/current",
    status_code=204,
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def end_sign_in(
    credential: CurrentCredential, response: Response, settings: SettingsDep, session: SessionDep
) -> None:
    """End the sign-in that the request carries: sign out on this device. The response expires
    the sign-in's cookie, and has the browser clear its cache, which holds the pictures."""
    await delete_sign_in(session, credential.sign_in.id)
    await session.commit()
    end_sign_in_cookie(response, settings)


@router.delete(
    "/api/sign-ins",
    status_code=204,
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def end_sign_ins(
    account: CurrentAccount, response: Response, settings: SettingsDep, session: SessionDep
) -> None:
    """End every sign-in of the account, this one included: sign out everywhere. The passkeys
    stay. The response expires this device's cookie, and has the browser clear its
    cache, which holds the pictures; the other devices' cookies open nothing any more."""
    await delete_sign_ins(session, account.id)
    await session.commit()
    end_sign_in_cookie(response, settings)
