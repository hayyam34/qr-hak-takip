from datetime import datetime, timedelta, timezone
import uuid

from sqlalchemy import select
from sqlalchemy.dialects import postgresql

from app.email_service import email_service
from app.models import CustomerEntitlement, RedeemIntent


def _register_verify_login(client, email: str, full_name: str, password: str = "GucluParola123!"):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": full_name, "password": password},
    )
    assert reg.status_code == 201, reg.text
    assert reg.json()["dev_otp_hint"] is None  # Never leak OTP when EXPOSE_DEV_OTP=false

    # Login before email verification must be blocked
    blocked = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["code"] == "EMAIL_NOT_VERIFIED"

    # Fetch OTP from console email service mock
    otp_msg = next(m for m in reversed(email_service.sent_messages) if m.to == email.lower())
    assert otp_msg.otp_code is not None

    ver = client.post("/api/v1/auth/verify-email", json={"email": email, "otp_code": otp_msg.otp_code})
    assert ver.status_code == 200, ver.text

    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    data = login.json()
    return data["access_token"], data["user"]


def _auth_headers(token: str, device_id: str | None = None, idempotency_key: str | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if device_id:
        headers["X-Device-Id"] = device_id
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    return headers


def test_health_and_cors(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    pre = client.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "https://hayyam34.github.io",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert pre.status_code == 200
    assert pre.headers.get("access-control-allow-origin") == "https://hayyam34.github.io"


def test_end_to_end_rbac_qr_refund_revocation_and_reports(client, db_session_factory):
    # 1. Users: owner, full staff, redeem-only staff, customer Y, other customer Z
    owner_tok, owner = _register_verify_login(client, "owner@firin.example.com", "Ahmet Usta")
    full_tok, full_staff = _register_verify_login(client, "kasa@firin.example.com", "Mehmet Kasa")
    red_tok, redeem_staff = _register_verify_login(client, "tezgahtar@firin.example.com", "Ayşe Tezgah")
    cust_tok, cust_y = _register_verify_login(client, "y@musteri.example.com", "Y Müşteri")
    other_tok, _cust_z = _register_verify_login(client, "z@musteri.example.com", "Z Müşteri")

    # Verify /me
    me = client.get("/api/v1/auth/me", headers=_auth_headers(owner_tok))
    assert me.status_code == 200
    assert me.json()["user"]["id"] == owner["id"]

    # 2. Create merchant & products
    m_res = client.post(
        "/api/v1/merchants",
        json={"name": "Bereket Fırını", "device_id": "owner-phone-1", "device_label": "Patron Tel"},
        headers=_auth_headers(owner_tok, "owner-phone-1"),
    )
    assert m_res.status_code == 201, m_res.text
    merchant_id = m_res.json()["id"]

    p_ekmek = client.post(
        f"/api/v1/merchants/{merchant_id}/products",
        json={"name": "Ekmek", "unit": "adet", "unit_price_kurus": 1500},
        headers=_auth_headers(owner_tok, "owner-phone-1"),
    )
    assert p_ekmek.status_code == 201
    ekmek_id = p_ekmek.json()["id"]

    p_kahve = client.post(
        f"/api/v1/merchants/{merchant_id}/products",
        json={"name": "Kahve", "unit": "fincan", "unit_price_kurus": 6000},
        headers=_auth_headers(owner_tok, "owner-phone-1"),
    )
    assert p_kahve.status_code == 201

    # 3. Assign staff roles with device binding
    s_full = client.post(
        f"/api/v1/merchants/{merchant_id}/members",
        json={
            "email": full_staff["email"],
            "role": "FULL_STAFF",
            "status": "ACTIVE",
            "device_id": "staff-full-dev-1",
            "device_label": "Kasa Tablet",
        },
        headers=_auth_headers(owner_tok, "owner-phone-1"),
    )
    assert s_full.status_code == 201

    s_red = client.post(
        f"/api/v1/merchants/{merchant_id}/members",
        json={
            "email": redeem_staff["email"],
            "role": "REDEEM_ONLY",
            "status": "ACTIVE",
            "device_id": "staff-red-dev-1",
            "device_label": "Tezgah Tel",
        },
        headers=_auth_headers(owner_tok, "owner-phone-1"),
    )
    assert s_red.status_code == 201
    redeem_member_id = s_red.json()["id"]

    # Device mismatch must be rejected
    bad_dev = client.get(
        f"/api/v1/merchants/{merchant_id}/products",
        headers=_auth_headers(redeem_tok := red_tok, "WRONG-DEVICE"),
    )
    assert bad_dev.status_code == 403
    assert bad_dev.json()["detail"]["code"] == "DEVICE_NOT_AUTHORIZED"

    # 4. RBAC matrix checks
    # REDEEM_ONLY cannot create product
    assert client.post(
        f"/api/v1/merchants/{merchant_id}/products",
        json={"name": "Simit", "unit": "adet", "unit_price_kurus": 1000},
        headers=_auth_headers(redeem_tok, "staff-red-dev-1"),
    ).status_code == 403

    # REDEEM_ONLY cannot load entitlements
    assert client.post(
        f"/api/v1/merchants/{merchant_id}/entitlements/load",
        json={"customer_email": cust_y["email"], "product_id": ekmek_id, "quantity": 5},
        headers=_auth_headers(redeem_tok, "staff-red-dev-1"),
    ).status_code == 403

    # REDEEM_ONLY cannot view daily audit log
    assert client.get(
        f"/api/v1/merchants/{merchant_id}/reports/daily",
        headers=_auth_headers(redeem_tok, "staff-red-dev-1"),
    ).status_code == 403

    # FULL_STAFF cannot manage staff
    assert client.post(
        f"/api/v1/merchants/{merchant_id}/members",
        json={"email": cust_y["email"], "role": "REDEEM_ONLY"},
        headers=_auth_headers(full_tok, "staff-full-dev-1"),
    ).status_code == 403

    # 5. FULL_STAFF loads 10 Ekmek for customer Y (with idempotency check)
    load_key = "load-ekmek-001"
    load1 = client.post(
        f"/api/v1/merchants/{merchant_id}/entitlements/load",
        json={"customer_email": cust_y["email"], "product_id": ekmek_id, "quantity": 10, "note": "Haftalık paket"},
        headers=_auth_headers(full_tok, "staff-full-dev-1", load_key),
    )
    assert load1.status_code == 201, load1.text
    assert load1.json()["balance_after"] == 10
    assert load1.json()["entry_type"] == "LOAD"

    # Retry with same idempotency_key must NOT double load
    load_dup = client.post(
        f"/api/v1/merchants/{merchant_id}/entitlements/load",
        json={"customer_email": cust_y["email"], "product_id": ekmek_id, "quantity": 10},
        headers=_auth_headers(full_tok, "staff-full-dev-1", load_key),
    )
    assert load_dup.status_code == 201
    assert load_dup.json()["id"] == load1.json()["id"]
    assert load_dup.json()["balance_after"] == 10

    # 6. REDEEM_ONLY creates dynamic reverse QR for 3 Ekmek
    intent_res = client.post(
        f"/api/v1/merchants/{merchant_id}/redeem-intents",
        json={"customer_user_id": cust_y["id"], "product_id": ekmek_id, "quantity": 3},
        headers=_auth_headers(redeem_tok, "staff-red-dev-1"),
    )
    assert intent_res.status_code == 201, intent_res.text
    intent_data = intent_res.json()
    qr_token = intent_data["qr_token"]
    intent_id = intent_data["id"]

    # Over-balance intent rejected
    over_res = client.post(
        f"/api/v1/merchants/{merchant_id}/redeem-intents",
        json={"customer_user_id": cust_y["id"], "product_id": ekmek_id, "quantity": 50},
        headers=_auth_headers(redeem_tok, "staff-red-dev-1"),
    )
    assert over_res.status_code == 409
    assert over_res.json()["detail"]["code"] == "INSUFFICIENT_BALANCE"

    # Tampered QR rejected
    tampered = qr_token[:-1] + ("0" if qr_token[-1] != "0" else "1")
    assert client.post(
        "/api/v1/qr/confirm",
        json={"qr_token": tampered},
        headers=_auth_headers(cust_tok, "cust-phone-y"),
    ).status_code == 400

    # Wrong customer rejected
    assert client.post(
        "/api/v1/qr/inspect",
        json={"qr_token": qr_token},
        headers=_auth_headers(other_tok, "cust-phone-z"),
    ).status_code == 403

    # Correct customer inspects QR
    inspect_res = client.post(
        "/api/v1/qr/inspect",
        json={"qr_token": qr_token},
        headers=_auth_headers(cust_tok, "cust-phone-y"),
    )
    assert inspect_res.status_code == 200, inspect_res.text
    assert inspect_res.json()["quantity"] == 3
    assert inspect_res.json()["balance_after_qty"] == 7

    # Customer confirms QR
    redeem_key = "redeem-001"
    confirm_res = client.post(
        "/api/v1/qr/confirm",
        json={"qr_token": qr_token},
        headers=_auth_headers(cust_tok, "cust-phone-y", redeem_key),
    )
    assert confirm_res.status_code == 200, confirm_res.text
    redeem_entry = confirm_res.json()
    assert redeem_entry["entry_type"] == "REDEEM"
    assert redeem_entry["quantity_delta"] == -3
    assert redeem_entry["balance_after"] == 7
    assert redeem_entry["actor_user_id"] == redeem_staff["id"]
    assert redeem_entry["actor_role"] == "REDEEM_ONLY"
    assert redeem_entry["device_id"] == "staff-red-dev-1"

    # Safe idempotent retry succeeds with same ledger entry
    confirm_retry = client.post(
        "/api/v1/qr/confirm",
        json={"qr_token": qr_token},
        headers=_auth_headers(cust_tok, "cust-phone-y", redeem_key),
    )
    assert confirm_retry.status_code == 200
    assert confirm_retry.json()["id"] == redeem_entry["id"]

    # Reuse with NEW idempotency key fails (409)
    confirm_reuse = client.post(
        "/api/v1/qr/confirm",
        json={"qr_token": qr_token},
        headers=_auth_headers(cust_tok, "cust-phone-y", "redeem-different-key"),
    )
    assert confirm_reuse.status_code == 409
    assert confirm_reuse.json()["detail"]["code"] == "QR_ALREADY_USED"

    # Merchant poll sees REDEEMED
    poll_res = client.get(
        f"/api/v1/merchants/{merchant_id}/redeem-intents/{intent_id}",
        headers=_auth_headers(redeem_tok, "staff-red-dev-1"),
    )
    assert poll_res.status_code == 200
    assert poll_res.json()["status"] == "REDEEMED"

    # 7. Expired QR returns 410 Gone
    exp_intent = client.post(
        f"/api/v1/merchants/{merchant_id}/redeem-intents",
        json={"customer_user_id": cust_y["id"], "product_id": ekmek_id, "quantity": 1},
        headers=_auth_headers(full_tok, "staff-full-dev-1"),
    )
    assert exp_intent.status_code == 201
    exp_id = uuid.UUID(exp_intent.json()["id"])
    exp_token = exp_intent.json()["qr_token"]
    with db_session_factory() as db:
        row = db.get(RedeemIntent, exp_id)
        row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        db.commit()
    exp_confirm = client.post(
        "/api/v1/qr/confirm",
        json={"qr_token": exp_token},
        headers=_auth_headers(cust_tok, "cust-phone-y"),
    )
    assert exp_confirm.status_code == 410
    assert exp_confirm.json()["detail"]["code"] == "QR_EXPIRED"

    # 8. Refund (REDEEM_ONLY denied, FULL_STAFF allowed, double-refund denied)
    assert client.post(
        f"/api/v1/merchants/{merchant_id}/refunds",
        json={"ref_entry_id": redeem_entry["id"], "reason": "Yanlış adet seçildi"},
        headers=_auth_headers(redeem_tok, "staff-red-dev-1"),
    ).status_code == 403

    refund_res = client.post(
        f"/api/v1/merchants/{merchant_id}/refunds",
        json={"ref_entry_id": redeem_entry["id"], "reason": "Müşteri siparişi iptal etti"},
        headers=_auth_headers(full_tok, "staff-full-dev-1", "refund-001"),
    )
    assert refund_res.status_code == 201, refund_res.text
    refund_entry = refund_res.json()
    assert refund_entry["entry_type"] == "REFUND"
    assert refund_entry["ref_entry_id"] == redeem_entry["id"]
    assert refund_entry["quantity_delta"] == 3
    assert refund_entry["balance_after"] == 10
    assert refund_entry["reason"] == "Müşteri siparişi iptal etti"

    # Second refund on same ref_entry_id must fail
    refund_dup = client.post(
        f"/api/v1/merchants/{merchant_id}/refunds",
        json={"ref_entry_id": redeem_entry["id"], "reason": "Tekrar iade denemesi"},
        headers=_auth_headers(full_tok, "staff-full-dev-1", "refund-002"),
    )
    assert refund_dup.status_code == 409
    assert refund_dup.json()["detail"]["code"] == "ALREADY_REFUNDED"

    # 9. Customer summary report
    cust_sum = client.get("/api/v1/reports/customer/summary", headers=_auth_headers(cust_tok))
    assert cust_sum.status_code == 200
    cs = cust_sum.json()
    assert cs["total_loaded_qty"] == 10
    assert cs["total_redeemed_qty"] == 3
    assert cs["total_refunded_qty"] == 3
    assert cs["net_spent_kurus"] == 0
    assert len(cs["history"]) == 3  # LOAD + REDEEM + REFUND (never deleted)

    # 10. Merchant daily audit log (both today TR and empty day)
    today_tr = (datetime.now(timezone.utc) + timedelta(hours=3)).date().isoformat()
    daily = client.get(
        f"/api/v1/merchants/{merchant_id}/reports/daily?date={today_tr}&tz_offset_minutes=180",
        headers=_auth_headers(full_tok, "staff-full-dev-1"),
    )
    assert daily.status_code == 200, daily.text
    dj = daily.json()
    assert dj["total_entries"] == 3
    assert dj["total_loaded_qty"] == 10
    assert dj["total_redeemed_qty"] == 3
    assert dj["total_refunded_qty"] == 3
    assert any(e["actor_role"] == "REDEEM_ONLY" and e["device_id"] == "staff-red-dev-1" for e in dj["entries"])

    empty_day = client.get(
        f"/api/v1/merchants/{merchant_id}/reports/daily?date=2020-01-01&tz_offset_minutes=180",
        headers=_auth_headers(owner_tok, "owner-phone-1"),
    )
    assert empty_day.status_code == 200
    assert empty_day.json()["total_entries"] == 0

    # 11. Instant staff REVOCATION blocks immediately
    # First create a pending QR issued by redeem_staff
    pending_before_revoke = client.post(
        f"/api/v1/merchants/{merchant_id}/redeem-intents",
        json={"customer_user_id": cust_y["id"], "product_id": ekmek_id, "quantity": 1},
        headers=_auth_headers(redeem_tok, "staff-red-dev-1"),
    )
    assert pending_before_revoke.status_code == 201
    pending_token = pending_before_revoke.json()["qr_token"]

    revoke_res = client.post(
        f"/api/v1/merchants/{merchant_id}/members/{redeem_member_id}/revoke",
        headers=_auth_headers(owner_tok, "owner-phone-1"),
    )
    assert revoke_res.status_code == 200
    assert revoke_res.json()["status"] == "REVOKED"

    # Revoked staff is immediately blocked on API calls
    after_revoke = client.post(
        f"/api/v1/merchants/{merchant_id}/redeem-intents",
        json={"customer_user_id": cust_y["id"], "product_id": ekmek_id, "quantity": 1},
        headers=_auth_headers(redeem_tok, "staff-red-dev-1"),
    )
    assert after_revoke.status_code == 403
    assert after_revoke.json()["detail"]["code"] == "MEMBER_REVOKED"

    # Even the pending QR issued by the now-revoked staff cannot be confirmed
    blocked_confirm = client.post(
        "/api/v1/qr/confirm",
        json={"qr_token": pending_token},
        headers=_auth_headers(cust_tok, "cust-phone-y"),
    )
    assert blocked_confirm.status_code == 403
    assert blocked_confirm.json()["detail"]["code"] == "ISSUER_REVOKED"


def test_postgresql_for_update_locking_compiled():
    """Verify SQLAlchemy emits PostgreSQL SELECT ... FOR UPDATE locks."""
    ent_stmt = (
        select(CustomerEntitlement)
        .where(CustomerEntitlement.balance_qty >= 0)
        .with_for_update()
    )
    ent_sql = str(ent_stmt.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE" in ent_sql

    intent_stmt = select(RedeemIntent).with_for_update()
    intent_sql = str(intent_stmt.compile(dialect=postgresql.dialect()))
    assert "FOR UPDATE" in intent_sql


def test_security_headers_and_health_hides_internal_mode(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert "smtp_mode" not in res.json()
    assert res.headers.get("x-content-type-options") == "nosniff"
    assert res.headers.get("x-frame-options") == "DENY"
    assert res.headers.get("referrer-policy") == "no-referrer"

    api_res = client.get("/api/v1/auth/me")
    assert api_res.status_code == 401
    assert api_res.headers.get("cache-control") == "no-store"


def test_security_otp_lockout_and_no_enumeration(client):
    # Non-existent user returns generic INVALID_OTP (no user enumeration)
    no_user = client.post(
        "/api/v1/auth/verify-email",
        json={"email": "hayalet@example.com", "otp_code": "123456"},
    )
    assert no_user.status_code == 400
    assert no_user.json()["detail"]["code"] == "INVALID_OTP"

    # Register real user and brute-force 5 wrong OTP attempts
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "brute@example.com", "full_name": "Brute Test", "password": "GucluParola123!"},
    )
    assert reg.status_code == 201
    real_otp = next(m for m in reversed(email_service.sent_messages) if m.to == "brute@example.com").otp_code
    wrong_otp = "000000" if real_otp != "000000" else "999999"

    for _ in range(4):
        r = client.post("/api/v1/auth/verify-email", json={"email": "brute@example.com", "otp_code": wrong_otp})
        assert r.status_code == 400
        assert r.json()["detail"]["code"] == "INVALID_OTP"

    fifth = client.post("/api/v1/auth/verify-email", json={"email": "brute@example.com", "otp_code": wrong_otp})
    assert fifth.status_code == 429
    assert fifth.json()["detail"]["code"] == "OTP_LOCKED"

    # Even the real OTP is now invalidated (cleared from DB)
    after = client.post("/api/v1/auth/verify-email", json={"email": "brute@example.com", "otp_code": real_otp})
    assert after.status_code == 410


def test_security_tenant_isolation_idempotency_conflict_passive_issuer_and_last_owner(client):
    owner_a_tok, owner_a = _register_verify_login(client, "ownera@example.com", "Owner A")
    owner_b_tok, _owner_b = _register_verify_login(client, "ownerb@example.com", "Owner B")
    staff_tok, staff_a = _register_verify_login(client, "staffa@example.com", "Staff A")
    cust_tok, cust_a = _register_verify_login(client, "custa@example.com", "Cust A")

    # Merchant A & B
    ma = client.post("/api/v1/merchants", json={"name": "Dükkan A"}, headers=_auth_headers(owner_a_tok)).json()["id"]
    mb = client.post("/api/v1/merchants", json={"name": "Dükkan B"}, headers=_auth_headers(owner_b_tok)).json()["id"]
    pa = client.post(
        f"/api/v1/merchants/{ma}/products",
        json={"name": "Ekmek", "unit": "adet", "unit_price_kurus": 1500},
        headers=_auth_headers(owner_a_tok),
    ).json()["id"]

    # Last active OWNER cannot demote self via upsert_member
    demote_self = client.post(
        f"/api/v1/merchants/{ma}/members",
        json={"email": owner_a["email"], "role": "REDEEM_ONLY", "status": "ACTIVE"},
        headers=_auth_headers(owner_a_tok),
    )
    assert demote_self.status_code == 400
    assert demote_self.json()["detail"]["code"] == "LAST_OWNER_REQUIRED"

    # Load entitlement for Cust A in Merchant A
    load_ok = client.post(
        f"/api/v1/merchants/{ma}/entitlements/load",
        json={"customer_email": cust_a["email"], "product_id": pa, "quantity": 5},
        headers=_auth_headers(owner_a_tok, idempotency_key="shared-idem-key"),
    )
    assert load_ok.status_code == 201

    # Reusing same idempotency_key with different quantity MUST return 409 IDEMPOTENCY_CONFLICT
    load_conflict = client.post(
        f"/api/v1/merchants/{ma}/entitlements/load",
        json={"customer_email": cust_a["email"], "product_id": pa, "quantity": 9},
        headers=_auth_headers(owner_a_tok, idempotency_key="shared-idem-key"),
    )
    assert load_conflict.status_code == 409
    assert load_conflict.json()["detail"]["code"] == "IDEMPOTENCY_CONFLICT"

    # Cross-merchant wildcard search MUST NOT leak Cust A to Merchant B
    scrape = client.get(f"/api/v1/merchants/{mb}/customers?q=@", headers=_auth_headers(owner_b_tok))
    assert scrape.status_code == 200
    assert scrape.json() == []

    # Exact email lookup works for OWNER/FULL_STAFF in Merchant B so first-time loading still works
    exact = client.get(
        f"/api/v1/merchants/{mb}/customers?q={cust_a['email']}",
        headers=_auth_headers(owner_b_tok),
    )
    assert exact.status_code == 200
    assert len(exact.json()) == 1

    # Add REDEEM_ONLY staff to Merchant A, verify exact-email cross-tenant lookup is blocked for REDEEM_ONLY
    staff_member_id = client.post(
        f"/api/v1/merchants/{ma}/members",
        json={"email": staff_a["email"], "role": "REDEEM_ONLY", "status": "ACTIVE"},
        headers=_auth_headers(owner_a_tok),
    ).json()["id"]

    # Generate QR by staff A, then set staff A to PASSIVE -> QR must be rejected
    qr_tok = client.post(
        f"/api/v1/merchants/{ma}/redeem-intents",
        json={"customer_user_id": cust_a["id"], "product_id": pa, "quantity": 1},
        headers=_auth_headers(staff_tok),
    ).json()["qr_token"]

    redeem_only_lookup = client.get(
        f"/api/v1/merchants/{ma}/customers?q=ownerb@example.com",
        headers=_auth_headers(staff_tok),
    )
    assert redeem_only_lookup.status_code == 200
    assert redeem_only_lookup.json() == []

    client.patch(
        f"/api/v1/merchants/{ma}/members/{staff_member_id}",
        json={"status": "PASSIVE"},
        headers=_auth_headers(owner_a_tok),
    )
    passive_inspect = client.post("/api/v1/qr/inspect", json={"qr_token": qr_tok}, headers=_auth_headers(cust_tok))
    assert passive_inspect.status_code == 403
    assert passive_inspect.json()["detail"]["code"] == "ISSUER_INACTIVE"

    passive_confirm = client.post("/api/v1/qr/confirm", json={"qr_token": qr_tok}, headers=_auth_headers(cust_tok))
    assert passive_confirm.status_code == 403
    assert passive_confirm.json()["detail"]["code"] == "ISSUER_INACTIVE"


def test_production_secret_validation():
    import pytest
    from app.config import Settings

    bad = Settings(
        database_url="postgresql+psycopg://u:p@db:5432/app",
        jwt_secret="CHANGE_ME_AT_LEAST_32_CHARS_RANDOM_SECRET",
        qr_signing_secret="another-secret-value-at-least-32-characters",
    )
    with pytest.raises(RuntimeError):
        bad.validate_production_secrets()

    same = Settings(
        database_url="postgresql+psycopg://u:p@db:5432/app",
        jwt_secret="a" * 40,
        qr_signing_secret="a" * 40,
    )
    with pytest.raises(RuntimeError):
        same.validate_production_secrets()

    good = Settings(
        database_url="postgresql+psycopg://u:p@db:5432/app",
        jwt_secret="a" * 40,
        qr_signing_secret="b" * 40,
    )
    good.validate_production_secrets()


def test_date_range_reports_and_email_export(client):
    owner_tok, owner = _register_verify_login(client, "rpt_owner@example.com", "Kafe Sahibi")
    staff_tok, staff = _register_verify_login(client, "rpt_staff@example.com", "Barista Ali")
    cust_tok, cust = _register_verify_login(client, "rpt_cust@example.com", "Müşteri Ayşe")

    mid = client.post("/api/v1/merchants", json={"name": "Moda Kafe"}, headers=_auth_headers(owner_tok)).json()["id"]
    pid = client.post(
        f"/api/v1/merchants/{mid}/products",
        json={"name": "Latte", "unit": "fincan", "unit_price_kurus": 10000},
        headers=_auth_headers(owner_tok),
    ).json()["id"]
    client.post(
        f"/api/v1/merchants/{mid}/members",
        json={"email": staff["email"], "role": "REDEEM_ONLY", "status": "ACTIVE"},
        headers=_auth_headers(owner_tok),
    )

    client.post(
        f"/api/v1/merchants/{mid}/entitlements/load",
        json={"customer_email": cust["email"], "product_id": pid, "quantity": 5},
        headers=_auth_headers(owner_tok, idempotency_key="rpt-load-1"),
    )
    qr = client.post(
        f"/api/v1/merchants/{mid}/redeem-intents",
        json={"customer_user_id": cust["id"], "product_id": pid, "quantity": 2},
        headers=_auth_headers(staff_tok),
    ).json()["qr_token"]
    client.post("/api/v1/qr/confirm", json={"qr_token": qr}, headers=_auth_headers(cust_tok))

    today_tr = (datetime.now(timezone.utc) + timedelta(hours=3)).date().isoformat()
    cust_sum = client.get(
        f"/api/v1/reports/customer/summary?start_date={today_tr}&end_date={today_tr}&tz_offset_minutes=180",
        headers=_auth_headers(cust_tok),
    )
    assert cust_sum.status_code == 200
    cs = cust_sum.json()
    assert cs["total_loaded_kurus"] == 50000
    assert cs["total_redeemed_kurus"] == 20000
    assert len(cs["spending_by_item"]) == 1
    assert cs["spending_by_item"][0]["product_name"] == "Latte"

    # Empty historical range still keeps current balance intact
    empty_sum = client.get(
        "/api/v1/reports/customer/summary?start_date=2020-01-01&end_date=2020-01-02",
        headers=_auth_headers(cust_tok),
    )
    assert empty_sum.status_code == 200
    assert empty_sum.json()["total_redeemed_kurus"] == 0
    assert empty_sum.json()["balances"][0]["balance_qty"] == 3

    # Customer report email
    email_service.clear()
    c_mail = client.post(
        "/api/v1/reports/customer/email",
        json={"start_date": today_tr, "end_date": today_tr, "tz_offset_minutes": 180},
        headers=_auth_headers(cust_tok),
    )
    assert c_mail.status_code == 200
    assert len(email_service.sent_messages) == 1
    assert "Latte" in email_service.sent_messages[0].body
    assert "200,00 TL" in email_service.sent_messages[0].body

    # Merchant overview report
    m_rpt = client.get(
        f"/api/v1/merchants/{mid}/reports/overview?start_date={today_tr}&end_date={today_tr}&tz_offset_minutes=180",
        headers=_auth_headers(owner_tok),
    )
    assert m_rpt.status_code == 200
    mr = m_rpt.json()
    assert mr["total_loaded_kurus"] == 50000
    assert mr["total_redeemed_kurus"] == 20000
    assert len(mr["customer_earnings"]) == 1
    assert mr["customer_earnings"][0]["customer_email"] == cust["email"]
    assert mr["customer_earnings"][0]["remaining_balances"][0]["balance_qty"] == 3
    assert len(mr["actor_summary"]) == 2
    assert len(mr["remaining_entitlements"]) == 1

    # REDEEM_ONLY denied merchant report email
    assert client.post(
        f"/api/v1/merchants/{mid}/reports/email",
        json={"start_date": today_tr, "end_date": today_tr},
        headers=_auth_headers(staff_tok),
    ).status_code == 403

    # OWNER gets merchant report email
    email_service.clear()
    m_mail = client.post(
        f"/api/v1/merchants/{mid}/reports/email",
        json={"start_date": today_tr, "end_date": today_tr, "tz_offset_minutes": 180},
        headers=_auth_headers(owner_tok),
    )
    assert m_mail.status_code == 200
    assert len(email_service.sent_messages) == 1
    assert owner["email"] == email_service.sent_messages[0].to
    assert "Müşteri Ayşe" in email_service.sent_messages[0].body
    assert "Barista Ali" in email_service.sent_messages[0].body
