"""HelpDesk dis bildirim kanallari icin Adapter paketi disavumlari.

Uyumsuz saglayicilari (Adaptee) ve bunlari NotificationService arayuzune
uyarlayan somut Adapter siniflarini disari aktarir.
"""

from helpdesk.patterns.adapter.adapters import EmailAdapter, SMSAdapter
from helpdesk.patterns.adapter.providers import (
    ExternalEmailClient,
    LegacySMSClient,
)

__all__ = [
    "LegacySMSClient",
    "ExternalEmailClient",
    "SMSAdapter",
    "EmailAdapter",
]