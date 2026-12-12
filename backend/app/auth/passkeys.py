"""Passkeys, an account's only key (ADR-0043): the creation of a catalog with its first passkey,
the sign-in with one, the confirmation of what outlives a sign-in, adding one in Settings, and
the sign-in with a one-time code, which makes a passkey of the device.

A passkey signs challenges, which py_webauthn verifies against the public key that the server
keeps. Making one verifies the creation's response alone, and a sign-in or a confirmation
verifies the passkey's signature.
"""

import uuid
from datetime import datetime, timedelta
from typing import Any, Literal

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import (
    generate_challenge,
    options_to_json_dict,
    parse_authentication_credential_json,
    parse_client_data_json,
    parse_registration_credential_json,
)
from webauthn.helpers.exceptions import (
    InvalidAuthenticationResponse,
    InvalidJSONStructure,
    InvalidRegistrationResponse,
    WebAuthnException,
)
from webauthn.helpers.structs import (
    AuthenticationCredential,
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    RegistrationCredential,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)
from webauthn.registration.verify_registration_response import VerifiedRegistration

from app.auth.accounts import add_account, check_signup, name_is_taken, signup_password_matches
from app.auth.one_time_codes import spend_code
from app.auth.schemas import (
    CodeSignInRequest,
    CreateAccountRequest,
    PasskeyRegistrationOptions,
    RegisterPasskeyRequest,
    SignInOptions,
    SignInRequest,
)
from app.auth.sign_ins import create_sign_in, delete_expired_sign_ins, delete_sign_ins
from app.config import Settings
from app.db import lock_database
from app.errors import ApiError
from app.models import Account, Passkey, PasskeyChallenge, SignIn

RP_NAME = "Loot Explorer"
# How long a challenge may wait for the person's gesture
CHALLENGE_SECONDS = 300

# Which ceremony a challenge belongs to, so that no response spends another ceremony's: creating
# a catalog with its first passkey, adding a passkey to an account, signing in, confirming what
# outlives a sign-in, or making the passkey of a device that signs in with a one-time code.
ChallengePurpose = Literal[
    "account_creation", "registration", "sign_in", "confirmation", "code_sign_in"
]


async def _new_challenge(
    session: AsyncSession, purpose: ChallengePurpose, now: datetime, **bound: Any
) -> bytes:
    """A challenge that the response must carry, stored until it is spent or expires, with its
    purpose and the columns of `PasskeyChallenge` that bind it to its ceremony: a
    registration's and a confirmation's account, a sign-in with a code's account and code's hash,
    a creation's name, new account ID and sign-up password's match; a sign-in's nothing more.
    The expired ones go with each new one, so the table holds no more than the open
    ceremonies."""
    await session.execute(delete(PasskeyChallenge).where(PasskeyChallenge.expires_at <= now))
    challenge = generate_challenge()
    session.add(
        PasskeyChallenge(
            challenge=challenge,
            purpose=purpose,
            expires_at=now + timedelta(seconds=CHALLENGE_SECONDS),
            **bound,
        )
    )
    return challenge


def _challenge_refused() -> ApiError:
    return ApiError("invalid_request", "The challenge is unknown, spent or expired. Start again.")


async def _take_challenge(
    session: AsyncSession,
    challenge: bytes,
    purpose: ChallengePurpose,
    now: datetime,
    account_id: uuid.UUID | None = None,
) -> None:
    """Spend the challenge that the response carries, bound as `_new_challenge()` bound it. A
    challenge that is unknown, spent, expired, of another ceremony or of another account is
    refused."""
    spent = (
        await session.execute(
            delete(PasskeyChallenge)
            .where(
                PasskeyChallenge.challenge == challenge,
                PasskeyChallenge.purpose == purpose,
                PasskeyChallenge.expires_at > now,
                PasskeyChallenge.account_id.is_(None)
                if account_id is None
                else PasskeyChallenge.account_id == account_id,
            )
            .returning(PasskeyChallenge.challenge)
        )
    ).first()
    if spent is None:
        raise _challenge_refused()
    # The challenge is spent whatever the verification finds.
    await session.commit()


async def _take_bound_challenge(
    session: AsyncSession, challenge: bytes, purpose: ChallengePurpose, now: datetime
) -> PasskeyChallenge:
    """Spend the challenge that the response carries, of a ceremony whose challenge holds what it
    binds, a creation's or a sign-in with a code's, and return it. A challenge that is unknown,
    spent, expired or of another ceremony is refused, and a spent one stays spent whatever the
    verification finds."""
    spent = await session.scalar(
        delete(PasskeyChallenge)
        .where(
            PasskeyChallenge.challenge == challenge,
            PasskeyChallenge.purpose == purpose,
            PasskeyChallenge.expires_at > now,
        )
        .returning(PasskeyChallenge)
    )
    if spent is None:
        await session.rollback()
        raise _challenge_refused()
    await session.commit()
    return spent


def _parse_registration(registration_json: dict[str, Any]) -> RegistrationCredential:
    try:
        return parse_registration_credential_json(registration_json)
    except InvalidJSONStructure:
        raise ApiError("invalid_request", "The WebAuthn response is not well-formed.") from None


def _verify_registration(
    settings: Settings, registration: RegistrationCredential, challenge: bytes
) -> VerifiedRegistration:
    """The passkey that a creation's response made, once it verifies against the challenge, with
    the person verified."""
    try:
        return verify_registration_response(
            credential=registration,
            expected_challenge=challenge,
            expected_rp_id=settings.passkey_rp_id,
            expected_origin=settings.base_url,
            require_user_verification=True,
        )
    except (InvalidRegistrationResponse, WebAuthnException):
        raise ApiError("invalid_request", "The passkey's registration did not verify.") from None


def _new_passkey(
    account_id: uuid.UUID, verified: VerifiedRegistration, label: str, now: datetime
) -> Passkey:
    return Passkey(
        id=uuid.uuid4(),
        account_id=account_id,
        credential_id=verified.credential_id,
        public_key=verified.credential_public_key,
        sign_count=verified.sign_count,
        label=label,
        backed_up=verified.credential_backed_up,
        created_at=now,
        last_used_at=None,
    )


def _already_added() -> ApiError:
    return ApiError("invalid_request", "This passkey is already added.")


def _verify_assertion(
    settings: Settings,
    assertion: AuthenticationCredential,
    challenge: bytes,
    passkey: Passkey,
) -> tuple[int, bool] | None:
    """The new sign count and backup flag of an assertion that verifies against the passkey's
    public key and sign count, with the person verified, and whose user handle, if it has one,
    is the account's ID; None for one that does not."""
    try:
        verified = verify_authentication_response(
            credential=assertion,
            expected_challenge=challenge,
            expected_rp_id=settings.passkey_rp_id,
            expected_origin=settings.base_url,
            credential_public_key=passkey.public_key,
            credential_current_sign_count=passkey.sign_count,
            require_user_verification=True,
        )
    except (InvalidAuthenticationResponse, WebAuthnException):
        return None
    if assertion.response.user_handle not in (None, passkey.account_id.bytes):
        return None
    return verified.new_sign_count, verified.credential_backed_up


async def _account_passkey_ids(session: AsyncSession, account_id: uuid.UUID) -> list[bytes]:
    rows = await session.scalars(
        select(Passkey.credential_id)
        .where(Passkey.account_id == account_id)
        .order_by(Passkey.created_at)
    )
    return list(rows)


async def _creation_options(
    session: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
    name: str,
    challenge: bytes,
) -> PasskeyRegistrationOptions:
    """The options of making a passkey of the account of `user_id` and `name` under `challenge`,
    with a resident key and user verification required, the account's passkeys excluded, so
    that a device offers none it has, the account's ID as the user handle and its name as the
    user's name, which the device's picker shows. It commits the challenge."""
    existing = await _account_passkey_ids(session, user_id)
    creation = generate_registration_options(
        rp_id=settings.passkey_rp_id,
        rp_name=RP_NAME,
        user_id=user_id.bytes,
        user_name=name,
        user_display_name=name,
        challenge=challenge,
        timeout=CHALLENGE_SECONDS * 1000,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=id) for id in existing],
    )
    await session.commit()
    return PasskeyRegistrationOptions(creation=options_to_json_dict(creation))


async def account_creation_options(
    session: AsyncSession,
    settings: Settings,
    name: str,
    signup_password: str | None,
    now: datetime,
) -> PasskeyRegistrationOptions:
    """The options of the passkey that creates a catalog, once the name and the sign-up password
    pass the creation's checks. The challenge holds the name, the ID that the account will get,
    and whether the sign-up password matched, which travels in this request alone (ADR-0043)."""
    matched = settings.signup_password is not None and signup_password_matches(
        settings.signup_password, signup_password
    )
    if settings.signup_password is not None and not matched:
        message = (
            "Send the sign-up password."
            if signup_password is None
            else "The sign-up password is wrong."
        )
        raise ApiError("invalid_signup_password", message)
    try:
        await check_signup(session, settings, matched)
        if await name_is_taken(session, name):
            raise ApiError("name_taken", "This name is taken.")
    except ApiError:
        await session.rollback()
        raise
    account_id = uuid.uuid4()
    challenge = await _new_challenge(
        session,
        "account_creation",
        now,
        name=name,
        new_account_id=account_id,
        signup_password_matched=matched,
    )
    return await _creation_options(session, settings, account_id, name, challenge)


async def create_account(
    session: AsyncSession, settings: Settings, body: CreateAccountRequest, now: datetime
) -> tuple[SignIn, str]:
    """Create the catalog of a creation's challenge: verify the passkey that the device made,
    then add the account, the passkey and a sign-in of the device in one transaction, and return
    the sign-in with its secret. The rules of sign-up and the name are checked again under the
    write lock, so that no two requests both become the first catalog or take one name: a name
    taken meanwhile gets 409, and the device's passkey stays unused."""
    registration = _parse_registration(body.registration)
    client_data = parse_client_data_json(registration.response.client_data_json)
    challenge = await _take_bound_challenge(session, client_data.challenge, "account_creation", now)
    if challenge.name is None or challenge.new_account_id is None:
        raise _challenge_refused()
    verified = _verify_registration(settings, registration, client_data.challenge)
    await lock_database(session)
    try:
        await check_signup(session, settings, bool(challenge.signup_password_matched))
        if await name_is_taken(session, challenge.name):
            raise ApiError("name_taken", "This name is taken.")
    except ApiError:
        await session.rollback()
        raise
    account = add_account(session, challenge.name, now, challenge.new_account_id)
    session.add(_new_passkey(account.id, verified, body.label, now))
    opened, secret = create_sign_in(session, account.id, now)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError("name_taken", "This name is taken.") from None
    return opened, secret


async def registration_options(
    session: AsyncSession, settings: Settings, account: Account, now: datetime
) -> PasskeyRegistrationOptions:
    """The options of adding a passkey to the account in Settings."""
    challenge = await _new_challenge(session, "registration", now, account_id=account.id)
    return await _creation_options(session, settings, account.id, account.name, challenge)


async def register(
    session: AsyncSession,
    settings: Settings,
    account: Account,
    body: RegisterPasskeyRequest,
    now: datetime,
) -> Passkey:
    """Add the passkey that the creation made, once its response verifies against the
    account's challenge. The router has confirmed the request with another passkey first."""
    registration = _parse_registration(body.registration)
    client_data = parse_client_data_json(registration.response.client_data_json)
    await _take_challenge(session, client_data.challenge, "registration", now, account.id)
    verified = _verify_registration(settings, registration, client_data.challenge)
    passkey = _new_passkey(account.id, verified, body.label, now)
    session.add(passkey)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise _already_added() from None
    return passkey


async def code_sign_in_options(
    session: AsyncSession, settings: Settings, account: Account, code_hash: bytes, now: datetime
) -> PasskeyRegistrationOptions:
    """The options of the passkey that a device makes as it signs in with the account's one-time
    code, of the hash `code_hash`, which the challenge names with the account (ADR-0043)."""
    challenge = await _new_challenge(
        session, "code_sign_in", now, account_id=account.id, code_hash=code_hash
    )
    return await _creation_options(session, settings, account.id, account.name, challenge)


async def sign_in_with_code(
    session: AsyncSession, settings: Settings, body: CodeSignInRequest, now: datetime
) -> tuple[SignIn, str]:
    """Add the passkey that the creation made under a challenge of a sign-in with a code, spend
    the code, end every sign-in of the account for a recovery code, and open one of this device,
    in one transaction, and return it with its secret (ADR-0043). A code spent, replaced or
    expired since the options gets 401, and nothing changes."""
    registration = _parse_registration(body.registration)
    client_data = parse_client_data_json(registration.response.client_data_json)
    challenge = await _take_bound_challenge(session, client_data.challenge, "code_sign_in", now)
    account_id, code_hash = challenge.account_id, challenge.code_hash
    if account_id is None or code_hash is None:
        raise _challenge_refused()
    verified = _verify_registration(settings, registration, client_data.challenge)
    # A write first, which takes the database's write lock for the rest of the transaction.
    recovery = await spend_code(session, account_id, code_hash, now)
    if recovery is None:
        await session.rollback()
        raise ApiError("unauthorized", "The code was used, replaced or has expired.")
    session.add(_new_passkey(account_id, verified, body.label, now))
    if recovery:
        await delete_sign_ins(session, account_id)
    opened, secret = create_sign_in(session, account_id, now)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise _already_added() from None
    return opened, secret


async def list_passkeys(session: AsyncSession, account_id: uuid.UUID) -> list[Passkey]:
    """The account's passkeys, oldest first."""
    rows = await session.scalars(
        select(Passkey).where(Passkey.account_id == account_id).order_by(Passkey.created_at)
    )
    return list(rows)


async def delete_passkey(session: AsyncSession, account: Account, passkey_id: uuid.UUID) -> None:
    """Remove a passkey of the account, but its last, which gets 409: an account that has a
    passkey keeps one, and its deletion is how it ends. The sign-ins it opened stay until they
    expire or are ended."""
    await lock_database(session)
    count = await session.scalar(
        select(func.count()).select_from(Passkey).where(Passkey.account_id == account.id)
    )
    gone = await session.execute(
        delete(Passkey)
        .where(Passkey.account_id == account.id, Passkey.id == passkey_id)
        .returning(Passkey.id)
    )
    if gone.first() is None:
        await session.rollback()
        raise ApiError("not_found", "No such passkey in this account.")
    if count == 1:
        await session.rollback()
        raise ApiError("last_passkey", "The account's last passkey stays.")
    await session.commit()


def _request_options(
    settings: Settings, challenge: bytes, allowed: list[bytes] | None = None
) -> SignInOptions:
    request = generate_authentication_options(
        rp_id=settings.passkey_rp_id,
        challenge=challenge,
        timeout=CHALLENGE_SECONDS * 1000,
        allow_credentials=None
        if allowed is None
        else [PublicKeyCredentialDescriptor(id=id) for id in allowed],
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    return SignInOptions(request=options_to_json_dict(request))


async def sign_in_options(
    session: AsyncSession, settings: Settings, now: datetime
) -> SignInOptions:
    """The options of a sign-in with any passkey of the site. The account is not known yet, so
    the challenge names none."""
    challenge = await _new_challenge(session, "sign_in", now)
    await session.commit()
    return _request_options(settings, challenge)


async def confirmation_options(
    session: AsyncSession, settings: Settings, account: Account, now: datetime
) -> SignInOptions:
    """The options of a confirmation by a passkey of the account, which only its passkeys may
    answer, under a challenge that names the account."""
    challenge = await _new_challenge(session, "confirmation", now, account_id=account.id)
    allowed = await _account_passkey_ids(session, account.id)
    await session.commit()
    return _request_options(settings, challenge, allowed)


def _parse_assertion(assertion_json: dict[str, Any]) -> AuthenticationCredential:
    try:
        return parse_authentication_credential_json(assertion_json)
    except InvalidJSONStructure:
        raise ApiError("invalid_request", "The WebAuthn response is not well-formed.") from None


def _record_use(passkey: Passkey, verified: tuple[int, bool], now: datetime) -> None:
    passkey.sign_count, passkey.backed_up = verified
    passkey.last_used_at = now


async def sign_in(
    session: AsyncSession, settings: Settings, body: SignInRequest, now: datetime
) -> tuple[SignIn, str]:
    """Open a sign-in of the device with the passkey that signed the challenge, and return it
    with its secret. A passkey the server does not know, or a signature that does not verify,
    gets 401, and nothing is opened."""
    assertion = _parse_assertion(body.assertion)
    client_data = parse_client_data_json(assertion.response.client_data_json)
    await _take_challenge(session, client_data.challenge, "sign_in", now)
    passkey = await session.scalar(select(Passkey).where(Passkey.credential_id == assertion.raw_id))
    if passkey is None:
        raise ApiError("unauthorized", "The passkey is not known.")
    verified = _verify_assertion(settings, assertion, client_data.challenge, passkey)
    if verified is None:
        raise ApiError("unauthorized", "The passkey's signature did not verify.")
    _record_use(passkey, verified, now)
    await delete_expired_sign_ins(session, passkey.account_id, now)
    opened, secret = create_sign_in(session, passkey.account_id, now)
    await session.commit()
    return opened, secret


async def confirm(
    session: AsyncSession,
    settings: Settings,
    account: Account,
    assertion_json: dict[str, Any] | None,
    now: datetime,
) -> None:
    """Check the confirmation that a request which changes what outlives a sign-in carries: an
    assertion of a passkey of the account for a challenge of `confirmation_options()`, which it
    spends. The passkey's use is committed. 403 `unconfirmed` without one, or for a passkey that
    is not the account's or a signature that does not verify; 400 for a challenge that is
    unknown, spent, expired or another account's."""
    if assertion_json is None:
        raise ApiError("unconfirmed", "Confirm with a passkey of the account.")
    assertion = _parse_assertion(assertion_json)
    client_data = parse_client_data_json(assertion.response.client_data_json)
    await _take_challenge(session, client_data.challenge, "confirmation", now, account.id)
    passkey = await session.scalar(
        select(Passkey).where(
            Passkey.credential_id == assertion.raw_id, Passkey.account_id == account.id
        )
    )
    verified = (
        None
        if passkey is None
        else _verify_assertion(settings, assertion, client_data.challenge, passkey)
    )
    if passkey is None or verified is None:
        await session.rollback()
        raise ApiError("unconfirmed", "The passkey is not the account's, or did not verify.")
    _record_use(passkey, verified, now)
    await session.commit()
