from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import auth, entitlements, merchants, products, qr, refunds, reports

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Esnaf & Müşteri Ters Yönlü Karekod Hak Takip REST API",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Device-Id", "Idempotency-Key"],
)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok", "service": "qr-hak-takip-api", "smtp_mode": settings.smtp_mode}


app.include_router(auth.router)
app.include_router(merchants.router)
app.include_router(products.router)
app.include_router(entitlements.router)
app.include_router(qr.router)
app.include_router(refunds.router)
app.include_router(reports.router)
