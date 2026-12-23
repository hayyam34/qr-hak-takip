"""Initial schema for QR Hak Takip.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-23
"""
from pathlib import Path
from typing import Sequence, Union

from alembic import op

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        sql_path = Path(__file__).resolve().parents[2] / "sql" / "001_initial_schema.sql"
        op.execute(sql_path.read_text(encoding="utf-8"))
    else:
        from app.database import Base
        from app import models  # noqa: F401
        Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_ledger_entries_immutable ON ledger_entries;")
        op.execute("DROP FUNCTION IF EXISTS prevent_ledger_mutation();")
    for table in (
        "ledger_entries",
        "redeem_intents",
        "customer_entitlements",
        "products",
        "merchant_members",
        "merchants",
        "users",
    ):
        op.execute(f"DROP TABLE IF EXISTS {table} CASCADE;" if bind.dialect.name == "postgresql" else f"DROP TABLE IF EXISTS {table};")
