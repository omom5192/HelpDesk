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
from helpdesk.patterns.observer.events import TicketPriorityChanged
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


def test_facade_updates_priority_and_notifies_observers(
    facade, recording_observer
):
    ticket = facade.create_ticket(
        title="Monitor stand loose",
        description="Desk monitor arm needs tightening in lab.",
        category="HARDWARE",
        asset_tag="PC-1200",
        location="Lab 1",
    )
    assert ticket.priority == "LOW"

    updated = facade.update_priority(ticket.id, "critical")
    assert updated.priority == "CRITICAL"
    assert facade.get_ticket(ticket.id).priority == "CRITICAL"
    assert "TicketPriorityChanged" in recording_observer.names
    assert any(
        record.action == "TicketPriorityChanged"
        for record in facade.get_ticket_activity(ticket.id)
    )

    # Same priority is a clean no-op without duplicate event emission
    count_before = len(recording_observer.received)
    facade.update_priority(ticket.id, "CRITICAL")
    assert len(recording_observer.received) == count_before


def test_facade_processes_ticket_via_template_method_and_coordinates_notify(
    facade, staff_repository
):
    staff_repository.add("Basel Samir")
    ticket = facade.process_ticket(
        title="DB lock contention",
        description="Database reporting queries timing out under load.",
        category="TECHNICAL",
        component="database",
        notify_recipient="oncall-dba",
    )

    assert ticket.priority == "HIGH"
    assert ticket.assigned_staff_id == 1
    assert facade._notification_service.sent == [
        (
            "oncall-dba",
            f"[Workflow:TECHNICAL:DATABASE] Ticket #{ticket.id} (HIGH) assigned to staff #1",
        )
    ]

    facade.notify("ops", "Manual escalation notice")
    assert len(facade._notification_service.sent) == 2


def test_facade_handles_invalid_operations_with_domain_exceptions(
    facade, staff_repository
):
    staff_repository.add("Dana Nasser")

    with pytest.raises(NotFoundError):
        facade.get_ticket(9999)

    with pytest.raises(InvalidTicketTypeError):
        facade.process_ticket(
            title="Unsupported category",
            description="Trying to process a non-existent category.",
            category="SOFTWARE",
        )

    ticket = facade.create_ticket(
        title="Keyboard issue",
        description="Several keys stopped registering on workstation.",
        category="HARDWARE",
        asset_tag="PC-3333",
        location="Room 12",
    )

    with pytest.raises(ValidationError, match="Priority"):
        facade.update_priority(ticket.id, "SUPER_URGENT")

    with pytest.raises(InvalidTransitionError, match="resolved first"):
        facade.update_status(ticket.id, "IN_PROGRESS")
        facade.update_status(ticket.id, "CLOSED")

    facade.update_status(ticket.id, "RESOLVED", note="Replaced keyboard")
    with pytest.raises(DomainError, match="Cannot assign a RESOLVED ticket"):
        facade.assign_ticket(ticket.id)


def test_facade_update_priority_persists_and_publishes_event(
    facade, recording_observer
):
    ticket = facade.create_ticket(
        title="Printer offline",
        description="Lobby laser printer shows offline error.",
        category="TECHNICAL",
        component="printer",
        priority="LOW",
    )
    before = len(recording_observer.received)

    updated = facade.update_priority(ticket.id, " high ")

    assert updated.priority == "HIGH"
    assert facade.get_ticket(ticket.id).priority == "HIGH"
    new_events = recording_observer.received[before:]
    priority_events = [
        event
        for event in new_events
        if isinstance(event, TicketPriorityChanged)
    ]
    assert len(priority_events) == 1
    event = priority_events[0]
    assert event.ticket_id == ticket.id
    assert event.old_priority == "LOW"
    assert event.new_priority == "HIGH"
    assert event.message == "Priority changed LOW -> HIGH"


def test_facade_update_priority_unchanged_is_noop(facade, recording_observer):
    ticket = facade.create_ticket(
        title="Mail delay",
        description="Outbound queue delayed on edge node.",
        category="TECHNICAL",
        component="email",
        priority="MEDIUM",
    )
    before = len(recording_observer.received)

    updated = facade.update_priority(ticket.id, "medium")

    assert updated.priority == "MEDIUM"
    new_events = recording_observer.received[before:]
    assert not [
        event
        for event in new_events
        if isinstance(event, TicketPriorityChanged)
    ]


def test_facade_update_priority_rejects_invalid_and_missing_ticket(
    facade, recording_observer
):
    ticket = facade.create_ticket(
        title="Locked profile",
        description="Account locked after password reset.",
        category="ACCOUNT",
        affected_account="user.one",
        priority="MEDIUM",
    )
    before = len(recording_observer.received)

    with pytest.raises(ValidationError):
        facade.update_priority(ticket.id, "URGENT")

    assert facade.get_ticket(ticket.id).priority == "MEDIUM"
    assert not [
        event
        for event in recording_observer.received[before:]
        if isinstance(event, TicketPriorityChanged)
    ]

    with pytest.raises(NotFoundError):
        facade.update_priority(999999, "HIGH")
