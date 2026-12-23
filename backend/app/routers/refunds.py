import uuid

from fastapi import APIRouter, Depends, Header, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_merchant_role
from app.models import MerchantMember
from app.schemas import LedgerEntryResponse, RefundRequest
from app.services.ledger_service import build_ledger_entry_response, refund_ledger_entry

router = APIRouter(prefix="/api/v1/merchants/{merchant_id}/refunds", tags=["refunds"])


@router.post("", response_model=LedgerEntryResponse, status_code=status.HTTP_201_CREATED)
def create_refund(
    merchant_id: uuid.UUID,
    payload: RefundRequest,
    actor: MerchantMember = Depends(require_merchant_role(["OWNER", "FULL_STAFF"])),
    x_device_id: str | None = Header(default=None, alias="X-Device-Id"),
    x_idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
):
    idem_key = (payload.idempotency_key or x_idempotency_key or str(uuid.uuid4())).strip()
    entry = refund_ledger_entry(
        db,
        merchant_id=merchant_id,
        actor_member=actor,
        actor_device_id=x_device_id.strip() if x_device_id else None,
        ref_entry_id=payload.ref_entry_id,
        reason=payload.reason,
        idempotency_key=idem_key,
    )
    return build_ledger_entry_response(db, entry)
