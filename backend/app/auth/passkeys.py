"""Passkeys and the sign-in (ADR-0030).

A passkey signs challenges, which py_webauthn verifies against the public key that the server
keeps, and the PRF extension gives the browser 32 bytes that only the passkey derives, from a
salt that is the same for every passkey. Adding a passkey seals the account key by a key derived
from those bytes, and a sign-in verifies the passkey's signature, unwraps the account key with
the bytes, and opens a sign-in of the device. The bytes travel in the body of the two requests
alone, and follow the token's rules: nothing stores or logs them.
"""

import uuid
from datetime import datetime, timedelta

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
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from app.auth.keys import passkey_key
from app.auth.schemas import (
    PasskeyRegistrationOptions,
    RegisterPasskeyRequest,
    SignInOptions,
    SignInRequest,
)
from app.auth.sign_ins import create_sign_in, delete_expired_sign_ins
from app.config import Settings
from app.crypto import Key, SealError, place, unwrap_with, wrap_key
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


def _wrapped_key_place(passkey_id: uuid.UUID) -> bytes:
    return place("passkeys", "wrapped_key", passkey_id)


async def _new_challenge(
    session: AsyncSession, account_id: uuid.UUID | None, now: datetime
) -> bytes:
    """A challenge that the response must carry, stored until it is spent or expires. The
    expired ones go with each new one, so the table holds no more than the open ceremonies."""
    await session.execute(delete(PasskeyChallenge).where(PasskeyChallenge.expires_at <= now))
    challenge = generate_challenge()
    session.add(
        PasskeyChallenge(
            challenge=challenge,
            account_id=account_id,
            expires_at=now + timedelta(seconds=CHALLENGE_SECONDS),
        )
    )
    return challenge


async def _take_challenge(
    session: AsyncSession, challenge: bytes, account_id: uuid.UUID | None, now: datetime
) -> None:
    """Spend the challenge that the response carries, of the account's registration or of a
    sign-in, or refuse a response whose challenge is unknown, another account's, spent or
    expired."""
    spent = await session.execute(
        delete(PasskeyChallenge)
        .where(
            PasskeyChallenge.challenge == challenge,
            PasskeyChallenge.account_id.is_(None)
            if account_id is None
            else PasskeyChallenge.account_id == account_id,
            PasskeyChallenge.expires_at > now,
        )
        .returning(PasskeyChallenge.challenge)
    )
    if spent.first() is None:
        raise ApiError(
            "invalid_request", "The challenge is unknown, spent or expired. Start again."
        )
    # The challenge is spent whatever the verification finds.
    await session.commit()


def _prf_bytes(prf: str) -> bytes:
    try:
        decoded = base64url_to_bytes(prf)
    except ValueError:
        raise ApiError("invalid_request", "The PRF value is not base64url.") from None
    if len(decoded) != PRF_BYTES:
        raise ApiError("invalid_request", f"The PRF value must have {PRF_BYTES} bytes.")
    return decoded


async def registration_options(
    session: AsyncSession, settings: Settings, account: Account, now: datetime
) -> PasskeyRegistrationOptions:
    """The options of adding a passkey: the creation's, which exclude the account's passkeys so
    that a device offers none it has, and the assertion's that follows it at once."""
    existing = await session.scalars(
        select(Passkey.credential_id).where(Passkey.account_id == account.id)
    )
    creation = generate_registration_options(
        rp_id=settings.passkey_rp_id,
        rp_name=RP_NAME,
        user_id=account.id.bytes,
        user_name=USER_NAME,
        user_display_name=USER_NAME,
        challenge=await _new_challenge(session, account.id, now),
        timeout=CHALLENGE_SECONDS * 1000,
        authenticator_selection=AuthenticatorSelectionCriteria(
            resident_key=ResidentKeyRequirement.REQUIRED,
            user_verification=UserVerificationRequirement.REQUIRED,
        ),
        exclude_credentials=[PublicKeyCredentialDescriptor(id=id) for id in existing],
    )
    assertion = generate_authentication_options(
        rp_id=settings.passkey_rp_id,
        challenge=await _new_challenge(session, account.id, now),
        timeout=CHALLENGE_SECONDS * 1000,
        user_verification=UserVerificationRequirement.REQUIRED,
    )
    await session.commit()
    return PasskeyRegistrationOptions(
        creation=options_to_json_dict(creation),
        assertion=options_to_json_dict(assertion),
        prf_salt=PRF_SALT_B64,
    )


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
    try:
        registration = parse_registration_credential_json(body.registration)
        assertion = parse_authentication_credential_json(body.assertion)
    except InvalidJSONStructure:
        raise ApiError("invalid_request", "The WebAuthn responses are not well-formed.") from None
    prf = _prf_bytes(body.prf)

    client_data = parse_client_data_json(registration.response.client_data_json)
    await _take_challenge(session, client_data.challenge, account.id, now)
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
    await _take_challenge(session, client_data.challenge, account.id, now)
    try:
        verified_assertion = verify_authentication_response(
            credential=assertion,
            expected_challenge=client_data.challenge,
            expected_rp_id=settings.passkey_rp_id,
            expected_origin=settings.cors_allowed_origins,
            credential_public_key=verified.credential_public_key,
            credential_current_sign_count=verified.sign_count,
            require_user_verification=True,
        )
    except (InvalidAuthenticationResponse, WebAuthnException):
        raise ApiError("invalid_request", "The new passkey's assertion did not verify.") from None
    if assertion.response.user_handle not in (None, account.id.bytes):
        raise ApiError("invalid_request", "The assertion is not this account's.")

    passkey_id = uuid.uuid4()
    passkey = Passkey(
        id=passkey_id,
        account_id=account.id,
        credential_id=verified.credential_id,
        public_key=verified.credential_public_key,
        sign_count=verified_assertion.new_sign_count,
        label=body.label,
        wrapped_key=wrap_key(
            account_key, passkey_key(prf, account.id), _wrapped_key_place(passkey_id)
        ),
        created_at=now,
        last_used_at=None,
    )
    session.add(passkey)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise ApiError("invalid_request", "This passkey is already added.") from None
    return passkey


async def list_passkeys(session: AsyncSession, account_id: uuid.UUID) -> list[Passkey]:
    """The account's passkeys, oldest first."""
    rows = await session.scalars(
        select(Passkey).where(Passkey.account_id == account_id).order_by(Passkey.created_at)
    )
    return list(rows)


async def delete_passkey(
    session: AsyncSession, account_id: uuid.UUID, passkey_id: uuid.UUID
) -> None:
    """Remove a passkey of the account. The sign-ins it opened stay until they expire or are
    ended."""
    gone = await session.execute(
        delete(Passkey)
        .where(Passkey.account_id == account_id, Passkey.id == passkey_id)
        .returning(Passkey.id)
    )
    if gone.first() is None:
        raise ApiError("not_found", "No such passkey in this account.")
    await session.commit()


async def sign_in_options(
    session: AsyncSession, settings: Settings, now: datetime
) -> SignInOptions:
    """The options of a sign-in by any passkey of the site. The account is not known yet, so
    the challenge names none."""
    request = generate_authentication_options(
        rp_id=settings.passkey_rp_id,
        challenge=await _new_challenge(session, None, now),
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
    await _take_challenge(session, client_data.challenge, None, now)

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
    try:
        verified = verify_authentication_response(
            credential=assertion,
            expected_challenge=client_data.challenge,
            expected_rp_id=settings.passkey_rp_id,
            expected_origin=settings.cors_allowed_origins,
            credential_public_key=passkey.public_key,
            credential_current_sign_count=passkey.sign_count,
            require_user_verification=True,
        )
    except (InvalidAuthenticationResponse, WebAuthnException):
        raise ApiError("unauthorized", "The passkey's signature did not verify.") from None
    if assertion.response.user_handle not in (None, account.id.bytes):
        raise ApiError("unauthorized", "The passkey's user handle is not its account's.")
    try:
        account_key = unwrap_with(
            passkey_key(prf, account.id), passkey.wrapped_key, _wrapped_key_place(passkey.id)
        )
    except SealError:
        raise ApiError(
            "unauthorized", "The PRF value does not open the account key of this passkey."
        ) from None

    passkey.sign_count = verified.new_sign_count
    passkey.last_used_at = now
    await delete_expired_sign_ins(session, account.id, now)
    opened, secret = create_sign_in(session, account.id, account_key, now)
    await session.commit()
    return opened, secret
