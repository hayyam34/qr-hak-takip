import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db, utc_now
from app.deps import api_error, require_merchant_role
from app.models import MerchantMember, Product
from app.schemas import ProductCreateRequest, ProductResponse, ProductUpdateRequest

router = APIRouter(prefix="/api/v1/merchants/{merchant_id}/products", tags=["products"])


@router.get("", response_model=list[ProductResponse])
def list_products(
    merchant_id: uuid.UUID,
    include_inactive: bool = False,
    _actor: MerchantMember = Depends(require_merchant_role(["OWNER", "FULL_STAFF", "REDEEM_ONLY"])),
    db: Session = Depends(get_db),
):
    stmt = select(Product).where(Product.merchant_id == merchant_id)
    if not include_inactive:
        stmt = stmt.where(Product.is_active.is_(True))
    products = db.execute(stmt.order_by(Product.name.asc())).scalars().all()
    return [ProductResponse.model_validate(p) for p in products]


@router.post("", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(
    merchant_id: uuid.UUID,
    payload: ProductCreateRequest,
    _owner: MerchantMember = Depends(require_merchant_role(["OWNER"])),
    db: Session = Depends(get_db),
):
    name = payload.name.strip()
    existing = db.execute(
        select(Product.id).where(Product.merchant_id == merchant_id, Product.name == name)
    ).scalar_one_or_none()
    if existing is not None:
        raise api_error(status.HTTP_409_CONFLICT, "PRODUCT_EXISTS", "Bu isimde bir ürün zaten var.")

    product = Product(
        merchant_id=merchant_id,
        name=name,
        unit=payload.unit.strip(),
        unit_price_kurus=payload.unit_price_kurus,
        is_active=True,
        created_at=utc_now(),
    )
    db.add(product)
    db.commit()
    db.refresh(product)
    return ProductResponse.model_validate(product)


@router.patch("/{product_id}", response_model=ProductResponse)
def update_product(
    merchant_id: uuid.UUID,
    product_id: uuid.UUID,
    payload: ProductUpdateRequest,
    _owner: MerchantMember = Depends(require_merchant_role(["OWNER"])),
    db: Session = Depends(get_db),
):
    product = db.execute(
        select(Product).where(Product.id == product_id, Product.merchant_id == merchant_id)
    ).scalar_one_or_none()
    if product is None:
        raise api_error(status.HTTP_404_NOT_FOUND, "PRODUCT_NOT_FOUND", "Ürün bulunamadı.")

    if payload.name is not None:
        product.name = payload.name.strip()
    if payload.unit is not None:
        product.unit = payload.unit.strip()
    if payload.unit_price_kurus is not None:
        product.unit_price_kurus = payload.unit_price_kurus
    if payload.is_active is not None:
        product.is_active = payload.is_active

    db.commit()
    db.refresh(product)
    return ProductResponse.model_validate(product)
