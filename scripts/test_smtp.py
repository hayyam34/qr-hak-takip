"""Safe SMTP connectivity & test email sender for QR Hak Takip.

Reads SMTP settings from the local `.env` file and sends a single test email
WITHOUT printing credentials or passwords.

Usage:
    python scripts/test_smtp.py recipient@example.com
"""
from __future__ import annotations

from email.message import EmailMessage
from pathlib import Path
import smtplib
import sys

ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / ".env"


def _load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        raise FileNotFoundError(f".env bulunamadı: {path}")
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        key, val = s.split("=", 1)
        values[key.strip()] = val.strip().strip('"').strip("'")
    return values


def main() -> None:
    if len(sys.argv) != 2 or "@" not in sys.argv[1]:
        print("Kullanım: python scripts/test_smtp.py alici@ornek.com")
        sys.exit(2)

    recipient = sys.argv[1].strip()
    env = _load_env(ENV_PATH)

    mode = env.get("SMTP_MODE", "console").lower()
    if mode != "smtp":
        print("SMTP_MODE şu anda 'smtp' değil (mevcut:", mode, ").")
        print(".env içinde SMTP_MODE=smtp ve ücretsiz Gmail/Brevo bilgilerini doldurup tekrar deneyin.")
        sys.exit(1)

    host = env.get("SMTP_HOST", "")
    port = int(env.get("SMTP_PORT", "587") or 587)
    user = env.get("SMTP_USER", "")
    password = env.get("SMTP_PASSWORD", "")
    sender = env.get("SMTP_FROM", user)
    use_tls = env.get("SMTP_USE_TLS", "true").lower() == "true"
    use_ssl = env.get("SMTP_USE_SSL", "false").lower() == "true"

    if not host or not sender:
        print("Hata: .env içinde SMTP_HOST ve SMTP_FROM zorunludur.")
        sys.exit(1)

    msg = EmailMessage()
    msg["Subject"] = "QR Hak Takip - SMTP Test E-postası"
    msg["From"] = sender
    msg["To"] = recipient
    msg.set_content("QR Hak Takip SMTP ayarlarınız başarıyla çalışıyor.")

    print(f"SMTP bağlantısı test ediliyor: {host}:{port} (ssl={use_ssl}, starttls={use_tls}) ...")
    if use_ssl:
        with smtplib.SMTP_SSL(host, port, timeout=15) as server:
            if user:
                server.login(user, password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=15) as server:
            if use_tls:
                server.starttls()
            if user:
                server.login(user, password)
            server.send_message(msg)
    print(f"Başarılı: Test e-postası {recipient} adresine gönderildi.")


if __name__ == "__main__":
    main()
