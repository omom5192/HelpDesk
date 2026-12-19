"""Command pattern tests: Command interface, concrete commands, and CommandInvoker."""

import pytest

from helpdesk.models.exceptions import DomainError, InvalidTransitionError, ValidationError
from helpdesk.patterns.command import (
    AssignTicketCommand,
    CloseTicketCommand,
    Command,
    CommandInvoker,
    CreateTicketCommand,
    ReopenTicketCommand,
    ResolveTicketCommand,
    StartProgressCommand,
)


def test_command_interface_is_abstract():
    with pytest.raises(TypeError):
        Command()  # type: ignore[abstract]


def test_invoker_rejects_non_command_objects():
    invoker = CommandInvoker()
    with pytest.raises(TypeError, match="Command"):
        invoker.execute(object())  # type: ignore[arg-type]


def test_create_ticket_command_creates_and_records_history(service):
    invoker = CommandInvoker()
    cmd = CreateTicketCommand(
        service,
        title="VPN disconnects",
        description="Corporate VPN drops every 15 minutes on Wi-Fi.",
        category="TECHNICAL",
        priority="HIGH",
        component="network",
    )

    ticket = invoker.execute(cmd)

    assert ticket.id is not None
    assert ticket.status_code == "OPEN"
    history = invoker.get_history(ticket.id)
    assert len(history) == 1
    assert history[0].command_name == "CREATE_TICKET"
    assert history[0].ticket_id == ticket.id
    assert "VPN disconnects" in history[0].description
    assert history[0].command is cmd


def test_assign_ticket_command_explicit_and_auto(service, assignment, staff_repository):
    s1 = staff_repository.add("Dana Nasser")
    s2 = staff_repository.add("Hadi Saleh")
    invoker = CommandInvoker()

    t1 = invoker.execute(
        CreateTicketCommand(
            service,
            title="Email bounce",
            description="Outbound emails bounce with 550 error.",
            category="TECHNICAL",
            component="email",
        )
    )
    t2 = invoker.execute(
        CreateTicketCommand(
            service,
            title="Locked account",
            description="Account locked out after password change.",
            category="ACCOUNT",
            affected_account="student.one",
        )
    )

    assigned_1 = invoker.execute(AssignTicketCommand(assignment, t1.id, s1.id))
    assert assigned_1.assigned_staff_id == s1.id

    assigned_2 = invoker.execute(AssignTicketCommand(assignment, t2.id))
    assert assigned_2.assigned_staff_id == s2.id

    h1 = invoker.get_history(t1.id)
    h2 = invoker.get_history(t2.id)
    assert [r.command_name for r in h1] == ["CREATE_TICKET", "ASSIGN_TICKET"]
    assert [r.command_name for r in h2] == ["CREATE_TICKET", "ASSIGN_TICKET"]
    assert f"staff #{s2.id}" in h2[1].description


def test_lifecycle_commands_start_resolve_close_reopen(service):
    invoker = CommandInvoker()
    ticket = invoker.execute(
        CreateTicketCommand(
            service,
            title="Projector bulb dim",
            description="Room 204 projector barely visible.",
            category="HARDWARE",
            asset_tag="PC-2040",
            location="Room 204",
        )
    )

    in_prog = invoker.execute(StartProgressCommand(service, ticket.id))
    assert in_prog.status_code == "IN_PROGRESS"

    resolved = invoker.execute(
        ResolveTicketCommand(service, ticket.id, "Replaced projector lamp")
    )
    assert resolved.status_code == "RESOLVED"
    assert resolved.resolution_note == "Replaced projector lamp"

    closed = invoker.execute(CloseTicketCommand(service, ticket.id))
    assert closed.status_code == "CLOSED"

    reopened = invoker.execute(ReopenTicketCommand(service, ticket.id))
    assert reopened.status_code == "IN_PROGRESS"

    history = invoker.get_history(ticket.id)
    assert [r.command_name for r in history] == [
        "CREATE_TICKET",
        "START_PROGRESS",
        "RESOLVE_TICKET",
        "CLOSE_TICKET",
        "REOPEN_TICKET",
    ]


def test_failed_commands_are_not_recorded_in_history(service, assignment, staff_repository):
    staff_repository.add("Dana Nasser")
    invoker = CommandInvoker()
    ticket = invoker.execute(
        CreateTicketCommand(
            service,
            title="Printer jam",
            description="Paper jam in third floor printer.",
            category="TECHNICAL",
            component="printer",
        )
    )
    invoker.execute(StartProgressCommand(service, ticket.id))

    with pytest.raises(ValidationError):
        invoker.execute(ResolveTicketCommand(service, ticket.id, ""))

    with pytest.raises(InvalidTransitionError):
        invoker.execute(CloseTicketCommand(service, ticket.id))

    invoker.execute(ResolveTicketCommand(service, ticket.id, "Cleared roller"))
    with pytest.raises(DomainError, match="Cannot assign a RESOLVED ticket"):
        invoker.execute(AssignTicketCommand(assignment, ticket.id))

    assert [r.command_name for r in invoker.get_history(ticket.id)] == [
        "CREATE_TICKET",
        "START_PROGRESS",
        "RESOLVE_TICKET",
    ]


def test_invoker_history_filtering_defensive_copy_and_clear(service):
    invoker = CommandInvoker()
    t1 = invoker.execute(
        CreateTicketCommand(
            service,
            title="First ticket",
            description="First ticket description for filtering.",
            category="ACCOUNT",
            affected_account="user.one",
        )
    )
    t2 = invoker.execute(
        CreateTicketCommand(
            service,
            title="Second ticket",
            description="Second ticket description for filtering.",
            category="ACCOUNT",
            affected_account="user.two",
        )
    )

    all_records = invoker.get_history()
    assert len(all_records) == 2
    all_records.clear()
    assert len(invoker.get_history()) == 2
    assert len(invoker.get_history(t1.id)) == 1
    assert len(invoker.get_history(t2.id)) == 1

    invoker.clear_history()
    assert invoker.get_history() == []
