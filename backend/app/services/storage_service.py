"""Encrypted PostgreSQL BYTEA storage abstraction with temporary private file helper."""

import hashlib
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.services.encryption_service import EncryptionService, get_encryption_service


class EncryptedDocumentStorage:
    """
    Abstraction over document binary persistence.
    Phase 2 stores AES-256-GCM encrypted bytes in PostgreSQL BYTEA;
    can be swapped for S3/MinIO without modifying detection or redaction engines.
    """

    def __init__(self, encryption: EncryptionService | None = None) -> None:
        self.encryption = encryption or get_encryption_service()

    def encrypt_file_bytes(self, raw_bytes: bytes) -> bytes:
        return self.encryption.encrypt_bytes(raw_bytes)

    def decrypt_file_bytes(self, encrypted_bytes: bytes) -> bytes:
        return self.encryption.decrypt_bytes(encrypted_bytes)

    @staticmethod
    def compute_sha256(raw_bytes: bytes) -> str:
        return hashlib.sha256(raw_bytes).hexdigest()

    @contextmanager
    def temporary_decrypted_file(self, encrypted_bytes: bytes, suffix: str) -> Iterator[Path]:
        """
        Decrypt bytes to a private temporary file for libraries requiring a filesystem path
        (e.g. PyMuPDF, python-docx), and immediately delete it on exit.
        """
        plaintext = self.decrypt_file_bytes(encrypted_bytes)
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
        tmp_path = Path(tmp.name)
        try:
            tmp.write(plaintext)
            tmp.flush()
            tmp.close()
            yield tmp_path
        finally:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass


def get_storage_service() -> EncryptedDocumentStorage:
    return EncryptedDocumentStorage()
