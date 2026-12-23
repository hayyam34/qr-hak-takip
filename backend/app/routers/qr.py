import uuid

from fastapi import APIRouter, Depends, Header, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import ensure_utc, get_db, utc_now
from app.deps import api_error, get_current_user, require_merchant_role
from app.models import MerchantMember, RedeemIntent, User
from app.rate_limit import rate_limiter
from app.schemas import (
    LedgerEntryResponse,
    QrConfirmRequest,
    QrInspectResponse,
    QrTokenRequest,
    RedeemIntentCreateRequest,
    RedeemIntentResponse,
)
from app.services.ledger_service import (
    build_ledger_entry_response,
    build_redeem_intent_response,
    confirm_redeem_intent,
    create_redeem_intent,
    inspect_redeem_intent,
)

router = APIRouter(prefix="/api/v1", tags=["qr"])


@router.post(
    "/merchants/{merchant_id}/redeem-intents",
    response_model=RedeemIntentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_intent(
    merchant_id: uuid.UUID,
    payload: RedeemIntentCreateRequest,
    actor: MerchantMember = Depends(require_merchant_role(["OWNER", "FULL_STAFF", "REDEEM_ONLY"])),
    x_device_id: str | None = Header(default=None, alias="X-Device-Id"),
    db: Session = Depends(get_db),
):
    intent, qr_token = create_redeem_intent(
        db,
        merchant_id=merchant_id,
        actor_member=actor,
        actor_device_id=x_device_id.strip() if x_device_id else None,
        customer_user_id=payload.customer_user_id,
        customer_email=str(payload.customer_email) if payload.customer_email else None,
        product_id=payload.product_id,
        quantity=payload.quantity,
    )
    return build_redeem_intent_response(db, intent, qr_token=qr_token)


@router.get(
    "/merchants/{merchant_id}/redeem-intents/{intent_id}",
    response_model=RedeemIntentResponse,
)
def get_intent_status(
    merchant_id: uuid.UUID,
    intent_id: uuid.UUID,
    _actor: MerchantMember = Depends(require_merchant_role(["OWNER", "FULL_STAFF", "REDEEM_ONLY"])),
    db: Session = Depends(get_db),
):
    intent = db.execute(
        select(RedeemIntent).where(
            RedeemIntent.id == intent_id,
            RedeemIntent.merchant_id == merchant_id,
        )
    ).scalar_one_or_none()
    if intent is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "INTENT_NOT_FOUND", "QR işlemi bulunamadı.")

    expires_at = ensure_utc(intent.expires_at)
    if intent.status == "PENDING" and expires_at and utc_now() >= expires_at:
        intent.status = "EXPIRED"
        db.commit()
        db.refresh(intent)
    return build_redeem_intent_response(db, intent)


@router.post("/qr/inspect", response_model=QrInspectResponse)
def inspect_qr(
    payload: QrTokenRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if get_settings().rate_limit_enabled:
        allowed, retry_after = rate_limiter.check(f"qr_inspect:{current_user.id}", limit=30, window_seconds=60)
        if not allowed:
            raise api_error(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "RATE_LIMITED",
                f"Çok fazla QR kontrol isteği. {retry_after} saniye sonra tekrar deneyin.",
            )
    return inspect_redeem_intent(db, customer=current_user, qr_token=payload.qr_token)


@router.post("/qr/confirm", response_model=LedgerEntryResponse)
def confirm_qr(
    payload: QrConfirmRequest,
    current_user: User = Depends(get_current_user),
    x_device_id: str | None = Header(default=None, alias="X-Device-Id"),
    x_idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
):
    if get_settings().rate_limit_enabled:
        allowed, retry_after = rate_limiter.check(f"qr_confirm:{current_user.id}", limit=30, window_seconds=60)
        if not allowed:
            raise api_error(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "RATE_LIMITED",
                f"Çok fazla QR onay isteği. {retry_after} saniye sonra tekrar deneyin.",
            )
    idem_key = (payload.idempotency_key or x_idempotency_key or str(uuid.uuid4())).strip()
    entry = confirm_redeem_intent(
        db,
        customer=current_user,
        customer_device_id=x_device_id.strip() if x_device_id else None,
        qr_token=payload.qr_token,
        idempotency_key=idem_key,
    )
    return build_ledger_entry_response(db, entry)
