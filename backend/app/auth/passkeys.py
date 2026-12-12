"""Passkeys: adding one in Settings, the sign-in with one (ADR-0034), the new password of a
person who forgot theirs, which a passkey confirms (ADR-0042), and the sign-in with a one-time
code, which makes a passkey of the device (ADR-0043).

A passkey signs challenges, which py_webauthn verifies against the public key that the server
keeps. Adding one verifies the creation's response alone, and a sign-in verifies the passkey's
signature and opens a sign-in of the device. A passkey is a quicker way in beside the
password, and the way back in when the password is forgotten.
"""

import uuid
from datetime import datetime, timedelta
from typing import Any, Literal

from sqlalchemy import delete, select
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

from app.auth.one_time_codes import spend_code
from app.auth.schemas import (
    CodeSignInRequest,
    PasskeyRegistrationOptions,
    RegisterPasskeyRequest,
    SignInOptions,
    SignInRequest,
)
from app.auth.sign_ins import create_sign_in, delete_expired_sign_ins, delete_sign_ins
from app.config import Settings
from app.errors import ApiError
from app.models import Account, Passkey, PasskeyChallenge, SignIn

RP_NAME = "Loot Explorer"
# How long a challenge may wait for the person's gesture
CHALLENGE_SECONDS = 300

# Which ceremony a challenge belongs to, so that no response spends another ceremony's: adding a
# passkey to an account, signing in, confirming a forgotten password's new one, or making the
# passkey of a device that signs in with a one-time code.
ChallengePurpose = Literal["registration", "sign_in", "password_reset", "code_sign_in"]
# The ceremonies of a passkey that names the account, which is not known before it answers
AssertionPurpose = Literal["sign_in", "password_reset"]


async def _new_challenge(
    session: AsyncSession,
    purpose: ChallengePurpose,
    now: datetime,
    account_id: uuid.UUID | None = None,
    code_hash: bytes | None = None,
) -> bytes:
    """A challenge that the response must carry, stored until it is spent or expires, bound to
    its ceremony: a registration's to its account, a sign-in with a code's to its account and the
    code's hash, a sign-in's to none. The expired ones go with each new one, so the table holds
    no more than the open ceremonies."""
    await session.execute(delete(PasskeyChallenge).where(PasskeyChallenge.expires_at <= now))
    challenge = generate_challenge()
    session.add(
        PasskeyChallenge(
            challenge=challenge,
            purpose=purpose,
            account_id=account_id,
            code_hash=code_hash,
            expires_at=now + timedelta(seconds=CHALLENGE_SECONDS),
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


async def _take_code_challenge(
    session: AsyncSession, challenge: bytes, now: datetime
) -> tuple[uuid.UUID, bytes]:
    """Spend the challenge of a sign-in with a code that the response carries, and return the
    account and the code's hash that it names. A challenge that is unknown, spent, expired or of
    another ceremony is refused, and a spent one stays spent whatever the verification finds."""
    spent = (
        await session.execute(
            delete(PasskeyChallenge)
            .where(
                PasskeyChallenge.challenge == challenge,
                PasskeyChallenge.purpose == "code_sign_in",
                PasskeyChallenge.expires_at > now,
            )
            .returning(PasskeyChallenge.account_id, PasskeyChallenge.code_hash)
        )
    ).first()
    if spent is None or spent[0] is None or spent[1] is None:
        await session.rollback()
        raise _challenge_refused()
    await session.commit()
    return spent[0], spent[1]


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
) -> int | None:
    """The new sign count of an assertion that verifies against the passkey's public key and
    sign count, with the person verified, and whose user handle, if it has one, is the
    account's ID; None for one that does not."""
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
    return verified.new_sign_count


async def _creation_options(
    session: AsyncSession, settings: Settings, account: Account, challenge: bytes
) -> PasskeyRegistrationOptions:
    """The options of making a passkey of the account under `challenge`, with a resident key and
    user verification required, its passkeys excluded, so that a device offers none it has, the
    account's ID as the user handle and its name as the user's name, which the device's picker
    shows. It commits the challenge."""
    existing = await session.scalars(
        select(Passkey.credential_id).where(Passkey.account_id == account.id)
    )
    creation = generate_registration_options(
        rp_id=settings.passkey_rp_id,
        rp_name=RP_NAME,
        user_id=account.id.bytes,
        user_name=account.name,
        user_display_name=account.name,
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


async def registration_options(
    session: AsyncSession, settings: Settings, account: Account, now: datetime
) -> PasskeyRegistrationOptions:
    """The options of adding a passkey to the account in Settings."""
    challenge = await _new_challenge(session, "registration", now, account.id)
    return await _creation_options(session, settings, account, challenge)


async def register(
    session: AsyncSession,
    settings: Settings,
    account: Account,
    body: RegisterPasskeyRequest,
    now: datetime,
) -> Passkey:
    """Add the passkey that the creation made, once its response verifies against the
    account's challenge."""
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
    challenge = await _new_challenge(session, "code_sign_in", now, account.id, code_hash)
    return await _creation_options(session, settings, account, challenge)


async def sign_in_with_code(
    session: AsyncSession, settings: Settings, body: CodeSignInRequest, now: datetime
) -> tuple[SignIn, str]:
    """Add the passkey that the creation made under a challenge of a sign-in with a code, spend
    the code, end every sign-in of the account and open one of this device, in one transaction,
    and return it with its secret (ADR-0043). A code spent, replaced or expired since the options
    gets 401, and nothing changes."""
    registration = _parse_registration(body.registration)
    client_data = parse_client_data_json(registration.response.client_data_json)
    account_id, code_hash = await _take_code_challenge(session, client_data.challenge, now)
    verified = _verify_registration(settings, registration, client_data.challenge)
    # A write first, which takes the database's write lock for the rest of the transaction.
    if not await spend_code(session, account_id, code_hash, now):
        await session.rollback()
        raise ApiError("unauthorized", "The code was used, replaced or has expired.")
    session.add(_new_passkey(account_id, verified, body.label, now))
    await delete_sign_ins(session, account_id)
    opened, secret = create_sign_in(session, account_id, "passkey", now)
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
    """Remove a passkey of the account, the last one included: the password still signs in. The
    sign-ins it opened stay until they expire or are ended."""
    gone = await session.execute(
        delete(Passkey)
        .where(Passkey.account_id == account.id, Passkey.id == passkey_id)
        .returning(Passkey.id)
    )
    if gone.first() is None:
        await session.rollback()
        raise ApiError("not_found", "No such passkey in this account.")
    await session.commit()


async def sign_in_options(
    session: AsyncSession, settings: Settings, now: datetime, purpose: AssertionPurpose
) -> SignInOptions:
    """The options of a ceremony with any passkey of the site, a sign-in or a password's reset.
    The account is not known yet, so the challenge names none."""
    request = generate_authentication_options(
        rp_id=settings.passkey_rp_id,
        challenge=await _new_challenge(session, purpose, now),
        timeout=CHALLENGE_SECONDS * 1000,
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    await session.commit()
    return SignInOptions(request=options_to_json_dict(request))


async def _verified_passkey(
    session: AsyncSession,
    settings: Settings,
    assertion_json: dict[str, Any],
    purpose: AssertionPurpose,
    now: datetime,
) -> Passkey:
    """The passkey that signed a challenge of the ceremony, with its new sign count and its use
    in the session, uncommitted. A passkey the server does not know, or a signature that does
    not verify, gets 401."""
    try:
        assertion = parse_authentication_credential_json(assertion_json)
    except InvalidJSONStructure:
        raise ApiError("invalid_request", "The WebAuthn response is not well-formed.") from None
    client_data = parse_client_data_json(assertion.response.client_data_json)
    await _take_challenge(session, client_data.challenge, purpose, now)

    passkey = await session.scalar(select(Passkey).where(Passkey.credential_id == assertion.raw_id))
    if passkey is None:
        raise ApiError("unauthorized", "The passkey is not known.")
    sign_count = _verify_assertion(settings, assertion, client_data.challenge, passkey)
    if sign_count is None:
        raise ApiError("unauthorized", "The passkey's signature did not verify.")
    passkey.sign_count = sign_count
    passkey.last_used_at = now
    return passkey


async def sign_in(
    session: AsyncSession, settings: Settings, body: SignInRequest, now: datetime
) -> tuple[SignIn, str]:
    """Open a sign-in of the device with the passkey that signed the challenge, and return it
    with its secret. A passkey the server does not know, or a signature that does not verify,
    gets 401, and nothing is opened."""
    passkey = await _verified_passkey(session, settings, body.assertion, "sign_in", now)
    await delete_expired_sign_ins(session, passkey.account_id, now)
    opened, secret = create_sign_in(session, passkey.account_id, "passkey", now)
    await session.commit()
    return opened, secret


async def confirm_reset(
    session: AsyncSession, settings: Settings, assertion: dict[str, Any], now: datetime
) -> uuid.UUID:
    """The account whose passkey signed a challenge of a password's reset (ADR-0042), with the
    passkey's use committed. A passkey the server does not know, or a signature that does not
    verify, gets 401."""
    passkey = await _verified_passkey(session, settings, assertion, "password_reset", now)
    account_id = passkey.account_id
    await session.commit()
    return account_id
