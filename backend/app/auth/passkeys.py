"""Passkeys, the creation of a catalog with one, the sign-in and the confirmation (ADR-0030,
ADR-0031).

A passkey signs challenges, which py_webauthn verifies against the public key that the server
keeps, and the PRF extension gives the browser 32 bytes that only the passkey derives, from a
salt that is the same for every passkey. Adding a passkey seals the account key by a key derived
from those bytes, creating a catalog with one makes the account key and seals it so, with no
token, and a sign-in verifies the passkey's signature, unwraps the account key with the bytes,
and opens a sign-in of the device. The bytes travel in the body of the three requests alone, and
follow the token's rules: nothing stores or logs them. A confirmation is an assertion of a
passkey of the account over a challenge bound to it, with no PRF, which a request from a sign-in
carries to change the keys of the catalog.
"""

import uuid
from dataclasses import dataclass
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
    base64url_to_bytes,
    bytes_to_base64url,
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
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.auth.keys import new_account_key, passkey_key
from app.auth.schemas import (
    ConfirmationOptions,
    NewPasskeyRequest,
    PasskeyRegistrationOptions,
    RegisterPasskeyRequest,
    SignInOptions,
    SignInRequest,
)
from app.auth.sign_ins import create_sign_in, delete_expired_sign_ins
from app.config import Settings
from app.crypto import Key, SealError, place, unwrap_with, wrap_key
from app.db import lock_database
from app.errors import ApiError
from app.models import Account, Passkey, PasskeyChallenge, SignIn

RP_NAME = "Minifull"
# What the device's passkey picker shows for the account, which has no name of its own
USER_NAME = "Minifull"
# How long a challenge may wait for the person's gesture
CHALLENGE_SECONDS = 300
# The input of the PRF extension, the same for every passkey: the output is the passkey's own, so
# the salt need not be.
PRF_SALT = b"minifull account key v1"
PRF_BYTES = 32

PRF_SALT_B64 = bytes_to_base64url(PRF_SALT)

# Which ceremony a challenge belongs to, so that no response spends another ceremony's: adding a
# passkey to an account, creating an account with one, signing in, or confirming a request.
ChallengePurpose = Literal["registration", "creation", "sign_in", "confirmation"]


@dataclass(frozen=True)
class _VerifiedPasskey:
    """What a verified creation and the assertion with the new passkey give the passkey's row,
    with the account's ID: the account's own, or the one that a creation's challenges named."""

    account_id: uuid.UUID
    credential_id: bytes
    public_key: bytes
    sign_count: int
    prf: bytes


def _wrapped_key_place(passkey_id: uuid.UUID) -> bytes:
    return place("passkeys", "wrapped_key", passkey_id)


async def _new_challenge(
    session: AsyncSession,
    purpose: ChallengePurpose,
    now: datetime,
    *,
    account_id: uuid.UUID | None = None,
    new_account_id: uuid.UUID | None = None,
) -> bytes:
    """A challenge that the response must carry, stored until it is spent or expires, bound to
    its ceremony: a registration's to its account, a creation's to the ID that the new account
    will get, a sign-in's to none. The expired ones go with each new one, so the table holds no
    more than the open ceremonies."""
    await session.execute(delete(PasskeyChallenge).where(PasskeyChallenge.expires_at <= now))
    challenge = generate_challenge()
    session.add(
        PasskeyChallenge(
            challenge=challenge,
            purpose=purpose,
            account_id=account_id,
            new_account_id=new_account_id,
            expires_at=now + timedelta(seconds=CHALLENGE_SECONDS),
        )
    )
    return challenge


async def _take_challenge(
    session: AsyncSession,
    challenge: bytes,
    purpose: ChallengePurpose,
    now: datetime,
    *,
    account_id: uuid.UUID | None = None,
    new_account_id: uuid.UUID | None = None,
) -> uuid.UUID | None:
    """Spend the challenge that the response carries, bound as `_new_challenge()` bound it, and
    return the ID that a creation's challenge names. A challenge that is unknown, spent, expired,
    of another ceremony or of another account is refused. A creation's second challenge must
    name the ID that its first one did."""
    bound = [
        PasskeyChallenge.challenge == challenge,
        PasskeyChallenge.purpose == purpose,
        PasskeyChallenge.expires_at > now,
    ]
    if purpose == "creation":
        bound.append(
            PasskeyChallenge.new_account_id.is_not(None)
            if new_account_id is None
            else PasskeyChallenge.new_account_id == new_account_id
        )
    else:
        bound.append(
            PasskeyChallenge.account_id.is_(None)
            if account_id is None
            else PasskeyChallenge.account_id == account_id
        )
    spent = (
        await session.execute(
            delete(PasskeyChallenge).where(*bound).returning(PasskeyChallenge.new_account_id)
        )
    ).first()
    if spent is None:
        raise ApiError(
            "invalid_request", "The challenge is unknown, spent or expired. Start again."
        )
    # The challenge is spent whatever the verification finds.
    await session.commit()
    return spent[0]


def _verify_assertion(
    settings: Settings,
    assertion: AuthenticationCredential,
    challenge: bytes,
    public_key: bytes,
    sign_count: int,
    account_id: uuid.UUID,
) -> int | None:
    """The new sign count of an assertion that verifies against the passkey's public key and
    sign count, with the person verified, and whose user handle, if it has one, is the
    account's ID; None for one that does not."""
    try:
        verified = verify_authentication_response(
            credential=assertion,
            expected_challenge=challenge,
            expected_rp_id=settings.passkey_rp_id,
            expected_origin=settings.cors_allowed_origins,
            credential_public_key=public_key,
            credential_current_sign_count=sign_count,
            require_user_verification=True,
        )
    except (InvalidAuthenticationResponse, WebAuthnException):
        return None
    if assertion.response.user_handle not in (None, account_id.bytes):
        return None
    return verified.new_sign_count


def _prf_bytes(prf: str) -> bytes:
    try:
        decoded = base64url_to_bytes(prf)
    except ValueError:
        raise ApiError("invalid_request", "The PRF value is not base64url.") from None
    if len(decoded) != PRF_BYTES:
        raise ApiError("invalid_request", f"The PRF value must have {PRF_BYTES} bytes.")
    return decoded


async def _ceremony_options(
    session: AsyncSession,
    settings: Settings,
    now: datetime,
    purpose: ChallengePurpose,
    user_id: uuid.UUID,
    excluded: list[bytes],
    *,
    account_id: uuid.UUID | None = None,
    new_account_id: uuid.UUID | None = None,
) -> PasskeyRegistrationOptions:
    """The options of making a passkey, with a resident key and user verification required: the
    creation's, and those of the assertion with the new passkey that follows it at once, because
    a browser may evaluate no PRF at the creation and some authenticators give it only at an
    assertion. The user handle is the account's ID."""
    creation = generate_registration_options(
        rp_id=settings.passkey_rp_id,
        rp_name=RP_NAME,
        user_id=user_id.bytes,
        user_name=USER_NAME,
        user_display_name=USER_NAME,
        challenge=await _new_challenge(
            session, purpose, now, account_id=account_id, new_account_id=new_account_id
        ),
        timeout=CHALLENGE_SECONDS * 1000,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=id) for id in excluded],
    )
    assertion = generate_authentication_options(
        rp_id=settings.passkey_rp_id,
        challenge=await _new_challenge(
            session, purpose, now, account_id=account_id, new_account_id=new_account_id
        ),
        timeout=CHALLENGE_SECONDS * 1000,
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    await session.commit()
    return PasskeyRegistrationOptions(
        creation=options_to_json_dict(creation),
        assertion=options_to_json_dict(assertion),
        prf_salt=PRF_SALT_B64,
    )


async def registration_options(
    session: AsyncSession, settings: Settings, account: Account, now: datetime
) -> PasskeyRegistrationOptions:
    """The options of adding a passkey to the account, which exclude its passkeys so that a
    device offers none it has."""
    existing = await session.scalars(
        select(Passkey.credential_id).where(Passkey.account_id == account.id)
    )
    return await _ceremony_options(
        session, settings, now, "registration", account.id, list(existing), account_id=account.id
    )


async def creation_options(
    session: AsyncSession, settings: Settings, now: datetime
) -> PasskeyRegistrationOptions:
    """The options of creating a catalog with a passkey, for a request with no account: the ID
    that the account will get is issued here, as the passkey's user handle, and bound to the two
    challenges, from which the creation learns it."""
    new_account_id = uuid.uuid4()
    return await _ceremony_options(
        session, settings, now, "creation", new_account_id, [], new_account_id=new_account_id
    )


async def _verify_new_passkey(
    session: AsyncSession,
    settings: Settings,
    body: NewPasskeyRequest,
    purpose: ChallengePurpose,
    now: datetime,
    *,
    account_id: uuid.UUID | None = None,
) -> _VerifiedPasskey:
    """Verify the creation's response and the assertion with the new passkey, each against its
    challenge, and check that the assertion is the new passkey's and the account's. Adding a
    passkey names its account; a creation learns the ID from its first challenge."""
    try:
        registration = parse_registration_credential_json(body.registration)
        assertion = parse_authentication_credential_json(body.assertion)
    except InvalidJSONStructure:
        raise ApiError("invalid_request", "The WebAuthn responses are not well-formed.") from None
    prf = _prf_bytes(body.prf)

    client_data = parse_client_data_json(registration.response.client_data_json)
    named = await _take_challenge(
        session, client_data.challenge, purpose, now, account_id=account_id
    )
    if purpose == "creation":
        account_id = named
    if account_id is None:
        raise ApiError("invalid_request", "The challenge names no account.")
    try:
        verified = verify_registration_response(
            credential=registration,
            expected_challenge=client_data.challenge,
            expected_rp_id=settings.passkey_rp_id,
            expected_origin=settings.cors_allowed_origins,
            require_user_verification=True,
        )
    except (InvalidRegistrationResponse, WebAuthnException):
        raise ApiError("invalid_request", "The passkey's registration did not verify.") from None

    if assertion.raw_id != verified.credential_id:
        raise ApiError("invalid_request", "The assertion is not the new passkey's.")
    client_data = parse_client_data_json(assertion.response.client_data_json)
    if purpose == "creation":
        await _take_challenge(
            session, client_data.challenge, purpose, now, new_account_id=account_id
        )
    else:
        await _take_challenge(session, client_data.challenge, purpose, now, account_id=account_id)
    sign_count = _verify_assertion(
        settings,
        assertion,
        client_data.challenge,
        verified.credential_public_key,
        verified.sign_count,
        account_id,
    )
    if sign_count is None:
        raise ApiError("invalid_request", "The new passkey's assertion did not verify.")
    return _VerifiedPasskey(
        account_id=account_id,
        credential_id=verified.credential_id,
        public_key=verified.credential_public_key,
        sign_count=sign_count,
        prf=prf,
    )


def _new_passkey(
    verified: _VerifiedPasskey, label: str, account_key: Key, now: datetime
) -> Passkey:
    """The passkey's row, with the account key sealed by the key that its PRF bytes derive."""
    passkey_id = uuid.uuid4()
    return Passkey(
        id=passkey_id,
        account_id=verified.account_id,
        credential_id=verified.credential_id,
        public_key=verified.public_key,
        sign_count=verified.sign_count,
        label=label,
        wrapped_key=wrap_key(
            account_key,
            passkey_key(verified.prf, verified.account_id),
            _wrapped_key_place(passkey_id),
        ),
        created_at=now,
        last_used_at=None,
    )


async def _commit_new_passkey(session: AsyncSession) -> None:
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError("invalid_request", "This passkey is already added.") from None


async def register(
    session: AsyncSession,
    settings: Settings,
    account: Account,
    account_key: Key,
    body: RegisterPasskeyRequest,
    now: datetime,
) -> Passkey:
    """Add the passkey that the creation made, once its assertion with the PRF bytes verifies,
    with the account key sealed by the key those bytes derive. A device that gives no PRF bytes
    sends nothing here, so no passkey exists without them."""
    verified = await _verify_new_passkey(
        session, settings, body, "registration", now, account_id=account.id
    )
    passkey = _new_passkey(verified, body.label, account_key, now)
    session.add(passkey)
    await _commit_new_passkey(session)
    return passkey


async def create_with_passkey(
    session: AsyncSession, settings: Settings, body: NewPasskeyRequest, now: datetime
) -> tuple[Account, SignIn, str]:
    """Create an account with the passkey that the creation made, under the ID that its
    challenges named, and no token: a new account key, sealed by the passkey's key alone, and a
    sign-in of the device, returned with its secret. The passkey's user handle is that ID, so a
    sign-in tells the account from the handle as from any passkey's."""
    verified = await _verify_new_passkey(session, settings, body, "creation", now)
    account_key = new_account_key()
    account = Account(id=verified.account_id, token_hash=None, wrapped_key=None, created_at=now)
    passkey = _new_passkey(verified, body.label, account_key, now)
    sign_in, secret = create_sign_in(session, account.id, account_key, now)
    session.add_all([account, passkey])
    await _commit_new_passkey(session)
    return account, sign_in, secret


async def list_passkeys(session: AsyncSession, account_id: uuid.UUID) -> list[Passkey]:
    """The account's passkeys, oldest first."""
    rows = await session.scalars(
        select(Passkey).where(Passkey.account_id == account_id).order_by(Passkey.created_at)
    )
    return list(rows)


async def delete_passkey(session: AsyncSession, account: Account, passkey_id: uuid.UUID) -> None:
    """Remove a passkey of the account. The sign-ins it opened stay until they expire or are
    ended. The last passkey of an account without a token stays: it is the only key to the
    catalog, and a backup token comes first."""
    # Under the write lock, so that two removals in parallel cannot leave none, and a removal
    # of the token cannot cross one (app/auth/accounts.py takes it too).
    await lock_database(session)
    await session.refresh(account)
    count = None
    if account.token_hash is None:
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
        raise ApiError(
            "invalid_request",
            "This passkey is the only key to the catalog. Make a backup token before removing it.",
        )
    await session.commit()


async def confirmation_options(
    session: AsyncSession, settings: Settings, account: Account, now: datetime
) -> ConfirmationOptions:
    """The options of confirming a request with a passkey of the account: a `get()` with its
    passkeys alone and user verification required, over a challenge bound to the account. An
    account without a passkey has nothing to confirm with: its token alone changes its keys."""
    credential_ids = list(
        await session.scalars(select(Passkey.credential_id).where(Passkey.account_id == account.id))
    )
    if not credential_ids:
        raise ApiError("invalid_request", "The catalog has no passkey to confirm with.")
    request = generate_authentication_options(
        rp_id=settings.passkey_rp_id,
        challenge=await _new_challenge(session, "confirmation", now, account_id=account.id),
        timeout=CHALLENGE_SECONDS * 1000,
        allow_credentials=[PublicKeyCredentialDescriptor(id=id) for id in credential_ids],
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    await session.commit()
    return ConfirmationOptions(request=options_to_json_dict(request))


async def verify_confirmation(
    session: AsyncSession,
    settings: Settings,
    account: Account,
    confirmation: dict[str, Any],
    now: datetime,
) -> None:
    """Spend a confirmation: the assertion of a passkey of the account over a challenge of
    `confirmation_options()`, verified against the passkey's public key and sign count as a
    sign-in's is, and counted as a use of the passkey. A malformed assertion, a challenge that
    is unknown, spent, expired or another ceremony's or account's, a passkey that is not the
    account's, or a signature that does not verify: 400, and the challenge is spent."""
    try:
        assertion = parse_authentication_credential_json(confirmation)
    except InvalidJSONStructure:
        raise ApiError("invalid_request", "The confirmation is not WebAuthn's JSON.") from None
    client_data = parse_client_data_json(assertion.response.client_data_json)
    await _take_challenge(
        session, client_data.challenge, "confirmation", now, account_id=account.id
    )
    passkey = await session.scalar(
        select(Passkey).where(
            Passkey.account_id == account.id, Passkey.credential_id == assertion.raw_id
        )
    )
    if passkey is None:
        raise ApiError("invalid_request", "The confirmation is not by a passkey of this catalog.")
    sign_count = _verify_assertion(
        settings,
        assertion,
        client_data.challenge,
        passkey.public_key,
        passkey.sign_count,
        account.id,
    )
    if sign_count is None:
        raise ApiError("invalid_request", "The confirmation did not verify.")
    passkey.sign_count = sign_count
    passkey.last_used_at = now
    await session.commit()


async def sign_in_options(
    session: AsyncSession, settings: Settings, now: datetime
) -> SignInOptions:
    """The options of a sign-in by any passkey of the site. The account is not known yet, so
    the challenge names none."""
    request = generate_authentication_options(
        rp_id=settings.passkey_rp_id,
        challenge=await _new_challenge(session, "sign_in", now),
        timeout=CHALLENGE_SECONDS * 1000,
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    await session.commit()
    return SignInOptions(request=options_to_json_dict(request), prf_salt=PRF_SALT_B64)


async def sign_in(
    session: AsyncSession, settings: Settings, body: SignInRequest, now: datetime
) -> tuple[SignIn, str]:
    """Open a sign-in of the device with the passkey that signed the challenge, and return it
    with its secret. A passkey the server does not know, a signature that does not verify, or
    PRF bytes that do not open the passkey's seal get 401, and nothing is opened."""
    try:
        assertion = parse_authentication_credential_json(body.assertion)
    except InvalidJSONStructure:
        raise ApiError("invalid_request", "The WebAuthn response is not well-formed.") from None
    prf = _prf_bytes(body.prf)
    client_data = parse_client_data_json(assertion.response.client_data_json)
    await _take_challenge(session, client_data.challenge, "sign_in", now)

    row = (
        await session.execute(
            select(Passkey, Account)
            .join(Account, Account.id == Passkey.account_id)
            .where(Passkey.credential_id == assertion.raw_id)
        )
    ).first()
    if row is None:
        raise ApiError("unauthorized", "The passkey is not known.")
    passkey, account = row[0], row[1]
    sign_count = _verify_assertion(
        settings,
        assertion,
        client_data.challenge,
        passkey.public_key,
        passkey.sign_count,
        account.id,
    )
    if sign_count is None:
        raise ApiError("unauthorized", "The passkey's signature did not verify.")
    try:
        account_key = unwrap_with(
            passkey_key(prf, account.id), passkey.wrapped_key, _wrapped_key_place(passkey.id)
        )
    except SealError:
        raise ApiError(
            "unauthorized", "The PRF value does not open the account key of this passkey."
        ) from None

    passkey.sign_count = sign_count
    passkey.last_used_at = now
    await delete_expired_sign_ins(session, account.id, now)
    opened, secret = create_sign_in(session, account.id, account_key, now)
    await session.commit()
    return opened, secret
