"""Password hashing (scrypt), session tokens and the at-rest secret box (AES-256-GCM)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_N, _R, _P = 2**15, 8, 1
_MAXMEM = 64 * 1024 * 1024
MIN_PASSWORD_LEN = 10


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, maxmem=_MAXMEM)
    return f"scrypt${_N}${_R}${_P}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, r, p, salt_b64, hash_b64 = stored.split("$")
        if scheme != "scrypt":
            return False
        expected = base64.b64decode(hash_b64)
        dk = hashlib.scrypt(
            password.encode(), salt=base64.b64decode(salt_b64), n=int(n), r=int(r), p=int(p),
            maxmem=_MAXMEM, dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(dk, expected)


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> bytes:
    """Only the hash of a session token is stored, so a DB leak does not leak live sessions."""
    return hashlib.sha256(token.encode()).digest()


class SecretBox:
    """Encrypts third-party credentials (e.g. OAuth refresh tokens) before they reach the DB."""

    def __init__(self, master_key: str):
        """Accepts a base64 32-byte key, or any high-entropy string of >= 32 chars (hashed to 32 bytes)."""
        try:
            key = base64.b64decode(master_key, validate=True)
        except ValueError:
            key = b""
        if len(key) != 32:
            if len(master_key) < 32:
                raise ValueError("master key too short (need a base64 32-byte key or >= 32 random characters)")
            key = hashlib.sha256(master_key.encode()).digest()
        self._aead = AESGCM(key)

    @staticmethod
    def generate_key() -> str:
        return base64.b64encode(AESGCM.generate_key(bit_length=256)).decode()

    def encrypt(self, plaintext: str, context: str) -> str:
        nonce = os.urandom(12)
        ct = self._aead.encrypt(nonce, plaintext.encode(), context.encode())
        return base64.b64encode(nonce + ct).decode()

    def decrypt(self, blob: str, context: str) -> str:
        raw = base64.b64decode(blob)
        return self._aead.decrypt(raw[:12], raw[12:], context.encode()).decode()
