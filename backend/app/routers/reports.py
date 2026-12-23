import uuid
from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import ensure_utc, get_db, utc_now
from app.deps import api_error, get_current_user, require_merchant_role
from app.email_service import email_service
from app.models import CustomerEntitlement, LedgerEntry, Merchant, MerchantMember, Product, User
from app.rate_limit import rate_limiter
from app.schemas import (
    CustomerProductSpendingItem,
    CustomerSummaryResponse,
    DailyAuditResponse,
    EntitlementItem,
    MerchantActorSummary,
    MerchantCustomerBalanceMini,
    MerchantCustomerSummary,
    MerchantReportResponse,
    ReportEmailRequest,
    ReportEmailResponse,
)
from app.services.ledger_service import build_ledger_entry_response

router = APIRouter(prefix="/api/v1", tags=["reports"])


def _fmt_tl(kurus: int) -> str:
    lira = kurus / 100.0
    return f"{lira:,.2f} TL".replace(",", "X").replace(".", ",").replace("X", ".")


def _parse_date_range(
    start_str: str | None,
    end_str: str | None,
    tz_offset_minutes: int | None,
    *,
    default_days: int = 30,
) -> tuple[date | None, date | None, datetime | None, datetime | None, int, timezone]:
    settings = get_settings()
    offset_min = settings.default_tz_offset_minutes if tz_offset_minutes is None else tz_offset_minutes
    tz = timezone(timedelta(minutes=offset_min))

    if not start_str and not end_str:
        if default_days <= 0:
            return None, None, None, None, offset_min, tz
        end_d = datetime.now(tz).date()
        start_d = end_d - timedelta(days=default_days - 1)
    else:
        try:
            end_d = date.fromisoformat(end_str) if end_str else datetime.now(tz).date()
            start_d = date.fromisoformat(start_str) if start_str else end_d
        except ValueError:
            raise api_error(status.HTTP_400_BAD_REQUEST, "INVALID_DATE", "Tarih YYYY-MM-DD formatında olmalıdır.")

    if start_d > end_d:
        raise api_error(status.HTTP_400_BAD_REQUEST, "INVALID_DATE_RANGE", "Başlangıç tarihi bitiş tarihinden büyük olamaz.")
    if (end_d - start_d).days > 366:
        raise api_error(status.HTTP_400_BAD_REQUEST, "DATE_RANGE_TOO_LARGE", "Tarih aralığı en fazla 366 gün olabilir.")

    start_local = datetime(start_d.year, start_d.month, start_d.day, tzinfo=tz)
    end_local = datetime(end_d.year, end_d.month, end_d.day, tzinfo=tz) + timedelta(days=1)
    return start_d, end_d, start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc), offset_min, tz


def _build_customer_summary(
    db: Session,
    current_user: User,
    start_str: str | None,
    end_str: str | None,
    tz_offset_minutes: int | None,
    limit: int = 200,
) -> tuple[CustomerSummaryResponse, timezone]:
    start_d, end_d, start_utc, end_utc, _offset, tz = _parse_date_range(
        start_str, end_str, tz_offset_minutes, default_days=0
    )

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

    stmt = select(LedgerEntry).where(LedgerEntry.customer_user_id == current_user.id)
    if start_utc is not None:
        stmt = stmt.where(LedgerEntry.created_at >= start_utc)
    if end_utc is not None:
        stmt = stmt.where(LedgerEntry.created_at < end_utc)
    all_entries = db.execute(stmt.order_by(LedgerEntry.created_at.desc())).scalars().all()

    total_loaded = 0
    total_loaded_kurus = 0
    total_redeemed = 0
    total_refunded = 0
    total_redeemed_kurus = 0
    total_refunded_kurus = 0

    item_map: dict[tuple[uuid.UUID, uuid.UUID], dict] = {}
    history = [build_ledger_entry_response(db, e) for e in all_entries[:limit]]
    for entry in all_entries:
        qty = abs(entry.quantity_delta)
        amount = qty * entry.unit_price_kurus
        key = (entry.merchant_id, entry.product_id)
        if key not in item_map:
            m = db.get(Merchant, entry.merchant_id)
            p = db.get(Product, entry.product_id)
            item_map[key] = {
                "merchant_name": m.name if m else "",
                "product_name": p.name if p else "",
                "unit": p.unit if p else "adet",
                "loaded_qty": 0,
                "loaded_kurus": 0,
                "redeemed_qty": 0,
                "redeemed_kurus": 0,
                "refunded_qty": 0,
                "refunded_kurus": 0,
            }
        bucket = item_map[key]
        if entry.entry_type == "LOAD":
            total_loaded += qty
            total_loaded_kurus += amount
            bucket["loaded_qty"] += qty
            bucket["loaded_kurus"] += amount
        elif entry.entry_type == "REDEEM":
            total_redeemed += qty
            total_redeemed_kurus += amount
            bucket["redeemed_qty"] += qty
            bucket["redeemed_kurus"] += amount
        elif entry.entry_type == "REFUND":
            total_refunded += qty
            total_refunded_kurus += amount
            bucket["refunded_qty"] += qty
            bucket["refunded_kurus"] += amount

    spending_by_item = [
        CustomerProductSpendingItem(
            merchant_name=v["merchant_name"],
            product_name=v["product_name"],
            unit=v["unit"],
            loaded_qty=v["loaded_qty"],
            loaded_kurus=v["loaded_kurus"],
            redeemed_qty=v["redeemed_qty"],
            redeemed_kurus=v["redeemed_kurus"],
            refunded_qty=v["refunded_qty"],
            refunded_kurus=v["refunded_kurus"],
            net_spent_kurus=max(0, v["redeemed_kurus"] - v["refunded_kurus"]),
        )
        for v in sorted(item_map.values(), key=lambda x: (x["merchant_name"].lower(), x["product_name"].lower()))
    ]

    return (
        CustomerSummaryResponse(
            start_date=start_d.isoformat() if start_d else None,
            end_date=end_d.isoformat() if end_d else None,
            total_loaded_qty=total_loaded,
            total_loaded_kurus=total_loaded_kurus,
            total_redeemed_qty=total_redeemed,
            total_refunded_qty=total_refunded,
            total_redeemed_kurus=total_redeemed_kurus,
            total_refunded_kurus=total_refunded_kurus,
            net_spent_kurus=max(0, total_redeemed_kurus - total_refunded_kurus),
            balances=balances,
            spending_by_item=spending_by_item,
            history=history,
        ),
        tz,
    )


def _build_merchant_report(
    db: Session,
    merchant_id: uuid.UUID,
    start_str: str | None,
    end_str: str | None,
    tz_offset_minutes: int | None,
) -> tuple[MerchantReportResponse, timezone]:
    start_d, end_d, start_utc, end_utc, offset_min, tz = _parse_date_range(
        start_str, end_str, tz_offset_minutes, default_days=30
    )
    assert start_d is not None and end_d is not None and start_utc is not None and end_utc is not None

    merchant = db.get(Merchant, merchant_id)
    assert merchant is not None

    # Current remaining balances for ALL customers in this merchant
    ent_rows = db.execute(
        select(CustomerEntitlement, User, Product)
        .join(User, User.id == CustomerEntitlement.customer_user_id)
        .join(Product, Product.id == CustomerEntitlement.product_id)
        .where(CustomerEntitlement.merchant_id == merchant_id)
        .order_by(User.full_name.asc(), Product.name.asc())
    ).all()

    remaining_entitlements: list[EntitlementItem] = []
    balances_by_customer: dict[uuid.UUID, list[MerchantCustomerBalanceMini]] = {}
    for e, u, p in ent_rows:
        remaining_entitlements.append(
            EntitlementItem(
                id=e.id,
                merchant_id=merchant.id,
                merchant_name=merchant.name,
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
        )
        if e.balance_qty > 0:
            balances_by_customer.setdefault(u.id, []).append(
                MerchantCustomerBalanceMini(
                    product_name=p.name,
                    unit=p.unit,
                    balance_qty=e.balance_qty,
                    unit_price_kurus=p.unit_price_kurus,
                )
            )

    entries = db.execute(
        select(LedgerEntry)
        .where(
            LedgerEntry.merchant_id == merchant_id,
            LedgerEntry.created_at >= start_utc,
            LedgerEntry.created_at < end_utc,
        )
        .order_by(LedgerEntry.created_at.desc())
    ).scalars().all()

    entry_responses = [build_ledger_entry_response(db, e) for e in entries]

    total_loaded_qty = 0
    total_redeemed_qty = 0
    total_refunded_qty = 0
    total_loaded_kurus = 0
    total_redeemed_kurus = 0
    total_refunded_kurus = 0

    cust_map: dict[uuid.UUID, dict] = {}
    actor_map: dict[tuple[uuid.UUID, str], dict] = {}

    for er in entry_responses:
        qty = abs(er.quantity_delta)
        amount = qty * er.unit_price_kurus

        cm = cust_map.setdefault(
            er.customer_user_id,
            {
                "customer_user_id": er.customer_user_id,
                "customer_name": er.customer_name,
                "customer_email": er.customer_email,
                "loaded_qty": 0,
                "loaded_kurus": 0,
                "redeemed_qty": 0,
                "redeemed_kurus": 0,
                "refunded_qty": 0,
                "refunded_kurus": 0,
            },
        )
        akey = (er.actor_user_id, er.actor_role)
        am = actor_map.setdefault(
            akey,
            {
                "actor_user_id": er.actor_user_id,
                "actor_name": er.actor_name,
                "actor_role": er.actor_role,
                "total_actions": 0,
                "load_count": 0,
                "redeem_count": 0,
                "refund_count": 0,
                "total_loaded_kurus": 0,
                "total_redeemed_kurus": 0,
            },
        )
        am["total_actions"] += 1

        if er.entry_type == "LOAD":
            total_loaded_qty += qty
            total_loaded_kurus += amount
            cm["loaded_qty"] += qty
            cm["loaded_kurus"] += amount
            am["load_count"] += 1
            am["total_loaded_kurus"] += amount
        elif er.entry_type == "REDEEM":
            total_redeemed_qty += qty
            total_redeemed_kurus += amount
            cm["redeemed_qty"] += qty
            cm["redeemed_kurus"] += amount
            am["redeem_count"] += 1
            am["total_redeemed_kurus"] += amount
        elif er.entry_type == "REFUND":
            total_refunded_qty += qty
            total_refunded_kurus += amount
            cm["refunded_qty"] += qty
            cm["refunded_kurus"] += amount
            am["refund_count"] += 1

    # Include customers who still have remaining balance even if no activity in date range
    for e, u, _p in ent_rows:
        if e.balance_qty > 0 and u.id not in cust_map:
            cust_map[u.id] = {
                "customer_user_id": u.id,
                "customer_name": u.full_name,
                "customer_email": u.email,
                "loaded_qty": 0,
                "loaded_kurus": 0,
                "redeemed_qty": 0,
                "redeemed_kurus": 0,
                "refunded_qty": 0,
                "refunded_kurus": 0,
            }

    customer_earnings = [
        MerchantCustomerSummary(
            customer_user_id=v["customer_user_id"],
            customer_name=v["customer_name"],
            customer_email=v["customer_email"],
            loaded_qty=v["loaded_qty"],
            loaded_kurus=v["loaded_kurus"],
            redeemed_qty=v["redeemed_qty"],
            redeemed_kurus=v["redeemed_kurus"],
            refunded_qty=v["refunded_qty"],
            refunded_kurus=v["refunded_kurus"],
            net_redeemed_kurus=max(0, v["redeemed_kurus"] - v["refunded_kurus"]),
            remaining_balances=balances_by_customer.get(v["customer_user_id"], []),
        )
        for v in sorted(cust_map.values(), key=lambda x: (-x["loaded_kurus"], -x["redeemed_kurus"], x["customer_name"].lower()))
    ]

    actor_summary = [
        MerchantActorSummary(**v)
        for v in sorted(actor_map.values(), key=lambda x: (-x["total_actions"], x["actor_name"].lower()))
    ]

    return (
        MerchantReportResponse(
            merchant_id=merchant.id,
            merchant_name=merchant.name,
            start_date=start_d.isoformat(),
            end_date=end_d.isoformat(),
            tz_offset_minutes=offset_min,
            total_entries=len(entry_responses),
            total_loaded_qty=total_loaded_qty,
            total_redeemed_qty=total_redeemed_qty,
            total_refunded_qty=total_refunded_qty,
            total_loaded_kurus=total_loaded_kurus,
            total_redeemed_kurus=total_redeemed_kurus,
            total_refunded_kurus=total_refunded_kurus,
            net_redeemed_kurus=max(0, total_redeemed_kurus - total_refunded_kurus),
            customer_earnings=customer_earnings,
            actor_summary=actor_summary,
            remaining_entitlements=remaining_entitlements,
            entries=entry_responses,
        ),
        tz,
    )


def _enforce_report_email_rate(user_id: uuid.UUID, scope: str) -> None:
    if not get_settings().rate_limit_enabled:
        return
    allowed, retry_after = rate_limiter.check(f"report_email:{scope}:{user_id}", limit=5, window_seconds=600)
    if not allowed:
        raise api_error(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "RATE_LIMITED",
            f"Çok fazla rapor e-postası istendi. Lütfen {retry_after} saniye sonra tekrar deneyin.",
        )


@router.get("/reports/customer/summary", response_model=CustomerSummaryResponse)
def customer_summary(
    start_date: str | None = Query(default=None, description="YYYY-MM-DD"),
    end_date: str | None = Query(default=None, description="YYYY-MM-DD"),
    tz_offset_minutes: int | None = Query(default=None, ge=-720, le=840),
    limit: int = Query(default=200, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    summary, _tz = _build_customer_summary(db, current_user, start_date, end_date, tz_offset_minutes, limit=limit)
    return summary


@router.post("/reports/customer/email", response_model=ReportEmailResponse)
def send_customer_report_email(
    payload: ReportEmailRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _enforce_report_email_rate(current_user.id, "customer")
    summary, tz = _build_customer_summary(
        db, current_user, payload.start_date, payload.end_date, payload.tz_offset_minutes, limit=300
    )
    range_label = (
        f"{summary.start_date} - {summary.end_date}"
        if summary.start_date and summary.end_date
        else "Tüm Zamanlar"
    )
    lines = [
        f"Merhaba {current_user.full_name},",
        "",
        f"QR Hak Takip - Müşteri Harcama & İşlem Raporu ({range_label})",
        "============================================================",
        f"Toplam Yüklenen: {summary.total_loaded_qty} adet ({_fmt_tl(summary.total_loaded_kurus)})",
        f"Toplam Kullanılan: {summary.total_redeemed_qty} adet ({_fmt_tl(summary.total_redeemed_kurus)})",
        f"Toplam İade: {summary.total_refunded_qty} adet ({_fmt_tl(summary.total_refunded_kurus)})",
        f"Net Kullanım/Harcama: {_fmt_tl(summary.net_spent_kurus)}",
        "",
        "--- Güncel Kalan Haklarınız ---",
    ]
    if summary.balances:
        for b in summary.balances:
            lines.append(f"- {b.merchant_name} | {b.product_name}: {b.balance_qty} {b.unit}")
    else:
        lines.append("- Tanımlı hak bulunmuyor.")

    lines.extend(["", "--- Ürün Bazlı Harcama Özeti ---"])
    if summary.spending_by_item:
        for item in summary.spending_by_item:
            lines.append(
                f"- {item.merchant_name} / {item.product_name}: "
                f"Yüklenen {item.loaded_qty} ({_fmt_tl(item.loaded_kurus)}), "
                f"Kullanılan {item.redeemed_qty} ({_fmt_tl(item.redeemed_kurus)}), "
                f"İade {item.refunded_qty}, Net {_fmt_tl(item.net_spent_kurus)}"
            )
    else:
        lines.append("- Seçili tarih aralığında ürün hareketi yok.")

    lines.extend(["", "--- Detaylı İşlem Geçmişi ---"])
    if summary.history:
        for e in summary.history:
            local_dt = (ensure_utc(e.created_at) or utc_now()).astimezone(tz).strftime("%d.%m.%Y %H:%M")
            amount = abs(e.quantity_delta) * e.unit_price_kurus
            lines.append(
                f"[{local_dt}] {e.entry_type} | {e.merchant_name} | {e.product_name} "
                f"({e.quantity_delta:+d} {e.unit}) | {_fmt_tl(amount)} | Kalan: {e.balance_after}"
            )
    else:
        lines.append("- Seçili tarih aralığında işlem kaydı yok.")

    try:
        email_service.send_report(
            current_user.email,
            f"QR Hak Takip - Harcama Raporunuz ({range_label})",
            "\n".join(lines),
        )
    except Exception:
        raise api_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "EMAIL_DELIVERY_FAILED",
            "Rapor e-postası gönderilemedi. Lütfen daha sonra tekrar deneyin.",
        )

    return ReportEmailResponse(
        sent=True,
        recipient=current_user.email,
        message=f"Harcama raporunuz {current_user.email} adresine gönderildi.",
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


@router.get("/merchants/{merchant_id}/reports/overview", response_model=MerchantReportResponse)
def merchant_report_overview(
    merchant_id: uuid.UUID,
    start_date: str | None = Query(default=None, description="YYYY-MM-DD"),
    end_date: str | None = Query(default=None, description="YYYY-MM-DD"),
    tz_offset_minutes: int | None = Query(default=None, ge=-720, le=840),
    _actor: MerchantMember = Depends(require_merchant_role(["OWNER", "FULL_STAFF"])),
    db: Session = Depends(get_db),
):
    report, _tz = _build_merchant_report(db, merchant_id, start_date, end_date, tz_offset_minutes)
    return report


@router.post("/merchants/{merchant_id}/reports/email", response_model=ReportEmailResponse)
def send_merchant_report_email(
    merchant_id: uuid.UUID,
    payload: ReportEmailRequest,
    actor: MerchantMember = Depends(require_merchant_role(["OWNER", "FULL_STAFF"])),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _enforce_report_email_rate(current_user.id, f"merchant:{merchant_id}")
    report, tz = _build_merchant_report(
        db, merchant_id, payload.start_date, payload.end_date, payload.tz_offset_minutes
    )
    range_label = f"{report.start_date} - {report.end_date}"
    lines = [
        f"Merhaba {current_user.full_name} ({actor.role}),",
        "",
        f"{report.merchant_name} - Dükkan Gelir & Denetim Raporu ({range_label})",
        "============================================================",
        f"Toplam Yükleme (Satış): {report.total_loaded_qty} adet ({_fmt_tl(report.total_loaded_kurus)})",
        f"Toplam Kullanım (QR Düşüm): {report.total_redeemed_qty} adet ({_fmt_tl(report.total_redeemed_kurus)})",
        f"Toplam İade: {report.total_refunded_qty} adet ({_fmt_tl(report.total_refunded_kurus)})",
        f"Net Kullanılan Değer: {_fmt_tl(report.net_redeemed_kurus)}",
        "",
        "--- Kimden Ne Kadar Kazanıldı & Kalan Haklar ---",
    ]
    if report.customer_earnings:
        for c in report.customer_earnings:
            rem = ", ".join(f"{rb.balance_qty} {rb.unit} {rb.product_name}" for rb in c.remaining_balances) or "0"
            lines.append(
                f"- {c.customer_name} ({c.customer_email}): "
                f"Yüklenen {c.loaded_qty} ({_fmt_tl(c.loaded_kurus)}), "
                f"Kullanılan {c.redeemed_qty} ({_fmt_tl(c.redeemed_kurus)}), "
                f"İade {c.refunded_qty} | Kalan: {rem}"
            )
    else:
        lines.append("- Kayıt bulunmuyor.")

    lines.extend(["", "--- Yetkili İşlem Özeti ---"])
    if report.actor_summary:
        for a in report.actor_summary:
            lines.append(
                f"- {a.actor_name} ({a.actor_role}): "
                f"Toplam {a.total_actions} işlem "
                f"(Yükleme: {a.load_count} / {_fmt_tl(a.total_loaded_kurus)}, "
                f"QR Düşüm: {a.redeem_count} / {_fmt_tl(a.total_redeemed_kurus)}, "
                f"İade: {a.refund_count})"
            )
    else:
        lines.append("- Seçili tarih aralığında yetkili işlemi yok.")

    lines.extend(["", "--- Detaylı İşlem Geçmişi ---"])
    if report.entries:
        for e in report.entries:
            local_dt = (ensure_utc(e.created_at) or utc_now()).astimezone(tz).strftime("%d.%m.%Y %H:%M:%S")
            amount = abs(e.quantity_delta) * e.unit_price_kurus
            lines.append(
                f"[{local_dt}] {e.entry_type} | Müşteri: {e.customer_name} | "
                f"{e.product_name} ({e.quantity_delta:+d} {e.unit}) | {_fmt_tl(amount)} | "
                f"Yetkili: {e.actor_name} ({e.actor_role} / {e.device_id or '-'})"
            )
    else:
        lines.append("- Seçili tarih aralığında işlem kaydı yok.")

    try:
        email_service.send_report(
            current_user.email,
            f"{report.merchant_name} - Gelir & Denetim Raporu ({range_label})",
            "\n".join(lines),
        )
    except Exception:
        raise api_error(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "EMAIL_DELIVERY_FAILED",
            "Rapor e-postası gönderilemedi. Lütfen daha sonra tekrar deneyin.",
        )

    return ReportEmailResponse(
        sent=True,
        recipient=current_user.email,
        message=f"Dükkan raporunuz {current_user.email} adresine gönderildi.",
    )
