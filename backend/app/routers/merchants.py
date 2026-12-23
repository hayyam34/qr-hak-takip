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


def _ensure_another_active_owner(db: Session, merchant_id: uuid.UUID, excluding_member_id: uuid.UUID) -> None:
    other_owner = db.execute(
        select(MerchantMember.id).where(
            MerchantMember.merchant_id == merchant_id,
            MerchantMember.id != excluding_member_id,
            MerchantMember.role == "OWNER",
            MerchantMember.status == "ACTIVE",
        )
    ).first()
    if other_owner is None:
        raise api_error(
            status.HTTP_400_BAD_REQUEST,
            "LAST_OWNER_REQUIRED",
            "Dükkanda en az bir aktif yönetici (OWNER) kalmalıdır.",
        )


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
        if member.role == "OWNER" and member.status == "ACTIVE" and (
            payload.role != "OWNER" or payload.status != "ACTIVE"
        ):
            _ensure_another_active_owner(db, merchant_id, member.id)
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

    next_role = payload.role if payload.role is not None else member.role
    next_status = payload.status if payload.status is not None else member.status
    if member.role == "OWNER" and member.status == "ACTIVE" and (
        next_role != "OWNER" or next_status != "ACTIVE"
    ):
        _ensure_another_active_owner(db, merchant_id, member.id)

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
    q: str | None = Query(default=None, description="Search merchant customers or exact email (OWNER/FULL_STAFF)"),
    actor: MerchantMember = Depends(require_merchant_role(["OWNER", "FULL_STAFF", "REDEEM_ONLY"])),
    db: Session = Depends(get_db),
):
    merchant = db.get(Merchant, merchant_id)
    merchant_name = merchant.name if merchant else ""

    customer_ids = db.execute(
        select(CustomerEntitlement.customer_user_id)
        .where(CustomerEntitlement.merchant_id == merchant_id)
        .distinct()
    ).scalars().all()

    users_by_id: dict[uuid.UUID, User] = {}
    if q and q.strip():
        raw_q = q.strip().lower()
        # Tenant-scoped search only within this merchant's existing customers
        if customer_ids:
            needle = f"%{raw_q}%"
            existing_matches = db.execute(
                select(User)
                .where(User.id.in_(customer_ids), User.email_verified.is_(True))
                .where((User.email.ilike(needle)) | (User.full_name.ilike(needle)))
                .order_by(User.full_name.asc())
                .limit(30)
            ).scalars().all()
            for u in existing_matches:
                users_by_id[u.id] = u
        # Allow exact email lookup for OWNER/FULL_STAFF so new customers can be loaded without wildcard scraping
        if actor.role in ("OWNER", "FULL_STAFF") and "@" in raw_q and not raw_q.startswith("%") and "%" not in raw_q:
            exact = db.execute(
                select(User).where(User.email == raw_q, User.email_verified.is_(True))
            ).scalar_one_or_none()
            if exact is not None:
                users_by_id[exact.id] = exact
        users = sorted(users_by_id.values(), key=lambda u: u.full_name.lower())
    else:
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
