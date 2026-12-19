"""Concrete Command implementations delegating to HelpDesk services.

Undo is intentionally omitted: ticket lifecycle rules (BR-1 transition
matrix, BR-2 7-day reopen window, BR-3 resolution note clearing) and
immutable audit/activity records mean naive reversal would violate domain
invariants.
"""

from datetime import datetime
from typing import Any

from helpdesk.models.ticket import Ticket
from helpdesk.patterns.command.base_command import Command
from helpdesk.services.assignment_service import AssignmentService
from helpdesk.services.ticket_service import TicketService


# Command: ConcreteCommand
class CreateTicketCommand(Command):
    """Encapsulate ticket creation parameters and delegate to TicketService."""

    def __init__(
        self,
        service: TicketService,
        *,
        title: str,
        description: str,
        category: str,
        priority: str | None = None,
        deadline: datetime | None = None,
        **category_fields: Any,
    ) -> None:
        self._service = service
        self._title = title
        self._description = description
        self._category = category
        self._priority = priority
        self._deadline = deadline
        self._category_fields = dict(category_fields)
        self._created_ticket_id: int | None = None

    @property
    def name(self) -> str:
        return "CREATE_TICKET"

    @property
    def ticket_id(self) -> int | None:
        return self._created_ticket_id

    @property
    def description(self) -> str:
        cat = (self._category or "").strip().upper() or "UNKNOWN"
        prio = f" [{self._priority.upper()}]" if self._priority else ""
        return f"Create {cat} ticket '{self._title}'{prio}"

    def execute(self) -> Ticket:
        ticket = self._service.create_ticket(
            title=self._title,
            description=self._description,
            category=self._category,
            priority=self._priority,
            deadline=self._deadline,
            **self._category_fields,
        )
        self._created_ticket_id = ticket.id
        return ticket


# Command: ConcreteCommand
class AssignTicketCommand(Command):
    """Encapsulate ticket assignment (explicit staff or AUTO strategy)."""

    def __init__(
        self,
        assignment_service: AssignmentService,
        ticket_id: int,
        staff_id: int | None = None,
    ) -> None:
        self._assignment_service = assignment_service
        self._ticket_id = ticket_id
        self._staff_id = staff_id
        self._assigned_staff_id: int | None = staff_id

    @property
    def name(self) -> str:
        return "ASSIGN_TICKET"

    @property
    def ticket_id(self) -> int:
        return self._ticket_id

    @property
    def description(self) -> str:
        if self._assigned_staff_id is not None:
            mode = "AUTO -> " if self._staff_id is None else ""
            return (
                f"Assign ticket #{self._ticket_id} to "
                f"{mode}staff #{self._assigned_staff_id}"
            )
        return f"Assign ticket #{self._ticket_id} (AUTO)"

    def execute(self) -> Ticket:
        ticket = self._assignment_service.assign(self._ticket_id, self._staff_id)
        self._assigned_staff_id = ticket.assigned_staff_id
        return ticket


# Command: ConcreteCommand
class StartProgressCommand(Command):
    """Move a ticket into IN_PROGRESS via TicketService."""

    def __init__(self, service: TicketService, ticket_id: int) -> None:
        self._service = service
        self._ticket_id = ticket_id

    @property
    def name(self) -> str:
        return "START_PROGRESS"

    @property
    def ticket_id(self) -> int:
        return self._ticket_id

    @property
    def description(self) -> str:
        return f"Start progress on ticket #{self._ticket_id}"

    def execute(self) -> Ticket:
        return self._service.transition(self._ticket_id, "IN_PROGRESS")


# Command: ConcreteCommand
class ResolveTicketCommand(Command):
    """Resolve a ticket with a required resolution note via TicketService."""

    def __init__(self, service: TicketService, ticket_id: int, note: str) -> None:
        self._service = service
        self._ticket_id = ticket_id
        self._note = note

    @property
    def name(self) -> str:
        return "RESOLVE_TICKET"

    @property
    def ticket_id(self) -> int:
        return self._ticket_id

    @property
    def description(self) -> str:
        return f"Resolve ticket #{self._ticket_id} (note: {self._note})"

    def execute(self) -> Ticket:
        return self._service.transition(
            self._ticket_id, "RESOLVED", note=self._note
        )


# Command: ConcreteCommand
class CloseTicketCommand(Command):
    """Close a ticket via TicketService."""

    def __init__(
        self, service: TicketService, ticket_id: int, note: str = ""
    ) -> None:
        self._service = service
        self._ticket_id = ticket_id
        self._note = note

    @property
    def name(self) -> str:
        return "CLOSE_TICKET"

    @property
    def ticket_id(self) -> int:
        return self._ticket_id

    @property
    def description(self) -> str:
        suffix = f" (note: {self._note})" if self._note else ""
        return f"Close ticket #{self._ticket_id}{suffix}"

    def execute(self) -> Ticket:
        return self._service.transition(
            self._ticket_id, "CLOSED", note=self._note
        )


# Command: ConcreteCommand
class ReopenTicketCommand(Command):
    """Reopen a resolved or recently closed ticket via TicketService."""

    def __init__(self, service: TicketService, ticket_id: int) -> None:
        self._service = service
        self._ticket_id = ticket_id

    @property
    def name(self) -> str:
        return "REOPEN_TICKET"

    @property
    def ticket_id(self) -> int:
        return self._ticket_id

    @property
    def description(self) -> str:
        return f"Reopen ticket #{self._ticket_id}"

    def execute(self) -> Ticket:
        return self._service.transition(self._ticket_id, "REOPEN")
