import base64
import hashlib
import hmac
import json
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.config import get_settings

_ph = PasswordHasher()
QR_TOKEN_PREFIX = "QHT1"


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError, Exception):
        return False


def generate_otp_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp(email: str, code: str) -> str:
    settings = get_settings()
    msg = f"{email.strip().lower()}:{code.strip()}".encode("utf-8")
    return hmac.new(settings.jwt_secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def verify_otp_hash(email: str, code: str, expected_hash: str | None) -> bool:
    if not expected_hash:
        return False
    actual = hash_otp(email, code)
    return hmac.compare_digest(actual, expected_hash)


def create_access_token(user_id: uuid.UUID, email: str) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "email": email,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_access_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode((encoded + padding).encode("ascii"))


def _compute_qr_signature(payload_b64: str) -> str:
    settings = get_settings()
    return hmac.new(
        settings.qr_signing_secret.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()


def sign_qr_intent(
    *,
    intent_id: uuid.UUID,
    merchant_id: uuid.UUID,
    customer_user_id: uuid.UUID,
    product_id: uuid.UUID,
    quantity: int,
    nonce: str,
    expires_at: datetime,
) -> tuple[str, str]:
    payload = {
        "iid": str(intent_id),
        "mid": str(merchant_id),
        "cid": str(customer_user_id),
        "pid": str(product_id),
        "qty": quantity,
        "n": nonce,
        "exp": int(expires_at.timestamp()),
    }
    canonical = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = _b64url_encode(canonical)
    signature = _compute_qr_signature(payload_b64)
    token = f"{QR_TOKEN_PREFIX}.{payload_b64}.{signature}"
    return token, signature


def verify_qr_token(token: str) -> tuple[dict[str, Any], str]:
    if not token or not isinstance(token, str):
        raise ValueError("INVALID_QR_FORMAT")
    parts = token.strip().split(".")
    if len(parts) != 3 or parts[0] != QR_TOKEN_PREFIX:
        raise ValueError("INVALID_QR_FORMAT")
    _, payload_b64, sig = parts
    expected_sig = _compute_qr_signature(payload_b64)
    if not hmac.compare_digest(sig, expected_sig):
        raise ValueError("INVALID_QR_SIGNATURE")
    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise ValueError("INVALID_QR_PAYLOAD") from exc
    for key in ("iid", "mid", "cid", "pid", "qty", "n", "exp"):
        if key not in payload:
            raise ValueError("INVALID_QR_PAYLOAD")
    return payload, sig
