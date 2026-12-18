"""Uyumsuz arayüzlere sahip harici bildirim sağlayıcı simülasyonları."""

import re

_PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9\-\s()]{4,}$")


# Adapter: Adaptee (Eski SMS sağlayıcısı)
class LegacySMSClient:
    """Farklı parametre ve doğrulama kurallarına sahip harici SMS istemcisi."""

    def __init__(
        self, sender_id: str = "HELPDESK", max_length: int = 160
    ) -> None:
        self.sender_id = sender_id
        self.max_length = max_length
        self.sent_messages: list[dict[str, str]] = []

    def dispatch_sms(
        self,
        phone_number: str,
        text_body: str,
        *,
        sender: str | None = None,
    ) -> dict[str, str]:
        """Telefon numarası ve metin uzunluğunu doğrulayıp SMS gönderir."""
        cleaned_phone = (phone_number or "").strip()
        digit_count = sum(ch.isdigit() for ch in cleaned_phone)
        if not _PHONE_PATTERN.match(cleaned_phone) or digit_count < 5:
            raise ValueError(f"Invalid phone number: {phone_number!r}")

        cleaned_body = (text_body or "").strip()
        if not cleaned_body:
            raise ValueError("SMS text_body must not be empty")
        if len(cleaned_body) > self.max_length:
            raise ValueError(
                f"SMS text_body exceeds {self.max_length} characters"
            )

        effective_sender = (sender or self.sender_id).strip() or self.sender_id
        record = {
            "to": cleaned_phone,
            "body": cleaned_body,
            "sender": effective_sender,
        }
        self.sent_messages.append(record)
        return {
            "status": "SENT",
            "to": cleaned_phone,
            "sender": effective_sender,
            "length": str(len(cleaned_body)),
        }


# Adapter: Adaptee (Harici e-posta sağlayıcısı)
class ExternalEmailClient:
    """HTML e-posta gönderen ve mesaj kimliği dönen harici istemci."""

    def __init__(self, from_address: str = "noreply@helpdesk.local") -> None:
        self.from_address = from_address
        self.sent_emails: list[dict[str, str]] = []

    def deliver_mail(
        self,
        to_addr: str,
        subject: str,
        html_body: str,
        *,
        from_addr: str | None = None,
    ) -> str:
        """E-posta adresini ve alanları doğrulayıp mesaj kimliği üretir."""
        cleaned_to = (to_addr or "").strip()
        local, sep, domain = cleaned_to.partition("@")
        if not sep or not local or "." not in domain:
            raise ValueError(f"Invalid email address: {to_addr!r}")

        cleaned_subject = (subject or "").strip()
        if not cleaned_subject:
            raise ValueError("Email subject must not be empty")

        cleaned_html = (html_body or "").strip()
        if not cleaned_html:
            raise ValueError("Email html_body must not be empty")

        effective_from = (from_addr or self.from_address).strip() or self.from_address
        message_id = f"msg-{len(self.sent_emails) + 1:04d}"
        self.sent_emails.append(
            {
                "message_id": message_id,
                "from": effective_from,
                "to": cleaned_to,
                "subject": cleaned_subject,
                "html_body": cleaned_html,
            }
        )
        return message_id
    