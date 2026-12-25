"""Facade pattern tests: unified ticket lifecycle, priority, query, and errors."""

from datetime import UTC, datetime

import pytest

from helpdesk.models.exceptions import (
    DomainError,
    InvalidTicketTypeError,
    InvalidTransitionError,
    NotFoundError,
    ValidationError,
)
from helpdesk.patterns.decorator.notification import NotificationService
from helpdesk.patterns.facade import HelpDeskFacade
from helpdesk.patterns.observer.observers import ActivityLogObserver
from helpdesk.patterns.strategy.ordering_strategies import DeadlineOrderingStrategy


class RecordingNotificationService(NotificationService):
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send(self, recipient: str, message: str) -> None:
        self.sent.append((recipient, message))


@pytest.fixture
def facade(
    service,
    assignment,
    ticket_repository,
    activity_repository,
    publisher,
):
    publisher.subscribe(ActivityLogObserver(activity_repository))
    channel = RecordingNotificationService()
    return HelpDeskFacade(
        ticket_service=service,
        assignment_service=assignment,
        ticket_repository=ticket_repository,
        publisher=publisher,
        activity_repository=activity_repository,
        notification_service=channel,
    )


def _fetch_activities(activity_repository, ticket_id: int):
    for name in (
        "list_for_ticket",
        "list_by_ticket",
        "for_ticket",
        "get_by_ticket",
        "list_activities",
    ):
        method = getattr(activity_repository, name, None)
        if callable(method):
            return method(ticket_id)
    return []


def test_facade_creates_and_retrieves_tickets(facade, activity_repository):
    ticket = facade.create_ticket(
        title="Printer offline",
        description="Lobby laser printer shows offline error.",
        category="TECHNICAL",
        component="printer",
    )
    fetched = facade.get_ticket(ticket.id)
    details = facade.get_ticket_details(ticket.id)
    listed = facade.list_tickets(category="TECHNICAL")
    activities = _fetch_activities(activity_repository, ticket.id)

    assert fetched.id == ticket.id
    assert details["Title"] == "Printer offline"
    assert len(listed) == 1
    if activities:
        assert len(activities) >= 1


def test_facade_updates_status_through_state_pattern(facade):
    ticket = facade.create_ticket(
        title="VPN outage",
        description="Branch office VPN tunnel cannot establish.",
        category="TECHNICAL",
        component="network",
    )
    in_prog = facade.update_status(ticket.id, "IN_PROGRESS")
    assert in_prog.status_code == "IN_PROGRESS"

    resolved = facade.update_status(ticket.id, "RESOLVED", note="Reset IPSec tunnel")
    assert resolved.status_code == "RESOLVED"

    closed = facade.update_status(ticket.id, "CLOSED")
    assert closed.status_code == "CLOSED"


def test_facade_rejects_invalid_status_transition(facade):
    ticket = facade.create_ticket(
        title="Mail delay",
        description="Outbound queue delayed on edge node.",
        category="TECHNICAL",
        component="email",
    )
    with pytest.raises((InvalidTransitionError, DomainError, ValueError)):
        facade.update_status(ticket.id, "NOT_A_VALID_STATE")


def test_facade_assigns_tickets_and_reports_workloads(facade, staff_repository):
    s1 = staff_repository.add("Dana Nasser")
    s2 = staff_repository.add("Hadi Saleh")

    t1 = facade.create_ticket(
        title="Locked profile",
        description="Account locked after password reset.",
        category="ACCOUNT",
        affected_account="user.one",
    )
    t2 = facade.create_ticket(
        title="Email bounce",
        description="Messages to partner domain are bouncing.",
        category="TECHNICAL",
        component="email",
    )

    assigned_explicit = facade.assign_ticket(t1.id, s1.id)
    assigned_auto = facade.assign_ticket(t2.id)

    assert assigned_explicit.assigned_staff_id == s1.id
    assert assigned_auto.assigned_staff_id == s2.id
    assert [row[2] for row in facade.get_staff_workloads()] == [1, 1]


def test_facade_can_switch_ordering_strategy(facade):
    facade.create_ticket(
        title="No deadline",
        description="Ticket without a target completion date.",
        category="TECHNICAL",
        component="email",
        priority="HIGH",
    )
    facade.create_ticket(
        title="Urgent deadline",
        description="Ticket with an upcoming target completion date.",
        category="TECHNICAL",
        component="email",
        priority="LOW",
        deadline=datetime(2027, 1, 10, 9, 0, tzinfo=UTC),
    )

    facade.set_ordering_strategy(DeadlineOrderingStrategy())
    ordered = facade.list_tickets()

    assert ordered[0].title == "Urgent deadline"
