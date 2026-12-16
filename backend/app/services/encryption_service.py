"""Centralized AES-256-GCM authenticated encryption service for sensitive database contents."""

import base64
import json
import os
from functools import lru_cache
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.config import get_settings


class EncryptionConfigError(RuntimeError):
    """Raised when DATA_ENCRYPTION_KEY is missing or malformed."""


class EncryptionService:
    """Provides authenticated AES-256-GCM encryption/decryption for bytes, text, and JSON."""

    _NONCE_SIZE = 12  # 96-bit standard GCM nonce

    def __init__(self, key_b64: str) -> None:
        if not key_b64 or not key_b64.strip():
            raise EncryptionConfigError(
                "DATA_ENCRYPTION_KEY is not configured. Generate one using scripts/generate_keys.py."
            )
        try:
            raw_key = base64.urlsafe_b64decode(key_b64.strip().encode("ascii"))
        except Exception as exc:
            raise EncryptionConfigError("DATA_ENCRYPTION_KEY must be valid URL-safe base64.") from exc

        if len(raw_key) != 32:
            raise EncryptionConfigError(
                f"DATA_ENCRYPTION_KEY must decode to 32 bytes (256-bit); got {len(raw_key)} bytes."
            )
        self._aesgcm = AESGCM(raw_key)

    def encrypt_bytes(self, plaintext: bytes) -> bytes:
        """Encrypt raw bytes using AES-256-GCM with a random 96-bit nonce prepended."""
        nonce = os.urandom(self._NONCE_SIZE)
        ciphertext = self._aesgcm.encrypt(nonce, plaintext, None)
        return nonce + ciphertext

    def decrypt_bytes(self, payload: bytes) -> bytes:
        """Decrypt bytes produced by encrypt_bytes."""
        if len(payload) <= self._NONCE_SIZE:
            raise ValueError("Encrypted payload is too short or corrupted.")
        nonce = payload[: self._NONCE_SIZE]
        ciphertext = payload[self._NONCE_SIZE :]
        return self._aesgcm.decrypt(nonce, ciphertext, None)

    def encrypt_text(self, plaintext: str) -> str:
        """Encrypt a UTF-8 string and return URL-safe base64 token."""
        encrypted = self.encrypt_bytes(plaintext.encode("utf-8"))
        return base64.urlsafe_b64encode(encrypted).decode("ascii")

    def decrypt_text(self, token: str) -> str:
        """Decrypt a token produced by encrypt_text."""
        raw = base64.urlsafe_b64decode(token.encode("ascii"))
        return self.decrypt_bytes(raw).decode("utf-8")

    def encrypt_json(self, obj: Any) -> str:
        """Serialize object to JSON and encrypt it."""
        return self.encrypt_text(json.dumps(obj, ensure_ascii=False))

    def decrypt_json(self, token: str) -> Any:
        """Decrypt and deserialize a JSON payload."""
        return json.loads(self.decrypt_text(token))


@lru_cache
def get_encryption_service() -> EncryptionService:
    settings = get_settings()
    return EncryptionService(settings.DATA_ENCRYPTION_KEY)
