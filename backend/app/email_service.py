from dataclasses import dataclass
from email.message import EmailMessage
import logging
import smtplib

from app.config import get_settings

logger = logging.getLogger("qr_hak_takip.email")


@dataclass
class SentEmail:
    to: str
    subject: str
    body: str
    otp_code: str | None = None


def _clean_header(value: str) -> str:
    return value.replace("\r", " ").replace("\n", " ").strip()


class EmailService:
    def __init__(self) -> None:
        self.sent_messages: list[SentEmail] = []

    def clear(self) -> None:
        self.sent_messages.clear()

    def send_otp(self, to_email: str, full_name: str, otp_code: str, expire_minutes: int) -> None:
        settings = get_settings()
        safe_to = _clean_header(to_email)
        safe_name = _clean_header(full_name)
        safe_from = _clean_header(settings.smtp_from)
        subject = _clean_header("QR Hak Takip - E-posta Doğrulama Kodu")
        body = (
            f"Merhaba {safe_name},\n\n"
            f"E-posta doğrulama kodunuz: {otp_code}\n"
            f"Bu kod {expire_minutes} dakika boyunca geçerlidir.\n\n"
            "Eğer bu işlemi siz yapmadıysanız bu e-postayı yok sayabilirsiniz."
        )
        record = SentEmail(to=safe_to, subject=subject, body=body, otp_code=otp_code)

        if settings.smtp_mode.lower() != "smtp":
            self.sent_messages.append(record)
            print(f"[EMAIL-CONSOLE] to={safe_to} otp={otp_code}", flush=True)
            logger.info("[EMAIL-CONSOLE] OTP email queued for %s (mode=%s)", safe_to, settings.smtp_mode)
            return

        if not settings.smtp_host:
            raise RuntimeError("SMTP_HOST must be configured when SMTP_MODE=smtp")

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = safe_from
        msg["To"] = safe_to
        msg.set_content(body)

        if settings.smtp_use_ssl:
            with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15) as server:
                if settings.smtp_user:
                    server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
                if settings.smtp_use_tls:
                    server.starttls()
                if settings.smtp_user:
                    server.login(settings.smtp_user, settings.smtp_password)
                server.send_message(msg)
        self.sent_messages.append(record)


email_service = EmailService()
