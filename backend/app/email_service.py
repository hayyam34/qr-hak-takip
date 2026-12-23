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

    def _deliver_email(
        self,
        *,
        to_email: str,
        subject: str,
        body: str,
        otp_code: str | None = None,
        console_tag: str = "EMAIL-CONSOLE",
    ) -> None:
        settings = get_settings()
        safe_to = _clean_header(to_email)
        safe_from = _clean_header(settings.smtp_from)
        safe_subject = _clean_header(subject)
        record = SentEmail(to=safe_to, subject=safe_subject, body=body, otp_code=otp_code)

        if settings.smtp_mode.lower() != "smtp":
            self.sent_messages.append(record)
            if otp_code is not None:
                print(f"[{console_tag}] to={safe_to} otp={otp_code}", flush=True)
            else:
                print(f"[{console_tag}] to={safe_to} subject={safe_subject}", flush=True)
            logger.info("[%s] email queued for %s (mode=%s)", console_tag, safe_to, settings.smtp_mode)
            return

        if not settings.smtp_host:
            raise RuntimeError("SMTP_HOST must be configured when SMTP_MODE=smtp")

        msg = EmailMessage()
        msg["Subject"] = safe_subject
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

    def send_otp(self, to_email: str, full_name: str, otp_code: str, expire_minutes: int) -> None:
        safe_name = _clean_header(full_name)
        subject = "QR Hak Takip - E-posta Doğrulama Kodu"
        body = (
            f"Merhaba {safe_name},\n\n"
            f"E-posta doğrulama kodunuz: {otp_code}\n"
            f"Bu kod {expire_minutes} dakika boyunca geçerlidir.\n\n"
            "Eğer bu işlemi siz yapmadıysanız bu e-postayı yok sayabilirsiniz."
        )
        self._deliver_email(
            to_email=to_email,
            subject=subject,
            body=body,
            otp_code=otp_code,
            console_tag="EMAIL-CONSOLE",
        )

    def send_report(self, to_email: str, subject: str, body: str) -> None:
        self._deliver_email(
            to_email=to_email,
            subject=subject,
            body=body,
            otp_code=None,
            console_tag="REPORT-EMAIL-CONSOLE",
        )


email_service = EmailService()
