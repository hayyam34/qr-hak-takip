from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "QR Hak Takip API"
    database_url: str = "sqlite:///./dev_local.db"

    jwt_secret: str = "dev-only-jwt-secret-change-me-in-production-32chars"
    jwt_algorithm: str = "HS256"
    jwt_access_expire_minutes: int = 1440
    qr_signing_secret: str = "dev-only-qr-hmac-secret-change-me-in-production-32"

    cors_origins: str = "https://hayyam34.github.io"
    qr_intent_ttl_seconds: int = 120
    default_tz_offset_minutes: int = 180
    otp_expire_minutes: int = 10

    smtp_mode: str = "console"  # "console" | "smtp"
    expose_dev_otp: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "noreply@example.com"
    smtp_use_tls: bool = True
    smtp_use_ssl: bool = False

    enable_docs: bool = True
    rate_limit_enabled: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        items = [origin.strip().rstrip("/") for origin in self.cors_origins.split(",")]
        return [origin for origin in items if origin]

    def validate_production_secrets(self) -> None:
        if not self.database_url.lower().startswith("postgresql"):
            return
        for label, value in (
            ("JWT_SECRET", self.jwt_secret),
            ("QR_SIGNING_SECRET", self.qr_signing_secret),
        ):
            if len(value) < 32 or "dev-only" in value or "CHANGE_ME" in value:
                raise RuntimeError(f"{label} must be a strong secret of at least 32 characters in production.")
        if self.jwt_secret == self.qr_signing_secret:
            raise RuntimeError("JWT_SECRET and QR_SIGNING_SECRET must be distinct values.")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
