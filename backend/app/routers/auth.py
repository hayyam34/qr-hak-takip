from datetime import timedelta

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import ensure_utc, get_db, utc_now
from app.deps import api_error, get_current_user
from app.email_service import email_service
from app.models import Merchant, MerchantMember, User
from app.rate_limit import client_ip, otp_attempts, rate_limiter
from app.schemas import (
    AuthTokenResponse,
    LoginRequest,
    MembershipSummary,
    MeResponse,
    RegisterRequest,
    RegisterResponse,
    ResendOtpRequest,
    UserResponse,
    VerifyEmailRequest,
)
from app.security import (
    create_access_token,
    generate_otp_code,
    hash_otp,
    hash_password,
    verify_otp_hash,
    verify_password,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

# Precomputed dummy Argon2 hash for timing-attack mitigation when user does not exist
_DUMMY_PASSWORD_HASH = hash_password("dummy-password-for-constant-time-verification")


def _enforce_rate_limit(key: str, limit: int, window_seconds: int) -> None:
    if not get_settings().rate_limit_enabled:
        return
    allowed, retry_after = rate_limiter.check(key, limit, window_seconds)
    if not allowed:
        raise api_error(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "RATE_LIMITED",
            f"Çok fazla istek gönderildi. Lütfen {retry_after} saniye sonra tekrar deneyin.",
        )


def _load_memberships(db: Session, user_id) -> list[MembershipSummary]:
    rows = db.execute(
        select(MerchantMember, Merchant)
        .join(Merchant, Merchant.id == MerchantMember.merchant_id)
        .where(MerchantMember.user_id == user_id)
        .order_by(Merchant.name.asc())
    ).all()
    return [
        MembershipSummary(
            merchant_id=m.id,
            merchant_name=m.name,
            merchant_slug=m.slug,
            role=mm.role,  # type: ignore[arg-type]
            status=mm.status,  # type: ignore[arg-type]
            device_id=mm.device_id,
            device_label=mm.device_label,
        )
        for mm, m in rows
    ]


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    _enforce_rate_limit(f"register:{client_ip(request)}", limit=5, window_seconds=60)
    email = payload.email.strip().lower()
    existing = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if existing is not None:
        raise api_error(status.HTTP_409_CONFLICT, "EMAIL_EXISTS", "Bu e-posta adresi zaten kayıtlı.")

    otp_code = generate_otp_code()
    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        email_verified=False,
        otp_code_hash=hash_otp(email, otp_code),
        otp_expires_at=utc_now() + timedelta(minutes=settings.otp_expire_minutes),
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    db.add(user)
    db.flush()

    try:
        email_service.send_otp(user.email, user.full_name, otp_code, settings.otp_expire_minutes)
    except Exception:
        db.rollback()
        raise api_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "EMAIL_DELIVERY_FAILED",
            "Doğrulama e-postası gönderilemedi. Lütfen daha sonra tekrar deneyin.",
        )

    db.commit()
    db.refresh(user)
    otp_attempts.clear(email)

    return RegisterResponse(
        user_id=user.id,
        email=user.email,
        email_verified=False,
        message="Kayıt oluşturuldu. Lütfen e-posta adresinize gönderilen 6 haneli doğrulama kodunu girin.",
        dev_otp_hint=otp_code if (settings.expose_dev_otp and settings.smtp_mode.lower() != "smtp") else None,
    )


@router.post("/verify-email")
def verify_email(payload: VerifyEmailRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    _enforce_rate_limit(f"verify:{client_ip(request)}:{email}", limit=10, window_seconds=60)
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None:
        raise api_error(status.HTTP_400_BAD_REQUEST, "INVALID_OTP", "E-posta veya doğrulama kodu hatalı.")
    if user.email_verified:
        return {"verified": True, "message": "E-posta zaten doğrulanmış."}

    expires_at = ensure_utc(user.otp_expires_at)
    if expires_at is None or utc_now() > expires_at or not user.otp_code_hash:
        raise api_error(status.HTTP_410_GONE, "OTP_EXPIRED", "Doğrulama kodunun süresi dolmuş. Yeni kod isteyin.")

    if not verify_otp_hash(email, payload.otp_code, user.otp_code_hash):
        attempts = otp_attempts.record_failure(email)
        if attempts >= otp_attempts.max_attempts:
            user.otp_code_hash = None
            user.otp_expires_at = None
            user.updated_at = utc_now()
            db.commit()
            otp_attempts.clear(email)
            raise api_error(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "OTP_LOCKED",
                "Çok fazla hatalı deneme. Yeni doğrulama kodu isteyin.",
            )
        raise api_error(status.HTTP_400_BAD_REQUEST, "INVALID_OTP", "E-posta veya doğrulama kodu hatalı.")

    otp_attempts.clear(email)
    user.email_verified = True
    user.otp_code_hash = None
    user.otp_expires_at = None
    user.updated_at = utc_now()
    db.commit()
    return {"verified": True, "message": "E-posta başarıyla doğrulandı. Artık giriş yapabilirsiniz."}


@router.post("/resend-otp")
def resend_otp(payload: ResendOtpRequest, request: Request, db: Session = Depends(get_db)):
    settings = get_settings()
    email = payload.email.strip().lower()
    _enforce_rate_limit(f"resend:{client_ip(request)}:{email}", limit=3, window_seconds=300)
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None:
        return {"sent": True, "message": "Eğer hesap varsa yeni doğrulama kodu gönderildi."}
    if user.email_verified:
        return {"sent": False, "message": "E-posta adresi zaten doğrulanmış."}

    otp_code = generate_otp_code()
    user.otp_code_hash = hash_otp(email, otp_code)
    user.otp_expires_at = utc_now() + timedelta(minutes=settings.otp_expire_minutes)
    user.updated_at = utc_now()

    try:
        email_service.send_otp(user.email, user.full_name, otp_code, settings.otp_expire_minutes)
    except Exception:
        db.rollback()
        raise api_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "EMAIL_DELIVERY_FAILED",
            "Doğrulama e-postası gönderilemedi. Lütfen daha sonra tekrar deneyin.",
        )

    db.commit()
    otp_attempts.clear(email)
    return {
        "sent": True,
        "message": "Yeni doğrulama kodu gönderildi.",
        "dev_otp_hint": otp_code if (settings.expose_dev_otp and settings.smtp_mode.lower() != "smtp") else None,
    }


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    _enforce_rate_limit(f"login:{client_ip(request)}:{email}", limit=10, window_seconds=60)
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None:
        verify_password(payload.password, _DUMMY_PASSWORD_HASH)
        raise api_error(status.HTTP_401_UNAUTHORIZED, "INVALID_CREDENTIALS", "E-posta veya parola hatalı.")
    if not verify_password(payload.password, user.password_hash):
        raise api_error(status.HTTP_401_UNAUTHORIZED, "INVALID_CREDENTIALS", "E-posta veya parola hatalı.")
    if not user.email_verified:
        raise api_error(
            status.HTTP_403_FORBIDDEN,
            "EMAIL_NOT_VERIFIED",
            "Giriş yapmadan önce e-posta adresinizi doğrulamanız gerekiyor.",
        )

    token = create_access_token(user.id, user.email)
    return AuthTokenResponse(
        access_token=token,
        user=UserResponse.model_validate(user),
        memberships=_load_memberships(db, user.id),
    )


@router.get("/me", response_model=MeResponse)
def me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return MeResponse(
        user=UserResponse.model_validate(current_user),
        memberships=_load_memberships(db, current_user.id),
    )
