"""A fake authenticator for the passkey tests: it answers the server's options as a browser with
a passkey would, with a key pair of its own, and derives PRF bytes as an authenticator does, the
same for the same salt. The helpers run the browser's steps of each ceremony."""

import hashlib
import hmac
import json
import os
import struct
from typing import Any

import httpx
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url, encode_cbor

from tests.conftest import bearer

RP_ID = "localhost"
ORIGIN = "http://localhost:5173"

FLAG_USER_PRESENT = 0x01
FLAG_USER_VERIFIED = 0x04
FLAG_BACKUP_ELIGIBLE = 0x08
FLAG_BACKED_UP = 0x10
FLAG_ATTESTED_CREDENTIAL_DATA = 0x40


class FakeAuthenticator:
    """One passkey. `sign_count` is 0 and stays, as a synced passkey's does, unless a test sets
    it; `user_verified` says whether the person's gesture verified them."""

    def __init__(
        self,
        *,
        rp_id: str = RP_ID,
        origin: str = ORIGIN,
        user_verified: bool = True,
    ) -> None:
        self.rp_id = rp_id
        self.origin = origin
        self.user_verified = user_verified
        self.sign_count = 0
        self.credential_id = os.urandom(16)
        self.user_handle: bytes | None = None
        self._private_key = ec.generate_private_key(ec.SECP256R1())
        self._prf_key = os.urandom(32)

    def prf(self, salt: str) -> str:
        """`prf.results.first` for the salt, base64url: 32 bytes of this passkey's own."""
        digest = hmac.new(self._prf_key, base64url_to_bytes(salt), hashlib.sha256).digest()
        return bytes_to_base64url(digest)

    def register(self, creation: dict[str, Any]) -> dict[str, Any]:
        """The `PublicKeyCredential` of `navigator.credentials.create()` as JSON."""
        self.user_handle = base64url_to_bytes(creation["user"]["id"])
        client_data = self._client_data("webauthn.create", creation["challenge"])
        numbers = self._private_key.public_key().public_numbers()
        cose_key = encode_cbor(
            {
                1: 2,
                3: -7,
                -1: 1,
                -2: numbers.x.to_bytes(32, "big"),
                -3: numbers.y.to_bytes(32, "big"),
            }
        )
        authenticator_data = (
            self._authenticator_data(FLAG_ATTESTED_CREDENTIAL_DATA)
            + bytes(16)
            + struct.pack(">H", len(self.credential_id))
            + self.credential_id
            + cose_key
        )
        attestation = encode_cbor({"fmt": "none", "attStmt": {}, "authData": authenticator_data})
        return {
            "id": bytes_to_base64url(self.credential_id),
            "rawId": bytes_to_base64url(self.credential_id),
            "type": "public-key",
            "response": {
                "clientDataJSON": bytes_to_base64url(client_data),
                "attestationObject": bytes_to_base64url(attestation),
                "transports": ["internal", "hybrid"],
            },
            "clientExtensionResults": {"prf": {"enabled": True}},
            "authenticatorAttachment": "platform",
        }

    def assert_(self, request: dict[str, Any]) -> dict[str, Any]:
        """The `PublicKeyCredential` of `navigator.credentials.get()` as JSON."""
        client_data = self._client_data("webauthn.get", request["challenge"])
        authenticator_data = self._authenticator_data()
        signature = self._private_key.sign(
            authenticator_data + hashlib.sha256(client_data).digest(), ec.ECDSA(hashes.SHA256())
        )
        response: dict[str, Any] = {
            "clientDataJSON": bytes_to_base64url(client_data),
            "authenticatorData": bytes_to_base64url(authenticator_data),
            "signature": bytes_to_base64url(signature),
        }
        if self.user_handle is not None:
            response["userHandle"] = bytes_to_base64url(self.user_handle)
        return {
            "id": bytes_to_base64url(self.credential_id),
            "rawId": bytes_to_base64url(self.credential_id),
            "type": "public-key",
            "response": response,
            "clientExtensionResults": {},
            "authenticatorAttachment": "platform",
        }

    def _client_data(self, kind: str, challenge: str) -> bytes:
        data = {"type": kind, "challenge": challenge, "origin": self.origin, "crossOrigin": False}
        return json.dumps(data).encode()

    def _authenticator_data(self, *flags: int) -> bytes:
        combined = FLAG_USER_PRESENT | FLAG_BACKUP_ELIGIBLE | FLAG_BACKED_UP
        if self.user_verified:
            combined |= FLAG_USER_VERIFIED
        for flag in flags:
            combined |= flag
        rp_id_hash = hashlib.sha256(self.rp_id.encode()).digest()
        return rp_id_hash + bytes([combined]) + struct.pack(">I", self.sign_count)


async def add_passkey(
    api: httpx.AsyncClient,
    secret: str,
    authenticator: FakeAuthenticator | None = None,
    *,
    label: str = "This Mac",
    prf: str | None = None,
    confirmation: dict[str, Any] | None = None,
) -> tuple[httpx.Response, FakeAuthenticator]:
    """Add a passkey to the account of `secret`, as the browser does: the options, the creation,
    the assertion with the new passkey, and the request with the PRF bytes, or with `prf`, and
    from a sign-in with the `confirmation` by a passkey of the account."""
    authenticator = authenticator or FakeAuthenticator()
    options = (await api.post("/api/passkeys/options", headers=bearer(secret))).json()
    body = {
        "label": label,
        "registration": authenticator.register(options["creation"]),
        "assertion": authenticator.assert_(options["assertion"]),
        "prf": prf if prf is not None else authenticator.prf(options["prfSalt"]),
    }
    if confirmation is not None:
        body["confirmation"] = confirmation
    return await api.post("/api/passkeys", json=body, headers=bearer(secret)), authenticator


async def confirmation_by(
    api: httpx.AsyncClient, secret: str, authenticator: FakeAuthenticator
) -> dict[str, Any]:
    """A confirmation of a request from the sign-in `secret`, as the browser makes it: the
    options, then the `get()` with the passkey, with no PRF."""
    options = await api.post("/api/passkeys/confirmations/options", headers=bearer(secret))
    assert options.status_code == 200, options.text
    return authenticator.assert_(options.json()["request"])


async def sign_in_with(
    api: httpx.AsyncClient, authenticator: FakeAuthenticator, *, prf: str | None = None
) -> httpx.Response:
    """Sign in with the passkey, as the browser does, with its PRF bytes or with `prf`."""
    options = (await api.post("/api/sign-ins/options")).json()
    body = {
        "assertion": authenticator.assert_(options["request"]),
        "prf": prf if prf is not None else authenticator.prf(options["prfSalt"]),
    }
    return await api.post("/api/sign-ins", json=body)


async def creation_options(
    api: httpx.AsyncClient, *, signup_password: str | None = None
) -> httpx.Response:
    """The options of creating a catalog with a passkey, as the browser asks for them."""
    body = None if signup_password is None else {"signupPassword": signup_password}
    return await api.post("/api/accounts/with-passkey/options", json=body)


def creation_body(
    authenticator: FakeAuthenticator,
    options: dict[str, Any],
    *,
    label: str = "This device",
    prf: str | None = None,
    signup_password: str | None = None,
) -> dict[str, Any]:
    """The body of a creation, as the browser makes it from the options: the creation's response,
    the assertion with the new passkey and its PRF bytes, or `prf`."""
    body: dict[str, Any] = {
        "label": label,
        "registration": authenticator.register(options["creation"]),
        "assertion": authenticator.assert_(options["assertion"]),
        "prf": prf if prf is not None else authenticator.prf(options["prfSalt"]),
    }
    if signup_password is not None:
        body["signupPassword"] = signup_password
    return body


async def create_with_passkey(
    api: httpx.AsyncClient,
    authenticator: FakeAuthenticator | None = None,
    *,
    label: str = "This device",
    signup_password: str | None = None,
) -> tuple[httpx.Response, FakeAuthenticator]:
    """Create a catalog with a passkey, as the browser does: the options, the creation, the
    assertion with the new passkey, and the request with the PRF bytes."""
    authenticator = authenticator or FakeAuthenticator()
    options = await creation_options(api, signup_password=signup_password)
    assert options.status_code == 200, options.text
    body = creation_body(
        authenticator, options.json(), label=label, signup_password=signup_password
    )
    return await api.post("/api/accounts/with-passkey", json=body), authenticator
