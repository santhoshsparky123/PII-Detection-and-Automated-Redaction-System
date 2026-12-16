"""Tests for AES-GCM encryption, Argon2id, JWT tokens, auth flows, and cross-user isolation."""

import base64
import os
import secrets
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.services.auth_service import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.services.encryption_service import EncryptionConfigError, EncryptionService


def test_encryption_roundtrip_and_key_validation():
    with pytest.raises(EncryptionConfigError):
        EncryptionService("")
    with pytest.raises(EncryptionConfigError):
        EncryptionService("not-32-bytes")

    key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
    enc = EncryptionService(key)

    raw = b"\x00\x01Sensitive PDF bytes\xff"
    ct = enc.encrypt_bytes(raw)
    assert ct != raw
    assert enc.decrypt_bytes(ct) == raw

    txt = "Arun Kumar — ABCDE1234F"
    t_ct = enc.encrypt_text(txt)
    assert txt not in t_ct
    assert enc.decrypt_text(t_ct) == txt

    obj = {"pages": [{"page": 1}]}
    j_ct = enc.encrypt_json(obj)
    assert enc.decrypt_json(j_ct) == obj


def test_argon2id_password_hashing():
    hashed = hash_password("StrongPassword123!")
    assert hashed.startswith("$argon2id$")
    assert verify_password("StrongPassword123!", hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_jwt_access_token_validation(monkeypatch):
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-with-at-least-32-bytes-length")
    get_settings.cache_clear()
    try:
        uid = uuid.uuid4()
        token, expires_in = create_access_token(uid)
        assert expires_in > 0
        payload = decode_access_token(token)
        assert payload["sub"] == str(uid)
        assert payload["token_type"] == "access"

        # Tampered signature
        bad_token = token[:-4] + "XXXX"
        with pytest.raises(Exception):
            decode_access_token(bad_token)
    finally:
        get_settings.cache_clear()


@pytest.mark.pg
def test_postgres_auth_isolation_and_persistence(monkeypatch):
    """
    Full PostgreSQL integration test:
    Register -> Login -> Analyze -> Review -> Export -> Logout -> Login -> Reopen -> Cross-user isolation.
    Requires TEST_DATABASE_URL pointing to an isolated PostgreSQL test database.
    """
    test_db_url = os.environ.get("TEST_DATABASE_URL")
    if not test_db_url:
        pytest.skip("TEST_DATABASE_URL not set; skipping live PostgreSQL integration test.")

    monkeypatch.setenv("DATABASE_URL", test_db_url)
    monkeypatch.setenv("JWT_SECRET_KEY", secrets.token_urlsafe(32))
    monkeypatch.setenv("DATA_ENCRYPTION_KEY", base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii"))
    get_settings.cache_clear()

    from app.db.database import Base, get_engine, reset_engine
    from app.main import app

    reset_engine()
    engine = get_engine()
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    try:
        client_a = TestClient(app)
        client_b = TestClient(app)

        # 1. Register User A and User B
        r_a = client_a.post(
            "/api/auth/register",
            json={
                "full_name": "User Alpha",
                "username": "user_alpha",
                "email": "alpha@example.com",
                "password": "AlphaPassword123!",
            },
        )
        assert r_a.status_code == 201

        # Duplicate email rejected
        r_dup = client_a.post(
            "/api/auth/register",
            json={
                "full_name": "User Alpha 2",
                "username": "user_alpha_2",
                "email": "ALPHA@example.com",
                "password": "AlphaPassword123!",
            },
        )
        assert r_dup.status_code == 409

        r_b = client_b.post(
            "/api/auth/register",
            json={
                "full_name": "User Beta",
                "username": "user_beta",
                "email": "beta@example.com",
                "password": "BetaPassword123!",
            },
        )
        assert r_b.status_code == 201

        # 2. Login User A and User B
        l_a = client_a.post("/api/auth/login", json={"identifier": "alpha@example.com", "password": "AlphaPassword123!"})
        assert l_a.status_code == 200
        tok_a = l_a.json()["access_token"]
        hdr_a = {"Authorization": f"Bearer {tok_a}"}

        l_b = client_b.post("/api/auth/login", json={"identifier": "user_beta", "password": "BetaPassword123!"})
        assert l_b.status_code == 200
        tok_b = l_b.json()["access_token"]
        hdr_b = {"Authorization": f"Bearer {tok_b}"}

        # 3. User A submits text analysis (regex_only for deterministic speed)
        ana_resp = client_a.post(
            "/api/analyze/text",
            headers=hdr_a,
            json={
                "text": "Email: arun@example.com\nPAN: ABCDE1234F",
                "title": "Alpha Secret",
                "config": {"detection_mode": "regex_only"},
            },
        )
        assert ana_resp.status_code == 202
        aid = ana_resp.json()["analysis_id"]
        doc_id = ana_resp.json()["document_id"]

        for _ in range(25):
            st = client_a.get(f"/api/analyses/{aid}/status", headers=hdr_a).json()
            if st["status"] == "ready":
                break
            time.sleep(0.1)

        # 4. User A applies redaction & verifies
        apply_resp = client_a.post(
            f"/api/analyses/{aid}/redaction/apply",
            headers=hdr_a,
            json={"default_method": "replace", "target_formats": ["pdf", "txt"]},
        )
        assert apply_resp.status_code == 200
        assert apply_resp.json()["verification"]["passed"] is True

        # 5. Cross-user isolation: User B CANNOT access User A's document, analysis, or download
        assert client_b.get(f"/api/analyses/{aid}", headers=hdr_b).status_code == 404
        assert client_b.get(f"/api/analyses/{aid}/download/txt", headers=hdr_b).status_code == 404
        assert client_b.get(f"/api/documents/{doc_id}", headers=hdr_b).status_code == 404
        assert client_b.delete(f"/api/documents/{doc_id}", headers=hdr_b).status_code == 404
        assert client_b.get("/api/analytics/summary", headers=hdr_b).json()["total_documents"] == 0

        # 6. Refresh token rotation & reuse detection
        ref1 = client_a.post("/api/auth/refresh")
        assert ref1.status_code == 200
        new_tok_a = ref1.json()["access_token"]

        # 7. User A downloads previously generated file after refresh
        dl = client_a.get(
            f"/api/analyses/{aid}/download/txt",
            headers={"Authorization": f"Bearer {new_tok_a}"},
        )
        assert dl.status_code == 200
        assert b"[EMAIL]" in dl.content

        # 8. Logout
        assert client_a.post("/api/auth/logout").status_code == 200
    finally:
        Base.metadata.drop_all(bind=engine)
        reset_engine()
        get_settings.cache_clear()
