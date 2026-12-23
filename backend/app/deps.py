import uuid
from typing import Callable, Iterable

import jwt
from fastapi import Depends, Header, HTTPException, Path, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Merchant, MerchantMember, User
from app.security import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


def api_error(status_code: int, code: str, detail: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "detail": detail})


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise api_error(status.HTTP_401_UNAUTHORIZED, "AUTH_REQUIRED", "Kimlik doğrulama gerekli.")
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise api_error(status.HTTP_401_UNAUTHORIZED, "INVALID_TOKEN", "Geçersiz veya süresi dolmuş oturum.")

    user = db.get(User, user_id)
    if user is None:
        raise api_error(status.HTTP_401_UNAUTHORIZED, "USER_NOT_FOUND", "Kullanıcı bulunamadı.")
    if not user.email_verified:
        raise api_error(status.HTTP_403_FORBIDDEN, "EMAIL_NOT_VERIFIED", "Lütfen önce e-posta adresinizi doğrulayın.")
    return user


def require_merchant_role(allowed_roles: Iterable[str]) -> Callable[..., MerchantMember]:
    allowed = tuple(allowed_roles)

    def _dependency(
        merchant_id: uuid.UUID = Path(...),
        current_user: User = Depends(get_current_user),
        x_device_id: str | None = Header(default=None, alias="X-Device-Id"),
        db: Session = Depends(get_db),
    ) -> MerchantMember:
        merchant = db.get(Merchant, merchant_id)
        if merchant is None or not merchant.is_active:
            raise api_error(status.HTTP_404_NOT_FOUND, "MERCHANT_NOT_FOUND", "Dükkan bulunamadı.")

        member = db.execute(
            select(MerchantMember).where(
                MerchantMember.merchant_id == merchant_id,
                MerchantMember.user_id == current_user.id,
            )
        ).scalar_one_or_none()

        if member is None:
            raise api_error(status.HTTP_403_FORBIDDEN, "NOT_MERCHANT_MEMBER", "Bu dükkanda yetkiniz yok.")

        if member.status == "REVOKED":
            raise api_error(
                status.HTTP_403_FORBIDDEN,
                "MEMBER_REVOKED",
                "Yetkiniz dükkan yöneticisi tarafından iptal edildi.",
            )
        if member.status != "ACTIVE":
            raise api_error(
                status.HTTP_403_FORBIDDEN,
                "MEMBER_INACTIVE",
                "Hesabınız bu dükkanda pasif durumda.",
            )
        if member.role not in allowed:
            raise api_error(
                status.HTTP_403_FORBIDDEN,
                "INSUFFICIENT_ROLE",
                f"Bu işlem için gereken yetki: {', '.join(allowed)}.",
            )
        if member.device_id:
            if not x_device_id or x_device_id.strip() != member.device_id:
                raise api_error(
                    status.HTTP_403_FORBIDDEN,
                    "DEVICE_NOT_AUTHORIZED",
                    "Bu cihaz bu personel hesabı için yetkilendirilmemiş.",
                )
        return member

    return _dependency
