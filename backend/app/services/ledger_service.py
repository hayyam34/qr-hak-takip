import hmac
import secrets
import uuid
from datetime import timedelta

from fastapi import status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import ensure_utc, utc_now
from app.deps import api_error
from app.models import (
    CustomerEntitlement,
    LedgerEntry,
    Merchant,
    MerchantMember,
    Product,
    RedeemIntent,
    User,
)
from app.schemas import LedgerEntryResponse, QrInspectResponse, RedeemIntentResponse
from app.security import sign_qr_intent, verify_qr_token


def build_ledger_entry_response(db: Session, entry: LedgerEntry) -> LedgerEntryResponse:
    merchant = db.get(Merchant, entry.merchant_id)
    customer = db.get(User, entry.customer_user_id)
    product = db.get(Product, entry.product_id)
    actor = db.get(User, entry.actor_user_id)
    refund_exists = (
        db.execute(
            select(LedgerEntry.id).where(
                LedgerEntry.entry_type == "REFUND",
                LedgerEntry.ref_entry_id == entry.id,
            )
        ).scalar_one_or_none()
        is not None
    )
    return LedgerEntryResponse(
        id=entry.id,
        merchant_id=entry.merchant_id,
        merchant_name=merchant.name if merchant else "",
        customer_user_id=entry.customer_user_id,
        customer_email=customer.email if customer else "",
        customer_name=customer.full_name if customer else "",
        product_id=entry.product_id,
        product_name=product.name if product else "",
        unit=product.unit if product else "adet",
        entry_type=entry.entry_type,  # type: ignore[arg-type]
        quantity_delta=entry.quantity_delta,
        unit_price_kurus=entry.unit_price_kurus,
        balance_after=entry.balance_after,
        actor_user_id=entry.actor_user_id,
        actor_name=actor.full_name if actor else "",
        actor_role=entry.actor_role,
        device_id=entry.device_id,
        intent_id=entry.intent_id,
        ref_entry_id=entry.ref_entry_id,
        reason=entry.reason,
        idempotency_key=entry.idempotency_key,
        refunded=refund_exists,
        created_at=ensure_utc(entry.created_at) or utc_now(),
    )


def build_redeem_intent_response(
    db: Session, intent: RedeemIntent, qr_token: str | None = None
) -> RedeemIntentResponse:
    merchant = db.get(Merchant, intent.merchant_id)
    customer = db.get(User, intent.customer_user_id)
    product = db.get(Product, intent.product_id)
    return RedeemIntentResponse(
        id=intent.id,
        merchant_id=intent.merchant_id,
        merchant_name=merchant.name if merchant else "",
        customer_user_id=intent.customer_user_id,
        customer_email=customer.email if customer else "",
        customer_name=customer.full_name if customer else "",
        product_id=intent.product_id,
        product_name=product.name if product else "",
        unit=product.unit if product else "adet",
        quantity=intent.quantity,
        status=intent.status,  # type: ignore[arg-type]
        expires_at=ensure_utc(intent.expires_at) or utc_now(),
        redeemed_at=ensure_utc(intent.redeemed_at),
        created_by_role=intent.created_by_role,  # type: ignore[arg-type]
        created_by_device_id=intent.created_by_device_id,
        qr_token=qr_token,
        created_at=ensure_utc(intent.created_at) or utc_now(),
    )


def _get_or_create_entitlement_for_update(
    db: Session,
    merchant_id: uuid.UUID,
    customer_user_id: uuid.UUID,
    product_id: uuid.UUID,
) -> CustomerEntitlement:
    ent = db.execute(
        select(CustomerEntitlement)
        .where(
            CustomerEntitlement.merchant_id == merchant_id,
            CustomerEntitlement.customer_user_id == customer_user_id,
            CustomerEntitlement.product_id == product_id,
        )
        .with_for_update()
    ).scalar_one_or_none()
    if ent is not None:
        return ent

    ent = CustomerEntitlement(
        merchant_id=merchant_id,
        customer_user_id=customer_user_id,
        product_id=product_id,
        balance_qty=0,
        updated_at=utc_now(),
    )
    try:
        with db.begin_nested():
            db.add(ent)
            db.flush()
    except IntegrityError:
        pass

    return db.execute(
        select(CustomerEntitlement)
        .where(
            CustomerEntitlement.merchant_id == merchant_id,
            CustomerEntitlement.customer_user_id == customer_user_id,
            CustomerEntitlement.product_id == product_id,
        )
        .with_for_update()
    ).scalar_one()


def _resolve_customer(
    db: Session,
    customer_user_id: uuid.UUID | None,
    customer_email: str | None,
) -> User:
    if customer_user_id:
        customer = db.get(User, customer_user_id)
    elif customer_email:
        customer = db.execute(
            select(User).where(User.email == customer_email.strip().lower())
        ).scalar_one_or_none()
    else:
        raise api_error(status.HTTP_400_BAD_REQUEST, "CUSTOMER_REQUIRED", "Müşteri seçilmelidir.")

    if customer is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "CUSTOMER_NOT_FOUND", "Müşteri bulunamadı.")
    if not customer.email_verified:
        raise api_error(status.HTTP_400_BAD_REQUEST, "CUSTOMER_UNVERIFIED", "Müşteri e-posta adresi henüz doğrulanmamış.")
    return customer


def load_entitlement(
    db: Session,
    *,
    merchant_id: uuid.UUID,
    actor_member: MerchantMember,
    actor_device_id: str | None,
    customer_user_id: uuid.UUID | None,
    customer_email: str | None,
    product_id: uuid.UUID,
    quantity: int,
    idempotency_key: str,
    note: str | None = None,
) -> LedgerEntry:
    customer = _resolve_customer(db, customer_user_id, customer_email)
    product = db.execute(
        select(Product).where(Product.id == product_id, Product.merchant_id == merchant_id)
    ).scalar_one_or_none()
    if product is None or not product.is_active:
        raise api_error(status.HTTP_404_NOT_FOUND, "PRODUCT_NOT_FOUND", "Aktif ürün bulunamadı.")

    existing = db.execute(
        select(LedgerEntry).where(
            LedgerEntry.merchant_id == merchant_id,
            LedgerEntry.idempotency_key == idempotency_key,
        )
    ).scalar_one_or_none()
    if existing is not None:
        if (
            existing.entry_type != "LOAD"
            or existing.customer_user_id != customer.id
            or existing.product_id != product.id
            or existing.quantity_delta != quantity
        ):
            raise api_error(
                status.HTTP_409_CONFLICT,
                "IDEMPOTENCY_CONFLICT",
                "Bu idempotency_key farklı bir işlem için zaten kullanılmış.",
            )
        return existing

    ent = _get_or_create_entitlement_for_update(db, merchant_id, customer.id, product.id)
    ent.balance_qty += quantity
    ent.updated_at = utc_now()

    entry = LedgerEntry(
        merchant_id=merchant_id,
        customer_user_id=customer.id,
        product_id=product.id,
        entry_type="LOAD",
        quantity_delta=quantity,
        unit_price_kurus=product.unit_price_kurus,
        balance_after=ent.balance_qty,
        actor_user_id=actor_member.user_id,
        actor_role=actor_member.role,
        device_id=actor_device_id or actor_member.device_id,
        reason=note.strip() if note and note.strip() else "Hak yükleme",
        idempotency_key=idempotency_key,
        created_at=utc_now(),
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def create_redeem_intent(
    db: Session,
    *,
    merchant_id: uuid.UUID,
    actor_member: MerchantMember,
    actor_device_id: str | None,
    customer_user_id: uuid.UUID | None,
    customer_email: str | None,
    product_id: uuid.UUID,
    quantity: int,
) -> tuple[RedeemIntent, str]:
    settings = get_settings()
    customer = _resolve_customer(db, customer_user_id, customer_email)
    product = db.execute(
        select(Product).where(Product.id == product_id, Product.merchant_id == merchant_id)
    ).scalar_one_or_none()
    if product is None or not product.is_active:
        raise api_error(status.HTTP_404_NOT_FOUND, "PRODUCT_NOT_FOUND", "Aktif ürün bulunamadı.")

    ent = db.execute(
        select(CustomerEntitlement).where(
            CustomerEntitlement.merchant_id == merchant_id,
            CustomerEntitlement.customer_user_id == customer.id,
            CustomerEntitlement.product_id == product.id,
        )
    ).scalar_one_or_none()
    current_balance = ent.balance_qty if ent else 0
    if current_balance < quantity:
        raise api_error(
            status.HTTP_409_CONFLICT,
            "INSUFFICIENT_BALANCE",
            f"Yetersiz bakiye. Mevcut: {current_balance}, İstenen: {quantity}.",
        )

    now = utc_now()
    expires_at = now + timedelta(seconds=settings.qr_intent_ttl_seconds)
    intent_id = uuid.uuid4()
    nonce = secrets.token_hex(16)

    qr_token, signature = sign_qr_intent(
        intent_id=intent_id,
        merchant_id=merchant_id,
        customer_user_id=customer.id,
        product_id=product.id,
        quantity=quantity,
        nonce=nonce,
        expires_at=expires_at,
    )

    intent = RedeemIntent(
        id=intent_id,
        merchant_id=merchant_id,
        customer_user_id=customer.id,
        product_id=product.id,
        quantity=quantity,
        created_by_user_id=actor_member.user_id,
        created_by_role=actor_member.role,
        created_by_device_id=actor_device_id or actor_member.device_id,
        token_nonce=nonce,
        signature=signature,
        status="PENDING",
        expires_at=expires_at,
        created_at=now,
    )
    db.add(intent)
    db.commit()
    db.refresh(intent)
    return intent, qr_token


def _validate_qr_payload(qr_token: str) -> tuple[uuid.UUID, str, dict]:
    try:
        payload, sig = verify_qr_token(qr_token)
        intent_id = uuid.UUID(payload["iid"])
    except ValueError:
        raise api_error(status.HTTP_400_BAD_REQUEST, "INVALID_QR", "Karekod geçersiz veya değiştirilmiş.")
    return intent_id, sig, payload


def _verify_intent_matches_payload(intent: RedeemIntent | None, sig: str, payload: dict) -> RedeemIntent:
    if intent is None or not hmac.compare_digest(intent.signature, sig):
        raise api_error(status.HTTP_400_BAD_REQUEST, "INVALID_QR", "Karekod bulunamadı veya geçersiz.")
    if (
        str(intent.merchant_id) != payload.get("mid")
        or str(intent.customer_user_id) != payload.get("cid")
        or str(intent.product_id) != payload.get("pid")
        or intent.quantity != payload.get("qty")
        or intent.token_nonce != payload.get("n")
    ):
        raise api_error(status.HTTP_400_BAD_REQUEST, "INVALID_QR", "Karekod verileri doğrulanamadı.")
    return intent


def inspect_redeem_intent(db: Session, *, customer: User, qr_token: str) -> QrInspectResponse:
    intent_id, sig, payload = _validate_qr_payload(qr_token)
    intent = _verify_intent_matches_payload(db.get(RedeemIntent, intent_id), sig, payload)

    if intent.customer_user_id != customer.id:
        raise api_error(status.HTTP_403_FORBIDDEN, "QR_WRONG_CUSTOMER", "Bu karekod başka bir müşteri için oluşturulmuş.")

    now = utc_now()
    expires_at = ensure_utc(intent.expires_at) or now
    if intent.status == "REDEEMED":
        raise api_error(status.HTTP_409_CONFLICT, "QR_ALREADY_USED", "Bu karekod daha önce kullanılmış.")
    if intent.status != "PENDING":
        raise api_error(status.HTTP_409_CONFLICT, "QR_NOT_PENDING", "Bu karekod artık geçerli değil.")
    if now >= expires_at:
        intent.status = "EXPIRED"
        db.commit()
        raise api_error(status.HTTP_410_GONE, "QR_EXPIRED", "Karekodun süresi dolmuş.")

    creator_member = db.execute(
        select(MerchantMember).where(
            MerchantMember.merchant_id == intent.merchant_id,
            MerchantMember.user_id == intent.created_by_user_id,
        )
    ).scalar_one_or_none()
    if creator_member is None or creator_member.status == "REVOKED":
        raise api_error(status.HTTP_403_FORBIDDEN, "ISSUER_REVOKED", "Karekodu üreten çalışanın yetkisi iptal edilmiş.")
    if creator_member.status != "ACTIVE":
        raise api_error(status.HTTP_403_FORBIDDEN, "ISSUER_INACTIVE", "Karekodu üreten çalışan aktif değil.")

    merchant = db.get(Merchant, intent.merchant_id)
    product = db.get(Product, intent.product_id)
    if merchant is None or not merchant.is_active or product is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "QR_RESOURCE_MISSING", "Dükkan veya ürün bulunamadı.")

    ent = db.execute(
        select(CustomerEntitlement).where(
            CustomerEntitlement.merchant_id == intent.merchant_id,
            CustomerEntitlement.customer_user_id == customer.id,
            CustomerEntitlement.product_id == intent.product_id,
        )
    ).scalar_one_or_none()
    current_balance = ent.balance_qty if ent else 0
    if current_balance < intent.quantity:
        raise api_error(
            status.HTTP_409_CONFLICT,
            "INSUFFICIENT_BALANCE",
            f"Yetersiz bakiye. Mevcut: {current_balance}, İstenen: {intent.quantity}.",
        )

    return QrInspectResponse(
        intent_id=intent.id,
        merchant_id=merchant.id,
        merchant_name=merchant.name,
        product_id=product.id,
        product_name=product.name,
        unit=product.unit,
        unit_price_kurus=product.unit_price_kurus,
        quantity=intent.quantity,
        current_balance_qty=current_balance,
        balance_after_qty=current_balance - intent.quantity,
        expires_at=expires_at,
        status=intent.status,
    )


def confirm_redeem_intent(
    db: Session,
    *,
    customer: User,
    customer_device_id: str | None,
    qr_token: str,
    idempotency_key: str,
) -> LedgerEntry:
    intent_id, sig, payload = _validate_qr_payload(qr_token)

    intent = _verify_intent_matches_payload(
        db.execute(
            select(RedeemIntent).where(RedeemIntent.id == intent_id).with_for_update()
        ).scalar_one_or_none(),
        sig,
        payload,
    )

    if intent.customer_user_id != customer.id:
        raise api_error(status.HTTP_403_FORBIDDEN, "QR_WRONG_CUSTOMER", "Bu karekod başka bir müşteri için oluşturulmuş.")

    # Idempotency check BEFORE status rejection so safe retries succeed, while blocking key reuse collisions
    existing = db.execute(
        select(LedgerEntry).where(
            LedgerEntry.merchant_id == intent.merchant_id,
            LedgerEntry.idempotency_key == idempotency_key,
        )
    ).scalar_one_or_none()
    if existing is not None:
        if (
            existing.entry_type != "REDEEM"
            or existing.customer_user_id != customer.id
            or existing.intent_id != intent.id
        ):
            raise api_error(
                status.HTTP_409_CONFLICT,
                "IDEMPOTENCY_CONFLICT",
                "Bu idempotency_key farklı bir işlem için zaten kullanılmış.",
            )
        return existing

    now = utc_now()
    expires_at = ensure_utc(intent.expires_at) or now
    if intent.status == "REDEEMED":
        raise api_error(status.HTTP_409_CONFLICT, "QR_ALREADY_USED", "Bu karekod daha önce kullanılmış.")
    if intent.status != "PENDING":
        raise api_error(status.HTTP_409_CONFLICT, "QR_NOT_PENDING", "Bu karekod artık geçerli değil.")
    if now >= expires_at:
        intent.status = "EXPIRED"
        db.commit()
        raise api_error(status.HTTP_410_GONE, "QR_EXPIRED", "Karekodun süresi dolmuş.")

    merchant = db.get(Merchant, intent.merchant_id)
    if merchant is None or not merchant.is_active:
        raise api_error(status.HTTP_404_NOT_FOUND, "MERCHANT_NOT_FOUND", "Dükkan aktif değil.")

    # Verify the staff member who issued the QR is still ACTIVE (neither REVOKED nor PASSIVE)
    creator_member = db.execute(
        select(MerchantMember).where(
            MerchantMember.merchant_id == intent.merchant_id,
            MerchantMember.user_id == intent.created_by_user_id,
        )
    ).scalar_one_or_none()
    if creator_member is None or creator_member.status == "REVOKED":
        intent.status = "CANCELLED"
        db.commit()
        raise api_error(status.HTTP_403_FORBIDDEN, "ISSUER_REVOKED", "Karekodu üreten çalışanın yetkisi iptal edilmiş.")
    if creator_member.status != "ACTIVE":
        intent.status = "CANCELLED"
        db.commit()
        raise api_error(status.HTTP_403_FORBIDDEN, "ISSUER_INACTIVE", "Karekodu üreten çalışan aktif değil.")

    product = db.get(Product, intent.product_id)
    if product is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "PRODUCT_NOT_FOUND", "Ürün bulunamadı.")

    ent = db.execute(
        select(CustomerEntitlement)
        .where(
            CustomerEntitlement.merchant_id == intent.merchant_id,
            CustomerEntitlement.customer_user_id == customer.id,
            CustomerEntitlement.product_id == intent.product_id,
        )
        .with_for_update()
    ).scalar_one_or_none()

    current_balance = ent.balance_qty if ent else 0
    if ent is None or current_balance < intent.quantity:
        raise api_error(
            status.HTTP_409_CONFLICT,
            "INSUFFICIENT_BALANCE",
            f"Yetersiz bakiye. Mevcut: {current_balance}, İstenen: {intent.quantity}.",
        )

    ent.balance_qty -= intent.quantity
    ent.updated_at = now

    intent.status = "REDEEMED"
    intent.redeemed_at = now
    intent.redeemed_by_device_id = customer_device_id

    entry = LedgerEntry(
        merchant_id=intent.merchant_id,
        customer_user_id=customer.id,
        product_id=intent.product_id,
        entry_type="REDEEM",
        quantity_delta=-intent.quantity,
        unit_price_kurus=product.unit_price_kurus,
        balance_after=ent.balance_qty,
        actor_user_id=intent.created_by_user_id,
        actor_role=intent.created_by_role,
        device_id=intent.created_by_device_id,
        intent_id=intent.id,
        reason="Ters yönlü QR hak düşümü",
        idempotency_key=idempotency_key,
        created_at=now,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


def refund_ledger_entry(
    db: Session,
    *,
    merchant_id: uuid.UUID,
    actor_member: MerchantMember,
    actor_device_id: str | None,
    ref_entry_id: uuid.UUID,
    reason: str,
    idempotency_key: str,
) -> LedgerEntry:
    existing = db.execute(
        select(LedgerEntry).where(
            LedgerEntry.merchant_id == merchant_id,
            LedgerEntry.idempotency_key == idempotency_key,
        )
    ).scalar_one_or_none()
    if existing is not None:
        if existing.entry_type != "REFUND" or existing.ref_entry_id != ref_entry_id:
            raise api_error(
                status.HTTP_409_CONFLICT,
                "IDEMPOTENCY_CONFLICT",
                "Bu idempotency_key farklı bir işlem için zaten kullanılmış.",
            )
        return existing

    clean_reason = reason.strip()
    if len(clean_reason) < 3:
        raise api_error(status.HTTP_400_BAD_REQUEST, "REASON_REQUIRED", "İade nedeni en az 3 karakter olmalıdır.")

    orig = db.execute(
        select(LedgerEntry).where(LedgerEntry.id == ref_entry_id).with_for_update()
    ).scalar_one_or_none()
    if orig is None or orig.merchant_id != merchant_id:
        raise api_error(status.HTTP_404_NOT_FOUND, "ENTRY_NOT_FOUND", "İade edilecek işlem bulunamadı.")
    if orig.entry_type != "REDEEM":
        raise api_error(status.HTTP_400_BAD_REQUEST, "INVALID_REFUND_TARGET", "Yalnızca hak düşüm (REDEEM) işlemleri iade edilebilir.")

    already_refunded = db.execute(
        select(LedgerEntry.id).where(
            LedgerEntry.entry_type == "REFUND",
            LedgerEntry.ref_entry_id == orig.id,
        )
    ).scalar_one_or_none()
    if already_refunded is not None:
        raise api_error(status.HTTP_409_CONFLICT, "ALREADY_REFUNDED", "Bu işlem daha önce iade edilmiş.")

    restore_qty = abs(orig.quantity_delta)
    ent = _get_or_create_entitlement_for_update(db, merchant_id, orig.customer_user_id, orig.product_id)
    ent.balance_qty += restore_qty
    ent.updated_at = utc_now()

    refund_entry = LedgerEntry(
        merchant_id=merchant_id,
        customer_user_id=orig.customer_user_id,
        product_id=orig.product_id,
        entry_type="REFUND",
        quantity_delta=restore_qty,
        unit_price_kurus=orig.unit_price_kurus,
        balance_after=ent.balance_qty,
        actor_user_id=actor_member.user_id,
        actor_role=actor_member.role,
        device_id=actor_device_id or actor_member.device_id,
        ref_entry_id=orig.id,
        reason=clean_reason,
        idempotency_key=idempotency_key,
        created_at=utc_now(),
    )
    db.add(refund_entry)
    db.commit()
    db.refresh(refund_entry)
    return refund_entry
