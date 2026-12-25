"""Concrete Template Method processors for each ticket category."""

import re
from typing import Any

from helpdesk.models.exceptions import ValidationError
from helpdesk.models.ticket import (
    AccountTicket,
    HardwareTicket,
    TechnicalTicket,
    Ticket,
)
from helpdesk.models.ticket_types import TicketCategory, TicketPriority
from helpdesk.patterns.factory.abstract_creator import (
    ACCOUNT_PATTERN,
    TECHNICAL_COMPONENTS,
)
from helpdesk.patterns.template_method.base_processor import TicketProcessor

_HARDWARE_TAG_PATTERN = re.compile(r"^PC-\d{4}$")
_HARDWARE_URGENT_WORDS = re.compile(
    r"\b(smoke|fire|outage|dead|broken|offline)\b",
    re.IGNORECASE,
)
_ACCOUNT_LOCKOUT_PATTERN = re.compile(
    r"\b(locked|lockout|password)\b",
    re.IGNORECASE,
)


class TechnicalTicketProcessor(TicketProcessor):
    """Template Method ConcreteClass for TECHNICAL tickets."""

    category = TicketCategory.TECHNICAL

    def _validate_category_fields(
        self, category_fields: dict[str, Any]
    ) -> dict[str, Any]:
        raw = category_fields.get("component")
        if raw is None or not str(raw).strip():
            raise ValidationError("'component' is required for TECHNICAL tickets.")
        canonical = str(raw).strip().lower()
        if canonical not in TECHNICAL_COMPONENTS:
            raise ValidationError(
                f"Component '{raw}' is unknown. "
                f"Allowed: {', '.join(TECHNICAL_COMPONENTS)}"
            )
        return {"component": canonical}

    def _analyze_and_classify(
        self,
        title: str,
        description: str,
        category_fields: dict[str, Any],
    ) -> str:
        component = category_fields["component"]
        return f"TECHNICAL:{component.upper()}"

    def _default_priority_for(
        self,
        description: str,
        classification: str,
        category_fields: dict[str, Any],
    ) -> str:
        if category_fields["component"] in ("database", "network"):
            return TicketPriority.HIGH
        return TicketPriority.MEDIUM

    def _escalation_targets(
        self, ticket: Ticket, classification: str
    ) -> tuple[str, ...]:
        return ticket.escalation_level() if isinstance(ticket, TechnicalTicket) else ()


class AccountTicketProcessor(TicketProcessor):
    """Template Method ConcreteClass for ACCOUNT tickets."""

    category = TicketCategory.ACCOUNT

    def _validate_category_fields(
        self, category_fields: dict[str, Any]
    ) -> dict[str, Any]:
        raw = category_fields.get("affected_account")
        if raw is None or not str(raw).strip():
            raise ValidationError(
                "'affected_account' is required for ACCOUNT tickets."
            )
        account = str(raw).strip()
        if not ACCOUNT_PATTERN.fullmatch(account):
            raise ValidationError(
                "affected_account must match the username pattern "
                "(letters, digits, dot/underscore/dash)."
            )
        return {"affected_account": account}

    def _analyze_and_classify(
        self,
        title: str,
        description: str,
        category_fields: dict[str, Any],
    ) -> str:
        text = f"{title} {description}"
        if _ACCOUNT_LOCKOUT_PATTERN.search(text):
            return "ACCOUNT:LOCKOUT"
        return "ACCOUNT:ACCESS"

    def _default_priority_for(
        self,
        description: str,
        classification: str,
        category_fields: dict[str, Any],
    ) -> str:
        if classification == "ACCOUNT:LOCKOUT":
            return TicketPriority.CRITICAL
        return TicketPriority.HIGH

    def _escalation_targets(
        self, ticket: Ticket, classification: str
    ) -> tuple[str, ...]:
        if isinstance(ticket, AccountTicket) and ticket.is_lockout():
            return ("IDENTITY_ADMIN",)
        return ("ACCOUNT_SUPPORT",)


class HardwareTicketProcessor(TicketProcessor):
    """Template Method ConcreteClass for HARDWARE tickets."""

    category = TicketCategory.HARDWARE

    def _validate_category_fields(
        self, category_fields: dict[str, Any]
    ) -> dict[str, Any]:
        raw_tag = category_fields.get("asset_tag")
        if raw_tag is None or not str(raw_tag).strip():
            raise ValidationError("'asset_tag' is required for HARDWARE tickets.")
        tag = str(raw_tag).strip().upper()
        if not _HARDWARE_TAG_PATTERN.fullmatch(tag):
            raise ValidationError("asset_tag must match ^PC-\\d{4}$ (e.g. PC-1234).")

        raw_location = category_fields.get("location")
        if raw_location is None or not str(raw_location).strip():
            raise ValidationError("'location' is required for HARDWARE tickets.")
        return {"asset_tag": tag, "location": str(raw_location).strip()}

    def _analyze_and_classify(
        self,
        title: str,
        description: str,
        category_fields: dict[str, Any],
    ) -> str:
        text = f"{title} {description} {category_fields['location']}"
        if _HARDWARE_URGENT_WORDS.search(text) or "server" in text.lower():
            return "HARDWARE:CRITICAL_ASSET"
        return "HARDWARE:STANDARD"

    def _default_priority_for(
        self,
        description: str,
        classification: str,
        category_fields: dict[str, Any],
    ) -> str:
        if classification == "HARDWARE:CRITICAL_ASSET":
            return TicketPriority.HIGH
        return TicketPriority.LOW

    def _escalation_targets(
        self, ticket: Ticket, classification: str
    ) -> tuple[str, ...]:
        if isinstance(ticket, HardwareTicket) and ticket.is_warranty_eligible():
            return ("HARDWARE_WARRANTY_DESK",)
        return ("FACILITIES_IT",)


PROCESSOR_REGISTRY: dict[str, type[TicketProcessor]] = {
    TicketCategory.TECHNICAL: TechnicalTicketProcessor,
    TicketCategory.ACCOUNT: AccountTicketProcessor,
    TicketCategory.HARDWARE: HardwareTicketProcessor,
}
