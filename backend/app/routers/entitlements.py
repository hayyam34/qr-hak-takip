import uuid

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import ensure_utc, get_db, utc_now
from app.deps import get_current_user, require_merchant_role
from app.models import CustomerEntitlement, Merchant, MerchantMember, Product, User
from app.schemas import EntitlementItem, EntitlementLoadRequest, LedgerEntryResponse
from app.services.ledger_service import build_ledger_entry_response, load_entitlement

router = APIRouter(prefix="/api/v1", tags=["entitlements"])


@router.post(
    "/merchants/{merchant_id}/entitlements/load",
    response_model=LedgerEntryResponse,
    status_code=status.HTTP_201_CREATED,
)
def load_customer_entitlement(
    merchant_id: uuid.UUID,
    payload: EntitlementLoadRequest,
    actor: MerchantMember = Depends(require_merchant_role(["OWNER", "FULL_STAFF"])),
    x_device_id: str | None = Header(default=None, alias="X-Device-Id"),
    x_idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
):
    idem_key = (payload.idempotency_key or x_idempotency_key or str(uuid.uuid4())).strip()
    entry = load_entitlement(
        db,
        merchant_id=merchant_id,
        actor_member=actor,
        actor_device_id=x_device_id.strip() if x_device_id else None,
        customer_user_id=payload.customer_user_id,
        customer_email=str(payload.customer_email) if payload.customer_email else None,
        product_id=payload.product_id,
        quantity=payload.quantity,
        idempotency_key=idem_key,
        note=payload.note,
    )
    return build_ledger_entry_response(db, entry)


@router.get("/merchants/{merchant_id}/entitlements", response_model=list[EntitlementItem])
def list_merchant_entitlements(
    merchant_id: uuid.UUID,
    customer_user_id: uuid.UUID | None = Query(default=None),
    _actor: MerchantMember = Depends(require_merchant_role(["OWNER", "FULL_STAFF", "REDEEM_ONLY"])),
    db: Session = Depends(get_db),
):
    stmt = (
        select(CustomerEntitlement, Merchant, User, Product)
        .join(Merchant, Merchant.id == CustomerEntitlement.merchant_id)
        .join(User, User.id == CustomerEntitlement.customer_user_id)
        .join(Product, Product.id == CustomerEntitlement.product_id)
        .where(CustomerEntitlement.merchant_id == merchant_id)
    )
    if customer_user_id:
        stmt = stmt.where(CustomerEntitlement.customer_user_id == customer_user_id)
    rows = db.execute(stmt.order_by(User.full_name.asc(), Product.name.asc())).all()
    return [
        EntitlementItem(
            id=e.id,
            merchant_id=m.id,
            merchant_name=m.name,
            customer_user_id=u.id,
            customer_email=u.email,
            customer_name=u.full_name,
            product_id=p.id,
            product_name=p.name,
            unit=p.unit,
            unit_price_kurus=p.unit_price_kurus,
            balance_qty=e.balance_qty,
            updated_at=ensure_utc(e.updated_at) or utc_now(),
        )
        for e, m, u, p in rows
    ]


@router.get("/me/entitlements", response_model=list[EntitlementItem])
def list_my_entitlements(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(CustomerEntitlement, Merchant, Product)
        .join(Merchant, Merchant.id == CustomerEntitlement.merchant_id)
        .join(Product, Product.id == CustomerEntitlement.product_id)
        .where(CustomerEntitlement.customer_user_id == current_user.id)
        .order_by(Merchant.name.asc(), Product.name.asc())
    ).all()
    return [
        EntitlementItem(
            id=e.id,
            merchant_id=m.id,
            merchant_name=m.name,
            customer_user_id=current_user.id,
            customer_email=current_user.email,
            customer_name=current_user.full_name,
            product_id=p.id,
            product_name=p.name,
            unit=p.unit,
            unit_price_kurus=p.unit_price_kurus,
            balance_qty=e.balance_qty,
            updated_at=ensure_utc(e.updated_at) or utc_now(),
        )
        for e, m, p in rows
    ]
