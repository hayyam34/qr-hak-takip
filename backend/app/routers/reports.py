import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import ensure_utc, get_db, utc_now
from app.deps import api_error, get_current_user, require_merchant_role
from app.models import CustomerEntitlement, LedgerEntry, Merchant, MerchantMember, Product, User
from app.schemas import CustomerSummaryResponse, DailyAuditResponse, EntitlementItem
from app.services.ledger_service import build_ledger_entry_response

router = APIRouter(prefix="/api/v1", tags=["reports"])


@router.get("/reports/customer/summary", response_model=CustomerSummaryResponse)
def customer_summary(
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ent_rows = db.execute(
        select(CustomerEntitlement, Merchant, Product)
        .join(Merchant, Merchant.id == CustomerEntitlement.merchant_id)
        .join(Product, Product.id == CustomerEntitlement.product_id)
        .where(CustomerEntitlement.customer_user_id == current_user.id)
        .order_by(Merchant.name.asc(), Product.name.asc())
    ).all()
    balances = [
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
        for e, m, p in ent_rows
    ]

    all_entries = db.execute(
        select(LedgerEntry)
        .where(LedgerEntry.customer_user_id == current_user.id)
        .order_by(LedgerEntry.created_at.desc())
    ).scalars().all()

    total_loaded = 0
    total_redeemed = 0
    total_refunded = 0
    total_redeemed_kurus = 0
    total_refunded_kurus = 0
    for entry in all_entries:
        qty = abs(entry.quantity_delta)
        amount = qty * entry.unit_price_kurus
        if entry.entry_type == "LOAD":
            total_loaded += qty
        elif entry.entry_type == "REDEEM":
            total_redeemed += qty
            total_redeemed_kurus += amount
        elif entry.entry_type == "REFUND":
            total_refunded += qty
            total_refunded_kurus += amount

    history = [build_ledger_entry_response(db, e) for e in all_entries[:limit]]
    return CustomerSummaryResponse(
        total_loaded_qty=total_loaded,
        total_redeemed_qty=total_redeemed,
        total_refunded_qty=total_refunded,
        total_redeemed_kurus=total_redeemed_kurus,
        total_refunded_kurus=total_refunded_kurus,
        net_spent_kurus=max(0, total_redeemed_kurus - total_refunded_kurus),
        balances=balances,
        history=history,
    )


@router.get("/merchants/{merchant_id}/reports/daily", response_model=DailyAuditResponse)
def merchant_daily_audit(
    merchant_id: uuid.UUID,
    day_str: str | None = Query(default=None, alias="date", description="YYYY-MM-DD"),
    tz_offset_minutes: int | None = Query(default=None, ge=-720, le=840),
    _actor: MerchantMember = Depends(require_merchant_role(["OWNER", "FULL_STAFF"])),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    offset_min = settings.default_tz_offset_minutes if tz_offset_minutes is None else tz_offset_minutes
    tz = timezone(timedelta(minutes=offset_min))

    if day_str:
        try:
            target_date = date.fromisoformat(day_str)
        except ValueError:
            raise api_error(status.HTTP_400_BAD_REQUEST, "INVALID_DATE", "Tarih YYYY-MM-DD formatında olmalıdır.")
    else:
        target_date = datetime.now(tz).date()

    start_local = datetime(target_date.year, target_date.month, target_date.day, tzinfo=tz)
    end_local = start_local + timedelta(days=1)
    start_utc = start_local.astimezone(timezone.utc)
    end_utc = end_local.astimezone(timezone.utc)

    merchant = db.get(Merchant, merchant_id)
    assert merchant is not None

    entries = db.execute(
        select(LedgerEntry)
        .where(
            LedgerEntry.merchant_id == merchant_id,
            LedgerEntry.created_at >= start_utc,
            LedgerEntry.created_at < end_utc,
        )
        .order_by(LedgerEntry.created_at.desc())
    ).scalars().all()

    total_loaded = sum(abs(e.quantity_delta) for e in entries if e.entry_type == "LOAD")
    total_redeemed = sum(abs(e.quantity_delta) for e in entries if e.entry_type == "REDEEM")
    total_refunded = sum(abs(e.quantity_delta) for e in entries if e.entry_type == "REFUND")

    return DailyAuditResponse(
        merchant_id=merchant.id,
        merchant_name=merchant.name,
        date=target_date.isoformat(),
        tz_offset_minutes=offset_min,
        total_entries=len(entries),
        total_loaded_qty=total_loaded,
        total_redeemed_qty=total_redeemed,
        total_refunded_qty=total_refunded,
        entries=[build_ledger_entry_response(db, e) for e in entries],
    )
