"""Generate cryptographically secure keys for JWT signing and AES-GCM data encryption."""

import base64
import secrets


def main() -> None:
    jwt_secret = secrets.token_urlsafe(48)
    data_key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
    print("# Copy these values into backend/.env (never commit .env to Git):")
    print(f"JWT_SECRET_KEY={jwt_secret}")
    print(f"DATA_ENCRYPTION_KEY={data_key}")


if __name__ == "__main__":
    main()
