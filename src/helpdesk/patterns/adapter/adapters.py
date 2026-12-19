"""NotificationService cagrisi ile harici SMS ve E-posta saglayicilari
arasinda kopru kuran somut Nesne Adaptoru (Object Adapter) siniflari.
"""

from __future__ import annotations

import html
import re
from typing import Final

from helpdesk.models.exceptions import ValidationError
from helpdesk.patterns.adapter.providers import (
    ExternalEmailClient,
    LegacySMSClient,
)
from helpdesk.patterns.decorator.notification import NotificationService

_PHONE_PATTERN: Final[re.Pattern[str]] = re.compile(r"^\+?[0-9][0-9\-\s()]{4,}$")
_MIN_PHONE_DIGITS: Final[int] = 5
_DEFAULT_SUBJECT_PREFIX: Final[str] = "[HelpDesk]"
_MAX_SUBJECT_LINE_LENGTH: Final[int] = 72
_ELLIPSIS: Final[str] = "..."


def _normalize_text(value: str | None) -> str:
    """Istege bagli metin degerini kirpar ve tipini kontrol eder."""
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValidationError(f"Metin bekleniyordu, {type(value).__name__} alindi.")
    return value.strip()


def _looks_like_phone(value: str) -> bool:
    """Girdinin gecerli bir telefon numarasi bicimine uyup uymadigini doner."""
    if not _PHONE_PATTERN.match(value):
        return False
    digit_count = sum(ch.isdigit() for ch in value)
    return digit_count >= _MIN_PHONE_DIGITS


def _looks_like_email(value: str) -> bool:
    """Girdinin temel kullanici@alan.uzanti yapisina uyup uymadigini doner."""
    if not value or " " in value:
        return False
    local, sep, domain = value.partition("@")
    if not sep or not local or not domain or "." not in domain:
        return False
    return all(bool(part) for part in domain.split("."))


class SMSAdapter(NotificationService):
    """NotificationService.send() cagrisini LegacySMSClient.dispatch_sms() ile esler."""

    def __init__(
        self,
        client: LegacySMSClient,
        *,
        default_phone: str | None = None,
        recipient_phones: dict[str, str] | None = None,
        sender: str | None = None,
    ) -> None:
        # Bilesim ile uyumlu saglayici ornegini zorunlu kilar.
        if not isinstance(client, LegacySMSClient):
            raise TypeError("client bir LegacySMSClient ornegi olmalidir")

        self._client: LegacySMSClient = client
        self._default_phone: str | None = (
            _normalize_text(default_phone) or None
            if default_phone is not None
            else None
        )
        if self._default_phone is not None and not _looks_like_phone(self._default_phone):
            raise ValidationError(
                f"Gecersiz varsayilan SMS numarasi: {default_phone!r}"
            )

        self._recipient_phones: dict[str, str] = {}
        if recipient_phones:
            for alias, phone in recipient_phones.items():
                self.register_recipient(alias, phone)

        normalized_sender = _normalize_text(sender) if sender is not None else ""
        self._sender: str | None = normalized_sender or None

    @property
    def client(self) -> LegacySMSClient:
        """Sarmalanan LegacySMSClient ornegini dondurur."""
        return self._client

    @property
    def default_phone(self) -> str | None:
        """Varsayilan yedek telefon numarasini dondurur."""
        return self._default_phone

    @property
    def sender(self) -> str | None:
        """Gonderici kimligi gecersiz kilma degerini dondurur."""
        return self._sender

    @property
    def recipient_phones(self) -> dict[str, str]:
        """Kayitli takma ad - telefon eslemelerinin kopyasini dondurur."""
        return dict(self._recipient_phones)

    def register_recipient(self, alias: str, phone_number: str) -> None:
        """Alici takma adini telefon numarasina baglar."""
        clean_alias = _normalize_text(alias)
        if not clean_alias:
            raise ValidationError("Alici takma adi bos olamaz.")
        clean_phone = _normalize_text(phone_number)
        if not _looks_like_phone(clean_phone):
            raise ValidationError(
                f"Gecersiz telefon numarasi ({clean_alias}): {phone_number!r}"
            )
        self._recipient_phones[clean_alias] = clean_phone

    def send(self, recipient: str, message: str) -> None:
        """Mesaji bicimlendirip LegacySMSClient uzerinden gonderir."""
        phone_number = self.resolve_recipient(recipient)
        text_body = self._format_sms_body(message)
        try:
            self._client.dispatch_sms(
                phone_number=phone_number,
                text_body=text_body,
                sender=self._sender,
            )
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

    def resolve_recipient(self, recipient: str) -> str:
        """Alici bilgisini takma ad, dogrudan numara veya varsayilana cozumler."""
        raw = _normalize_text(recipient)
        if raw in self._recipient_phones:
            return self._recipient_phones[raw]
        if _looks_like_phone(raw):
            return raw
        if self._default_phone is not None:
            return self._default_phone
        if not raw:
            raise ValidationError("SMS alici telefon numarasi zorunludur.")
        raise ValidationError(f"Gecersiz SMS alici numarasi: {recipient!r}")

    def _format_sms_body(self, message: str) -> str:
        """Metni temizler ve saglayicinin max_length sinirina gore kisaltir."""
        cleaned = _normalize_text(message)
        if not cleaned:
            raise ValidationError("Bildirim mesaji bos olamaz.")

        max_len = self._client.max_length
        if len(cleaned) <= max_len:
            return cleaned
        if max_len <= len(_ELLIPSIS):
            return cleaned[:max_len]
        return f"{cleaned[: max_len - len(_ELLIPSIS)]}{_ELLIPSIS}"


class EmailAdapter(NotificationService):
    """NotificationService.send() cagrisini ExternalEmailClient.deliver_mail() ile esler."""

    def __init__(
        self,
        client: ExternalEmailClient,
        *,
        default_email: str | None = None,
        recipient_emails: dict[str, str] | None = None,
        subject_prefix: str = _DEFAULT_SUBJECT_PREFIX,
        from_addr: str | None = None,
    ) -> None:
        # Bilesim ile uyumlu e-posta saglayicisi zorunludur.
        if not isinstance(client, ExternalEmailClient):
            raise TypeError("client bir ExternalEmailClient ornegi olmalidir")

        self._client: ExternalEmailClient = client
        self._default_email: str | None = (
            _normalize_text(default_email) or None
            if default_email is not None
            else None
        )
        if self._default_email is not None and not _looks_like_email(self._default_email):
            raise ValidationError(
                f"Gecersiz varsayilan e-posta adresi: {default_email!r}"
            )

        self._recipient_emails: dict[str, str] = {}
        if recipient_emails:
            for alias, email_addr in recipient_emails.items():
                self.register_recipient(alias, email_addr)

        cleaned_prefix = _normalize_text(subject_prefix)
        self._subject_prefix: str = cleaned_prefix or _DEFAULT_SUBJECT_PREFIX

        cleaned_from = _normalize_text(from_addr) if from_addr is not None else ""
        self._from_addr: str | None = cleaned_from or None

    @property
    def client(self) -> ExternalEmailClient:
        """Sarmalanan ExternalEmailClient ornegini dondurur."""
        return self._client

    @property
    def default_email(self) -> str | None:
        """Varsayilan yedek e-posta adresini dondurur."""
        return self._default_email

    @property
    def subject_prefix(self) -> str:
        """Konu satiri onekini dondurur."""
        return self._subject_prefix

    @property
    def from_addr(self) -> str | None:
        """Gonderen e-posta gecersiz kilma degerini dondurur."""
        return self._from_addr

    @property
    def recipient_emails(self) -> dict[str, str]:
        """Kayitli takma ad - e-posta eslemelerinin kopyasini dondurur."""
        return dict(self._recipient_emails)

    def register_recipient(self, alias: str, email_address: str) -> None:
        """Alici takma adini e-posta adresine baglar."""
        clean_alias = _normalize_text(alias)
        if not clean_alias:
            raise ValidationError("Alici takma adi bos olamaz.")
        clean_email = _normalize_text(email_address)
        if not _looks_like_email(clean_email):
            raise ValidationError(
                f"Gecersiz e-posta adresi ({clean_alias}): {email_address!r}"
            )
        self._recipient_emails[clean_alias] = clean_email

    def send(self, recipient: str, message: str) -> None:
        """Mesaji konu ve HTML govdeye donusturup ExternalEmailClient ile gonderir."""
        to_addr = self.resolve_recipient(recipient)
        cleaned = _normalize_text(message)
        if not cleaned:
            raise ValidationError("Bildirim mesaji bos olamaz.")

        subject = self._build_subject(cleaned)
        html_body = self._format_html_body(cleaned)

        try:
            self._client.deliver_mail(
                to_addr=to_addr,
                subject=subject,
                html_body=html_body,
                from_addr=self._from_addr,
            )
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

    def resolve_recipient(self, recipient: str) -> str:
        """Alici bilgisini takma ad, dogrudan adres veya varsayilana cozumler."""
        raw = _normalize_text(recipient)
        if raw in self._recipient_emails:
            return self._recipient_emails[raw]
        if _looks_like_email(raw):
            return raw
        if self._default_email is not None:
            return self._default_email
        if not raw:
            raise ValidationError("E-posta alici adresi zorunludur.")
        raise ValidationError(f"Gecersiz e-posta alici adresi: {recipient!r}")

    def _build_subject(self, cleaned_message: str) -> str:
        """Ilk satirdan sinirli uzunlukta e-posta konu satiri uretir."""
        first_line = cleaned_message.splitlines()[0].strip()
        if len(first_line) > _MAX_SUBJECT_LINE_LENGTH:
            cutoff = _MAX_SUBJECT_LINE_LENGTH - len(_ELLIPSIS)
            first_line = f"{first_line[:cutoff]}{_ELLIPSIS}"
        return f"{self._subject_prefix} {first_line}"

    @staticmethod
    def _format_html_body(cleaned_message: str) -> str:
        """Duz metin bildirimi HTML kacisli paragraf icerigine cevirir."""
        escaped = html.escape(cleaned_message).replace("\n", "<br>")
        return f"<p>{escaped}</p>"
    