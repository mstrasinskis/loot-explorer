"""A software authenticator: it answers the server's passkey options as a browser with a passkey
would, with a key pair of its own. The backend's tests and the smoke checks sign in with it, since
neither has a browser (ADR-0043)."""

import hashlib
import json
import os
import struct
from typing import Any

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url, encode_cbor

# The relying party and the origin of the default BASE_URL
RP_ID = "localhost"
ORIGIN = "http://localhost:8000"

FLAG_USER_PRESENT = 0x01
FLAG_USER_VERIFIED = 0x04
FLAG_BACKUP_ELIGIBLE = 0x08
FLAG_BACKED_UP = 0x10
FLAG_ATTESTED_CREDENTIAL_DATA = 0x40


class FakeAuthenticator:
    """One passkey. `sign_count` is 0 and stays, as a synced passkey's does, unless a test sets
    it; `user_verified` says whether the person's gesture verified them, and `backed_up` whether
    the passkey syncs, as a password manager's does, or stays on its device."""

    def __init__(
        self,
        *,
        rp_id: str = RP_ID,
        origin: str = ORIGIN,
        user_verified: bool = True,
        backed_up: bool = True,
    ) -> None:
        self.rp_id = rp_id
        self.origin = origin
        self.user_verified = user_verified
        self.backed_up = backed_up
        self.sign_count = 0
        self.credential_id = os.urandom(16)
        self.user_handle: bytes | None = None
        self._private_key = ec.generate_private_key(ec.SECP256R1())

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
            "clientExtensionResults": {},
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
        combined = FLAG_USER_PRESENT
        if self.backed_up:
            combined |= FLAG_BACKUP_ELIGIBLE | FLAG_BACKED_UP
        if self.user_verified:
            combined |= FLAG_USER_VERIFIED
        for flag in flags:
            combined |= flag
        rp_id_hash = hashlib.sha256(self.rp_id.encode()).digest()
        return rp_id_hash + bytes([combined]) + struct.pack(">I", self.sign_count)
