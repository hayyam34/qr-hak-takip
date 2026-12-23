import re
import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import ensure_utc, get_db, utc_now
from app.deps import api_error, get_current_user, require_merchant_role
from app.models import CustomerEntitlement, Merchant, MerchantMember, Product, User
from app.schemas import (
    CustomerLookupItem,
    EntitlementItem,
    MembershipSummary,
    MemberResponse,
    MemberUpdateRequest,
    MemberUpsertRequest,
    MerchantCreateRequest,
    MerchantResponse,
)

router = APIRouter(prefix="/api/v1/merchants", tags=["merchants"])


def _slugify(value: str) -> str:
    s = value.strip().lower()
    tr_map = str.maketrans("çğıöşü", "cgiosu")
    s = s.translate(tr_map)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or f"dukkan-{uuid.uuid4().hex[:6]}"


def _to_member_response(member: MerchantMember, user: User) -> MemberResponse:
    return MemberResponse(
        id=member.id,
        merchant_id=member.merchant_id,
        user_id=member.user_id,
        email=user.email,
        full_name=user.full_name,
        role=member.role,  # type: ignore[arg-type]
        status=member.status,  # type: ignore[arg-type]
        device_id=member.device_id,
        device_label=member.device_label,
        revoked_at=ensure_utc(member.revoked_at),
        created_at=ensure_utc(member.created_at) or utc_now(),
    )


@router.post("", response_model=MerchantResponse, status_code=status.HTTP_201_CREATED)
def create_merchant(
    payload: MerchantCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    base_slug = _slugify(payload.slug or payload.name)
    slug = base_slug
    counter = 1
    while db.execute(select(Merchant.id).where(Merchant.slug == slug)).scalar_one_or_none() is not None:
        counter += 1
        slug = f"{base_slug}-{counter}"

    merchant = Merchant(
        name=payload.name.strip(),
        slug=slug,
        owner_user_id=current_user.id,
        is_active=True,
        created_at=utc_now(),
    )
    db.add(merchant)
    db.flush()

    owner_member = MerchantMember(
        merchant_id=merchant.id,
        user_id=current_user.id,
        role="OWNER",
        status="ACTIVE",
        device_id=payload.device_id.strip() if payload.device_id and payload.device_id.strip() else None,
        device_label=payload.device_label.strip() if payload.device_label and payload.device_label.strip() else None,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    db.add(owner_member)
    db.commit()
    db.refresh(merchant)
    return MerchantResponse.model_validate(merchant)


@router.get("/mine", response_model=list[MembershipSummary])
def list_my_merchants(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(MerchantMember, Merchant)
        .join(Merchant, Merchant.id == MerchantMember.merchant_id)
        .where(MerchantMember.user_id == current_user.id)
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


@router.get("/{merchant_id}/members", response_model=list[MemberResponse])
def list_members(
    merchant_id: uuid.UUID,
    _actor: MerchantMember = Depends(require_merchant_role(["OWNER", "FULL_STAFF"])),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(MerchantMember, User)
        .join(User, User.id == MerchantMember.user_id)
        .where(MerchantMember.merchant_id == merchant_id)
        .order_by(MerchantMember.created_at.asc())
    ).all()
    return [_to_member_response(mm, u) for mm, u in rows]


@router.post("/{merchant_id}/members", response_model=MemberResponse, status_code=status.HTTP_201_CREATED)
def upsert_member(
    merchant_id: uuid.UUID,
    payload: MemberUpsertRequest,
    _owner: MerchantMember = Depends(require_merchant_role(["OWNER"])),
    db: Session = Depends(get_db),
):
    email = payload.email.strip().lower()
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "USER_NOT_FOUND", "Bu e-posta ile kayıtlı kullanıcı bulunamadı.")
    if not user.email_verified:
        raise api_error(status.HTTP_400_BAD_REQUEST, "USER_UNVERIFIED", "Kullanıcının e-posta adresi doğrulanmamış.")

    member = db.execute(
        select(MerchantMember).where(
            MerchantMember.merchant_id == merchant_id,
            MerchantMember.user_id == user.id,
        )
    ).scalar_one_or_none()

    clean_device_id = payload.device_id.strip() if payload.device_id and payload.device_id.strip() else None
    clean_label = payload.device_label.strip() if payload.device_label and payload.device_label.strip() else None

    if member is None:
        member = MerchantMember(
            merchant_id=merchant_id,
            user_id=user.id,
            role=payload.role,
            status=payload.status,
            device_id=clean_device_id,
            device_label=clean_label,
            created_at=utc_now(),
            updated_at=utc_now(),
        )
        db.add(member)
    else:
        member.role = payload.role
        member.status = payload.status
        member.device_id = clean_device_id
        member.device_label = clean_label
        if payload.status == "ACTIVE":
            member.revoked_at = None
            member.revoked_by_user_id = None
        member.updated_at = utc_now()

    db.commit()
    db.refresh(member)
    return _to_member_response(member, user)


@router.patch("/{merchant_id}/members/{member_id}", response_model=MemberResponse)
def update_member(
    merchant_id: uuid.UUID,
    member_id: uuid.UUID,
    payload: MemberUpdateRequest,
    owner: MerchantMember = Depends(require_merchant_role(["OWNER"])),
    db: Session = Depends(get_db),
):
    member = db.execute(
        select(MerchantMember).where(
            MerchantMember.id == member_id,
            MerchantMember.merchant_id == merchant_id,
        )
    ).scalar_one_or_none()
    if member is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "MEMBER_NOT_FOUND", "Çalışan kaydı bulunamadı.")

    if member.user_id == owner.user_id and payload.status in ("PASSIVE", "REVOKED"):
        raise api_error(status.HTTP_400_BAD_REQUEST, "CANNOT_REVOKE_SELF", "Kendi yönetici yetkinizi iptal edemezsiniz.")

    if payload.role is not None:
        member.role = payload.role
    if payload.status is not None:
        member.status = payload.status
        if payload.status == "REVOKED":
            member.revoked_at = utc_now()
            member.revoked_by_user_id = owner.user_id
        elif payload.status == "ACTIVE":
            member.revoked_at = None
            member.revoked_by_user_id = None
    if payload.device_id is not None:
        member.device_id = payload.device_id.strip() or None
    if payload.device_label is not None:
        member.device_label = payload.device_label.strip() or None

    member.updated_at = utc_now()
    db.commit()
    db.refresh(member)
    user = db.get(User, member.user_id)
    assert user is not None
    return _to_member_response(member, user)


@router.post("/{merchant_id}/members/{member_id}/revoke", response_model=MemberResponse)
def revoke_member(
    merchant_id: uuid.UUID,
    member_id: uuid.UUID,
    owner: MerchantMember = Depends(require_merchant_role(["OWNER"])),
    db: Session = Depends(get_db),
):
    member = db.execute(
        select(MerchantMember).where(
            MerchantMember.id == member_id,
            MerchantMember.merchant_id == merchant_id,
        )
    ).scalar_one_or_none()
    if member is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "MEMBER_NOT_FOUND", "Çalışan kaydı bulunamadı.")
    if member.user_id == owner.user_id:
        raise api_error(status.HTTP_400_BAD_REQUEST, "CANNOT_REVOKE_SELF", "Kendi yönetici yetkinizi iptal edemezsiniz.")

    member.status = "REVOKED"
    member.revoked_at = utc_now()
    member.revoked_by_user_id = owner.user_id
    member.updated_at = utc_now()
    db.commit()
    db.refresh(member)
    user = db.get(User, member.user_id)
    assert user is not None
    return _to_member_response(member, user)


@router.get("/{merchant_id}/customers", response_model=list[CustomerLookupItem])
def list_or_search_customers(
    merchant_id: uuid.UUID,
    q: str | None = Query(default=None, description="Email or full name search"),
    _actor: MerchantMember = Depends(require_merchant_role(["OWNER", "FULL_STAFF", "REDEEM_ONLY"])),
    db: Session = Depends(get_db),
):
    merchant = db.get(Merchant, merchant_id)
    merchant_name = merchant.name if merchant else ""

    if q and q.strip():
        needle = f"%{q.strip().lower()}%"
        users = db.execute(
            select(User)
            .where(User.email_verified.is_(True))
            .where((User.email.ilike(needle)) | (User.full_name.ilike(needle)))
            .order_by(User.full_name.asc())
            .limit(30)
        ).scalars().all()
    else:
        customer_ids = db.execute(
            select(CustomerEntitlement.customer_user_id)
            .where(CustomerEntitlement.merchant_id == merchant_id)
            .distinct()
        ).scalars().all()
        if not customer_ids:
            return []
        users = db.execute(
            select(User).where(User.id.in_(customer_ids)).order_by(User.full_name.asc())
        ).scalars().all()

    result: list[CustomerLookupItem] = []
    for u in users:
        ents = db.execute(
            select(CustomerEntitlement, Product)
            .join(Product, Product.id == CustomerEntitlement.product_id)
            .where(
                CustomerEntitlement.merchant_id == merchant_id,
                CustomerEntitlement.customer_user_id == u.id,
            )
            .order_by(Product.name.asc())
        ).all()
        balances = [
            EntitlementItem(
                id=e.id,
                merchant_id=merchant_id,
                merchant_name=merchant_name,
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
            for e, p in ents
        ]
        result.append(
            CustomerLookupItem(
                user_id=u.id,
                email=u.email,
                full_name=u.full_name,
                balances=balances,
            )
        )
    return result
