# PrivacyShield AI — PostgreSQL & JWT Authentication Edition

**AI-Based Personally Identifiable Information (PII) Detection and Automated Redaction System**

> *Detect. Protect. Share with confidence.*

PrivacyShield AI is a locally running full-stack web application that identifies Personally Identifiable Information (PII) from raw text, text-based PDF documents, and Microsoft Word (`.docx`) documents using a hybrid detection pipeline combining deterministic regular expressions, local Named Entity Recognition (`knowledgator/gliner-pii-base-v1.0`), and contextual validation, backed by **PostgreSQL**, **AES-256-GCM application-level encryption**, and **JWT authentication**.

---

## 1. Key Features

- **100% Local AI Inference**: All document parsing, regex matching, and GLiNER neural inference execute locally. No uploaded content is sent to external LLM APIs.
- **PostgreSQL Persistence & Application-Level Encryption**:
  - Original documents (`BYTEA`), redacted outputs (`BYTEA`), extracted text, positional mappings, detected PII values, and pseudonym mappings are encrypted using **AES-256-GCM** (`DATA_ENCRYPTION_KEY`) before storage in PostgreSQL.
  - Storage abstraction (`EncryptedDocumentStorage`) isolates database persistence from detection and redaction engines.
- **JWT Authentication & Strict Workspace Isolation**:
  - **Argon2id** password hashing (`argon2-cffi`).
  - Short-lived **JWT access tokens** (`PyJWT`, 15 min default, stored in frontend memory) + **HttpOnly refresh tokens** (7 days default, SHA-256 hashed in `refresh_tokens`, automatic rotation & reuse detection).
  - Every document, analysis, entity, export, preference, and dashboard metric is strictly scoped to the authenticated user.
- **Hybrid Detection Engine**: Regex + Checksum validation (Verhoeff Aadhaar, Luhn cards, `ipaddress`, PAN, IFSC, UPI) + GLiNER-PII Base v1.0 + Contextual Validation + Deterministic Fusion.
- **Interactive Review & Four Transformations**: Redact (`████` / physical PDF removal), Mask, Entity Replace, and Session-Consistent Pseudonymization with live autosave and review revision tracking.
- **My Documents, History, Profile & Preferences**: Persistent document library, multi-version verified exports, user profile & password management, and PostgreSQL-persisted user preferences.

---

## 2. Database Architecture & ER Diagram

```mermaid
erDiagram
    users ||--o| user_preferences : has
    users ||--o{ documents : owns
    users ||--o{ analyses : owns
    users ||--o{ redacted_files : owns
    users ||--o{ refresh_tokens : owns
    users ||--o{ activity_logs : generates
    users ||--o{ privacy_reports : owns
    documents ||--o{ analyses : analyzed_by
    analyses ||--o{ pii_entities : detects
    analyses ||--o{ redacted_files : produces
    analyses ||--o{ privacy_reports : summarizes
```

### Tables
1. `users`: UUID PK, normalized unique `email` & `username`, Argon2id `hashed_password`, `full_name`, `is_active`, timestamps.
2. `user_preferences`: One-to-one with `users`, stores theme, default detection mode, AI threshold, redaction method, `enabled_pii_categories` (JSONB), `masking_configuration` (JSONB), retention days.
3. `documents`: Encrypted `original_filename`, `display_name`, encrypted `file_data` (`BYTEA`, deferred loading), `input_type`, `file_hash` (SHA-256), page/word/char counts.
4. `analyses`: Links `user_id` & `document_id`, `status` (`PENDING`, `PROCESSING`, `PENDING_REVIEW`, `COMPLETED`, `FAILED`), `encrypted_extracted_text`, `encrypted_position_mapping`, `review_revision`, counts, `warnings`.
5. `pii_entities`: Links `analysis_id`, `encrypted_entity_text`, `entity_type`, offsets, `confidence_score`, `detection_source`, `bounding_boxes` (JSONB), `is_selected`, `redaction_method`.
6. `redacted_files`: Encrypted `file_data` (`BYTEA`, deferred), `output_format`, `review_revision`, `verification_status`, `verification_report` (JSONB).
7. `refresh_tokens`: SHA-256 `token_hash`, `token_family_id`, `expires_at`, `revoked_at`, `replaced_by_token_id` for rotation and reuse detection.
8. `activity_logs`: Privacy-safe audit trail (`USER_REGISTERED`, `USER_LOGGED_IN`, `DOCUMENT_UPLOADED`, `ANALYSIS_COMPLETED`, `REDACTION_COMPLETED`, `FILE_DOWNLOADED`, `DOCUMENT_DELETED`, `PREFERENCES_UPDATED`).
9. `privacy_reports`: Sanitized JSONB audit summaries (never includes raw PII).

---

## 3. Prerequisites & Setup (Windows PowerShell & Linux)

- **Python**: 3.11 or 3.12 (64-bit)
- **Node.js**: 18+ / 20+ and **npm**
- **PostgreSQL 17** (via Docker Compose or local PostgreSQL installation)
- **LibreOffice** *(optional)*: For layout-preserving DOCX-to-PDF conversion; falls back to ReportLab Unicode PDF generation when unavailable.

### Step 1: Start PostgreSQL via Docker Compose

```powershell
# From project root (note: if local PostgreSQL already uses port 5432, set $env:POSTGRES_PORT=5433)
docker compose up -d
```

### Step 2: Backend Environment & Keys

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
copy .env.example .env
```

Generate secure `JWT_SECRET_KEY` and `DATA_ENCRYPTION_KEY`:
```powershell
cd ..
.\backend\.venv\Scripts\python.exe scripts\generate_keys.py
```
Paste the generated keys and your `DATABASE_URL` into `backend/.env`.

### Step 3: Run Alembic Database Migrations

```powershell
cd backend
.\.venv\Scripts\alembic.exe upgrade head
```

### Step 4: Pre-Download GLiNER Model & Install Frontend

```powershell
# From project root
.\backend\.venv\Scripts\python.exe scripts\download_model.py

cd frontend
npm install
```

---

## 4. Running the Application

**Terminal 1 — Backend (Port 8000):**
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

**Terminal 2 — Frontend (Port 5173):**
```powershell
cd frontend
npm run dev
```

Open `http://localhost:5173` in your browser. OpenAPI docs: `http://127.0.0.1:8000/docs`.

---

## 5. Authentication & Encryption Key Management

- **Authentication Workflow**:
  - `POST /api/auth/register` creates the user and default `user_preferences` in one transaction.
  - `POST /api/auth/login` returns a 15-minute JWT access token (held in memory) and sets a 7-day `HttpOnly` refresh cookie (`ps_refresh_token`, `SameSite=Lax`, `Path=/api/auth`).
  - `POST /api/auth/refresh` rotates the refresh token and revokes the entire token family if reuse is detected.
  - `POST /api/auth/logout` and `POST /api/auth/logout-all` revoke refresh sessions; already-issued access tokens remain valid until their short 15-minute expiry.
- **Encryption & Key Management**:
  - `DATA_ENCRYPTION_KEY` must be a 32-byte URL-safe base64 key. It is stored solely in environment configuration, never in PostgreSQL.
  - **Backup & Recovery**: Losing `DATA_ENCRYPTION_KEY` makes all encrypted documents, extracted texts, and redacted outputs in PostgreSQL permanently unrecoverable. Back up keys securely offline.
- **Retention Policy**:
  - Saved documents and redacted outputs remain encrypted in PostgreSQL until deleted by the user or their configured retention period.
  - Temporary plaintext files used during PyMuPDF/python-docx processing are deleted immediately after processing.

---

## 6. Running Automated Tests

**Backend Unit, Encryption, Auth & Redaction Security Tests:**
```powershell
cd backend
.\.venv\Scripts\pytest.exe -m "not integration" -v
```

**Backend PostgreSQL Integration & Cross-User Isolation Test** *(requires an isolated test DB)*:
```powershell
cd backend
$env:TEST_DATABASE_URL="postgresql+psycopg://postgres:your_password@localhost:5432/privacyshield_test"
.\.venv\Scripts\pytest.exe -m pg -v
```

**Backend Real GLiNER Model Smoke Test:**
```powershell
cd backend
.\.venv\Scripts\pytest.exe -m integration -v
```

**Frontend Build & Tests:**
```powershell
cd frontend
npm run build
npm test
```

---

## 7. Known Limitations

- **Unencrypted in-transit on local HTTP**: `COOKIE_SECURE=false` is intended only for `http://localhost` development. Production deployments must use HTTPS with `COOKIE_SECURE=true`.
- **Database Deletion**: Deleting records removes them from PostgreSQL tables, but does not guarantee immediate physical erasure from PostgreSQL WAL logs or external backups.
- **Phase 1 Detection Scope**: Scanned/image-only PDFs (no OCR), password-protected PDFs, and legacy `.doc` files are not supported.
