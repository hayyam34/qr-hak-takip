from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routers import auth, entitlements, merchants, products, qr, refunds, reports

settings = get_settings()
settings.validate_production_secrets()

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Esnaf & Müşteri Ters Yönlü Karekod Hak Takip REST API",
    docs_url="/docs" if settings.enable_docs else None,
    redoc_url="/redoc" if settings.enable_docs else None,
    openapi_url="/openapi.json" if settings.enable_docs else None,
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Device-Id", "Idempotency-Key"],
)


@app.get("/health", tags=["system"])
def health():
    return {"status": "ok", "service": "qr-hak-takip-api"}


app.include_router(auth.router)
app.include_router(merchants.router)
app.include_router(products.router)
app.include_router(entitlements.router)
app.include_router(qr.router)
app.include_router(refunds.router)
app.include_router(reports.router)
