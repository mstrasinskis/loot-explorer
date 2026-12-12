"""The routes of the accounts, the passwords, the passkeys and the sign-ins (ADR-0034), and of
the sign-in with a one-time code (ADR-0043)."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Response

from app.auth import accounts, one_time_codes, passkeys
from app.auth.cookie import end_sign_in_cookie, set_sign_in_cookie
from app.auth.dependencies import (
    CurrentAccount,
    CurrentCredential,
    PasswordGuessesDep,
    SignInChecksDep,
    require_client_header,
)
from app.auth.passwords import hash_password
from app.auth.schemas import (
    AccountResponse,
    ChangePasswordRequest,
    ChatModeRequest,
    CodeSignInOptionsRequest,
    CodeSignInRequest,
    ConfirmedRequest,
    CreateAccountRequest,
    PasskeyList,
    PasskeyRegistrationOptions,
    PasskeyResponse,
    PasswordResetRequest,
    PasswordSignInRequest,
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
from app.models import Passkey, SignIn
from app.schemas import unix_ms

router = APIRouter()


def sign_in_response(
    response: Response, settings: Settings, sign_in: SignIn, secret: str, now: datetime
) -> SignInResponse:
    """The body of a new sign-in, with its secret in the response's cookie alone."""
    set_sign_in_cookie(response, settings, secret, sign_in.expires_at, now)
    return SignInResponse(expires_at=unix_ms(sign_in.expires_at))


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
    """Create a catalog with a name and a password: the account and a sign-in of this device,
    whose secret the response's `loot_sign_in` cookie holds, so the catalog opens. It needs no
    sign-in.

    Sign-up closes once the instance has a catalog: without a sign-up password, a creation after
    the first gets 403 `signup_closed`; with one, every creation sends it, or gets 403
    `invalid_signup_password`. 409 `name_taken` for a name that the instance has, whatever its
    case.
    """
    now = datetime.now(UTC)
    sign_in, secret = await accounts.create_account(
        session,
        settings,
        body.name,
        body.password,
        body.signup_password,
        now,
    )
    return sign_in_response(response, settings, sign_in, secret, now)


@router.get(
    "/api/accounts/me",
    responses=error_responses("unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def read_account(
    credential: CurrentCredential, settings: SettingsDep, session: SessionDep
) -> AccountResponse:
    """The account that the sign-in belongs to, what opened the sign-in, and the mode of the
    account's chats while the instance offers a choice of it."""
    account = credential.account
    return AccountResponse(
        name=account.name,
        created_at=unix_ms(account.created_at),
        item_count=await count_items(session, account.id),
        signed_in_by="passkey" if credential.sign_in.signed_in_by == "passkey" else "password",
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


@router.put(
    "/api/accounts/me/password",
    status_code=204,
    responses=error_responses(
        "invalid_request", "unauthorized", "forbidden", "invalid_password", "rate_limited"
    ),
    dependencies=[Depends(require_client_header)],
)
async def change_password(
    body: ChangePasswordRequest,
    credential: CurrentCredential,
    guesses: PasswordGuessesDep,
    session: SessionDep,
) -> None:
    """Set a new password, with the current one in `password`, and end every other sign-in of
    the account. This device stays signed in, with its cookie as it is. 403 `invalid_password`
    without the current password or with a wrong one, which counts against the name's limit of
    wrong passwords.
    """
    await accounts.confirm_password(guesses, credential.account, body.password)
    password_hash = await hash_password(body.new_password)
    await accounts.set_password(
        session, credential.account.id, password_hash, keep=credential.sign_in.id
    )


@router.delete(
    "/api/accounts/me",
    status_code=204,
    responses=error_responses(
        "invalid_request", "unauthorized", "forbidden", "invalid_password", "rate_limited"
    ),
    dependencies=[Depends(require_client_header)],
)
async def delete_account(
    account: CurrentAccount,
    guesses: PasswordGuessesDep,
    session: SessionDep,
    photos: PhotoStoreDep,
    response: Response,
    settings: SettingsDep,
    body: ConfirmedRequest | None = None,
) -> None:
    """Delete the account with its items, notes, photos, vectors, sessions and usage records, with
    the current password in `password`, or 403 `invalid_password`.

    The password, the passkeys and the sign-ins stop working at once. There is no way back. The
    response expires the sign-in's cookie, and has the browser clear its cache, which holds the
    pictures.
    """
    await accounts.confirm_password(guesses, account, body.password if body else None)
    await accounts.delete_account(session, photos, account.id)
    end_sign_in_cookie(response, settings)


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
    """The options of adding a passkey, `creation` for `navigator.credentials.create()`, with a
    resident key and user verification required, the account's passkeys excluded, the account's
    ID as the user handle and its name as the user's name. The challenge lasts five minutes.
    """
    return await passkeys.registration_options(session, settings, account, datetime.now(UTC))


@router.post(
    "/api/passkeys",
    status_code=201,
    responses=error_responses(
        "invalid_request", "unauthorized", "forbidden", "invalid_password", "rate_limited"
    ),
    dependencies=[Depends(require_client_header)],
)
async def register_passkey(
    body: RegisterPasskeyRequest,
    account: CurrentAccount,
    guesses: PasswordGuessesDep,
    settings: SettingsDep,
    session: SessionDep,
) -> PasskeyResponse:
    """Add a passkey to the account, from the creation's response and a label, with the current
    password in `password`, or 403 `invalid_password`.

    400 `invalid_request` for a challenge that is unknown, spent or expired, a response that
    does not verify, or a passkey already added.
    """
    await accounts.confirm_password(guesses, account, body.password)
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
        "invalid_request",
        "unauthorized",
        "forbidden",
        "invalid_password",
        "rate_limited",
        "not_found",
    ),
    dependencies=[Depends(require_client_header)],
)
async def delete_passkey(
    passkey_id: uuid.UUID,
    account: CurrentAccount,
    guesses: PasswordGuessesDep,
    session: SessionDep,
    body: ConfirmedRequest | None = None,
) -> None:
    """Remove a passkey, the last one included, with the current password in `password`, or
    403 `invalid_password`. The sign-ins it opened stay until they expire or are ended."""
    await accounts.confirm_password(guesses, account, body.password if body else None)
    await passkeys.delete_passkey(session, account, passkey_id)


@router.post(
    "/api/sign-ins/password",
    status_code=201,
    responses=error_responses("invalid_request", "unauthorized", "forbidden", "rate_limited"),
    dependencies=[Depends(require_client_header)],
)
async def sign_in_with_password(
    body: PasswordSignInRequest,
    response: Response,
    guesses: PasswordGuessesDep,
    checks: SignInChecksDep,
    settings: SettingsDep,
    session: SessionDep,
) -> SignInResponse:
    """Sign in with the name and the password: open a sign-in of this device, whose secret the
    response's `loot_sign_in` cookie holds, which the browser then sends with every request to
    `/api` until the sign-in expires or is ended. A script sends the secret as the Bearer.

    401 `unauthorized` for an unknown name and for a wrong password alike. After five wrong
    passwords in a row for a name, the next ones get 429 `rate_limited` for a minute, and twice
    as long after each further one, up to fifteen minutes, until a right password. While the
    server checks four other sign-ins with a password, the next get 429 `rate_limited` too, with
    `Retry-After: 1`, and count as no wrong password.
    """
    now = datetime.now(UTC)
    sign_in, secret = await accounts.sign_in_with_password(
        session, guesses, checks, body.name, body.password, now
    )
    return sign_in_response(response, settings, sign_in, secret, now)


@router.post(
    "/api/sign-ins/options",
    responses=error_responses("forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def sign_in_options(settings: SettingsDep, session: SessionDep) -> SignInOptions:
    """The options of a sign-in by a passkey, for `navigator.credentials.get()`. It needs no
    sign-in: the passkey names the account. The challenge lasts five minutes.
    """
    return await passkeys.sign_in_options(session, settings, datetime.now(UTC), "sign_in")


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
    `loot_sign_in` cookie holds, as the sign-in with the password does.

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
    label, spend the code, end every sign-in of the account and open one of this device, whose
    secret the response's `loot_sign_in` cookie holds, as a sign-in's.

    400 `invalid_request` for a challenge that is unknown, spent or expired, a response that does
    not verify, or a passkey already added, which spend no code; 401 `unauthorized` for a code
    spent, replaced or expired since the options.
    """
    now = datetime.now(UTC)
    opened, secret = await passkeys.sign_in_with_code(session, settings, body, now)
    return sign_in_response(response, settings, opened, secret, now)


@router.post(
    "/api/password-resets/options",
    responses=error_responses("forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def password_reset_options(settings: SettingsDep, session: SessionDep) -> SignInOptions:
    """The options of a forgotten password's reset, for `navigator.credentials.get()`, as a
    sign-in's are, with a challenge that only `POST /api/password-resets` spends. It needs no
    sign-in: the passkey names the account. The challenge lasts five minutes (ADR-0042).
    """
    return await passkeys.sign_in_options(session, settings, datetime.now(UTC), "password_reset")


@router.post(
    "/api/password-resets",
    status_code=201,
    responses=error_responses("invalid_request", "unauthorized", "forbidden"),
    dependencies=[Depends(require_client_header)],
)
async def reset_password(
    body: PasswordResetRequest,
    response: Response,
    guesses: PasswordGuessesDep,
    settings: SettingsDep,
    session: SessionDep,
) -> SignInResponse:
    """Set a new password in place of a forgotten one, which a passkey of the account confirms
    with a gesture that verifies the person (ADR-0042). Every sign-in of the account ends, the
    passkeys stay, and this device signs in, with the secret in the response's `loot_sign_in`
    cookie, as a sign-in's. The name's wrong passwords no longer count.

    401 `unauthorized` for a passkey the server does not know or a signature that does not
    verify; 400 `invalid_request` for a challenge that is unknown, spent or expired, or a new
    password out of bounds, which spends no challenge.
    """
    now = datetime.now(UTC)
    account_id = await passkeys.confirm_reset(session, settings, body.assertion, now)
    password_hash = await hash_password(body.new_password)
    opened, secret = await accounts.reset_password(session, guesses, account_id, password_hash, now)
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
    """End every sign-in of the account, this one included: sign out everywhere. The password and
    the passkeys stay. The response expires this device's cookie, and has the browser clear its
    cache, which holds the pictures; the other devices' cookies open nothing any more."""
    await delete_sign_ins(session, account.id)
    await session.commit()
    end_sign_in_cookie(response, settings)
