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


class EmailService:
    def __init__(self) -> None:
        self.sent_messages: list[SentEmail] = []

    def clear(self) -> None:
        self.sent_messages.clear()

    def send_otp(self, to_email: str, full_name: str, otp_code: str, expire_minutes: int) -> None:
        settings = get_settings()
        subject = "QR Hak Takip - E-posta Doğrulama Kodu"
        body = (
            f"Merhaba {full_name},\n\n"
            f"E-posta doğrulama kodunuz: {otp_code}\n"
            f"Bu kod {expire_minutes} dakika boyunca geçerlidir.\n\n"
            "Eğer bu işlemi siz yapmadıysanız bu e-postayı yok sayabilirsiniz."
        )
        record = SentEmail(to=to_email, subject=subject, body=body, otp_code=otp_code)

        if settings.smtp_mode.lower() != "smtp":
            self.sent_messages.append(record)
            print(f"[EMAIL-CONSOLE] to={to_email} otp={otp_code}", flush=True)
            logger.info("[EMAIL-CONSOLE] OTP email queued for %s (mode=%s)", to_email, settings.smtp_mode)
            return

        if not settings.smtp_host:
            raise RuntimeError("SMTP_HOST must be configured when SMTP_MODE=smtp")

        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = settings.smtp_from
        msg["To"] = to_email
        msg.set_content(body)

        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
            if settings.smtp_use_tls:
                server.starttls()
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(msg)
        self.sent_messages.append(record)


email_service = EmailService()
