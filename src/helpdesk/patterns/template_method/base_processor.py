"""Template Method base class defining the standardized ticket-processing workflow."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any, ClassVar

from helpdesk.models.exceptions import DomainError
from helpdesk.models.ticket import Ticket
from helpdesk.models.validators import (
    validate_description,
    validate_priority,
    validate_title,
)
from helpdesk.patterns.decorator.notification import NotificationService
from helpdesk.services.assignment_service import AssignmentService
from helpdesk.services.ticket_service import TicketService


@dataclass(frozen=True)
class TicketProcessingResult:
    """Outcome metadata captured from a single Template Method run."""

    ticket: Ticket
    classification: str
    determined_priority: str
    escalation_targets: tuple[str, ...]
    steps_executed: tuple[str, ...]


# Template Method: AbstractClass
class TicketProcessor(ABC):
    """Defines the fixed 6-step skeleton for processing incoming tickets.

    Subclasses customize validation of category-specific fields, classification,
    priority rules, and stakeholder notification without altering step order.
    """

    category: ClassVar[str] = ""

    def __init__(
        self,
        ticket_service: TicketService,
        assignment_service: AssignmentService | None = None,
        notification_service: NotificationService | None = None,
    ) -> None:
        self._ticket_service = ticket_service
        self._assignment_service = assignment_service
        self._notification_service = notification_service
        self.last_result: TicketProcessingResult | None = None

    # Template Method: TemplateMethod
    def process(
        self,
        *,
        title: str,
        description: str,
        priority: str | None = None,
        deadline: datetime | None = None,
        staff_id: int | None = None,
        auto_assign: bool = True,
        notify_recipient: str | None = None,
        **category_fields: Any,
    ) -> Ticket:
        """Execute the standardized ticket-processing workflow in fixed order."""
        steps: list[str] = []

        # 1. Validate ticket information
        clean_title, clean_desc, clean_fields = self._validate_ticket_info(
            title, description, category_fields
        )
        steps.append("validate")

        # 2. Analyze and classify the ticket
        classification = self._analyze_and_classify(
            clean_title, clean_desc, clean_fields
        )
        steps.append("classify")

        # 3. Determine priority
        effective_priority = self._determine_priority(
            priority, clean_desc, classification, clean_fields
        )
        steps.append("prioritize")

        # 4. Save the ticket (reuses TicketService + Factory Method + Observer)
        ticket = self._save_ticket(
            title=clean_title,
            description=clean_desc,
            priority=effective_priority,
            deadline=deadline,
            category_fields=clean_fields,
        )
        steps.append("save")

        # 5. Assign the ticket (reuses AssignmentService + Strategy)
        if auto_assign or staff_id is not None:
            ticket = self._assign_ticket(ticket, staff_id)
        steps.append("assign")

        # 6. Notify relevant users / escalation targets
        targets = self._notify_stakeholders(
            ticket, classification, recipient=notify_recipient
        )
        steps.append("notify")

        self.last_result = TicketProcessingResult(
            ticket=ticket,
            classification=classification,
            determined_priority=effective_priority,
            escalation_targets=targets,
            steps_executed=tuple(steps),
        )
        return ticket

    # ---- Step 1: Fixed base validation + customizable category validation ----
    def _validate_ticket_info(
        self,
        title: str,
        description: str,
        category_fields: dict[str, Any],
    ) -> tuple[str, str, dict[str, Any]]:
        clean_title = validate_title(title)
        clean_desc = validate_description(description)
        clean_fields = self._validate_category_fields(dict(category_fields))
        return clean_title, clean_desc, clean_fields

    @abstractmethod
    def _validate_category_fields(
        self, category_fields: dict[str, Any]
    ) -> dict[str, Any]:
        """Validate and normalize category-specific input fields."""

    # ---- Step 2: Customizable classification ----
    @abstractmethod
    def _analyze_and_classify(
        self,
        title: str,
        description: str,
        category_fields: dict[str, Any],
    ) -> str:
        """Analyze ticket content and return a classification label."""

    # ---- Step 3: Customizable priority determination ----
    def _determine_priority(
        self,
        requested_priority: str | None,
        description: str,
        classification: str,
        category_fields: dict[str, Any],
    ) -> str:
        """Use explicit priority when given; otherwise apply subclass policy."""
        if requested_priority is not None and str(requested_priority).strip():
            return validate_priority(requested_priority)
        return self._default_priority_for(
            description, classification, category_fields
        )

    @abstractmethod
    def _default_priority_for(
        self,
        description: str,
        classification: str,
        category_fields: dict[str, Any],
    ) -> str:
        """Compute default priority when the caller did not specify one."""

    # ---- Step 4: Concrete persistence via TicketService ----
    def _save_ticket(
        self,
        *,
        title: str,
        description: str,
        priority: str,
        deadline: datetime | None,
        category_fields: dict[str, Any],
    ) -> Ticket:
        return self._ticket_service.create_ticket(
            title=title,
            description=description,
            category=self.category,
            priority=priority,
            deadline=deadline,
            **category_fields,
        )

    # ---- Step 5: Concrete assignment via AssignmentService ----
    def _assign_ticket(self, ticket: Ticket, staff_id: int | None) -> Ticket:
        if self._assignment_service is None:
            raise DomainError(
                "AssignmentService is required to assign tickets during processing."
            )
        assert ticket.id is not None
        return self._assignment_service.assign(ticket.id, staff_id)

    # ---- Step 6: Hook for stakeholder notifications ----
    def _notify_stakeholders(
        self,
        ticket: Ticket,
        classification: str,
        *,
        recipient: str | None = None,
    ) -> tuple[str, ...]:
        targets = self._escalation_targets(ticket, classification)
        if self._notification_service is not None and (recipient or targets):
            target_recipient = recipient or ", ".join(targets)
            self._notification_service.send(
                target_recipient,
                f"[Workflow:{classification}] Ticket #{ticket.id} ({ticket.priority}) "
                f"assigned to staff #{ticket.assigned_staff_id}",
            )
        return targets

    def _escalation_targets(
        self, ticket: Ticket, classification: str
    ) -> tuple[str, ...]:
        """Hook returning stakeholder/escalation roles for this ticket."""
        return ()
