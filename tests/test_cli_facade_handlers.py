"""CLI handler tests for option [10] Workflow and option [11] Priority."""

import pytest

from helpdesk.cli.menu import ConsoleMenu
from helpdesk.patterns.observer.events import TicketPriorityChanged


@pytest.mark.parametrize(
    ("category", "answers", "expected"),
    [
        ("TECHNICAL", [" email "], {"component": "email"}),
        ("ACCOUNT", [" user.one "], {"affected_account": "user.one"}),
        (
            "HARDWARE",
            [" pc-1234 ", " Lab 2 "],
            {"asset_tag": "pc-1234", "location": "Lab 2"},
        ),
    ],
)
def test_ask_category_fields(monkeypatch, category, answers, expected):
    iterator = iter(answers)
    monkeypatch.setattr("builtins.input", lambda _: next(iterator))
    assert ConsoleMenu._ask_category_fields(category) == expected


def test_workflow_handler_creates_ticket_through_facade(
    monkeypatch,
    capsys,
    service,
    assignment,
    staff_repository,
    activity_repository,
):
    staff = staff_repository.add("Dana Nasser")
    menu = ConsoleMenu(
        service,
        assignment,
        activity_repository=activity_repository,
    )
    choices = iter(
        [
            "10",                                    # menu: Workflow
            "Printer offline",
            "Printer stopped responding after update",
            "1",                                     # category: TECHNICAL
            "",                                      # priority: auto
            "",                                      # deadline: none
            "printer",                               # component
            "",                                      # staff: AUTO
            "0",                                     # exit
        ]
    )
    monkeypatch.setattr("builtins.input", lambda _: next(choices))

    menu.run()

    tickets = service.list_tickets()
    assert len(tickets) == 1
    ticket = tickets[0]
    assert ticket.status_code == "OPEN"
    assert ticket.priority == "MEDIUM"
    assert ticket.assigned_staff_id == staff.id
    output = capsys.readouterr().out
    assert "Processed ticket HD-0001 [OPEN/MEDIUM] -> staff #1" in output


def test_priority_handler_updates_ticket_and_publishes_event(
    monkeypatch,
    capsys,
    service,
    assignment,
    activity_repository,
    recording_observer,
):
    ticket = service.create_ticket(
        title="VPN outage",
        description="Branch office VPN tunnel cannot establish.",
        category="TECHNICAL",
        component="network",
    )
    menu = ConsoleMenu(
        service,
        assignment,
        activity_repository=activity_repository,
    )
    choices = iter(["11", "HD-0001", "4", "0"])  # [11], ticket, 4=CRITICAL, exit
    monkeypatch.setattr("builtins.input", lambda _: next(choices))

    menu.run()

    updated = service.get_ticket(ticket.id)
    assert updated.priority == "CRITICAL"
    output = capsys.readouterr().out
    assert "Updated HD-0001 priority -> CRITICAL." in output
    events = [
        event
        for event in recording_observer.received
        if isinstance(event, TicketPriorityChanged)
    ]
    assert len(events) == 1
    assert events[0].ticket_id == ticket.id
    assert events[0].old_priority == "MEDIUM"
    assert events[0].new_priority == "CRITICAL"
