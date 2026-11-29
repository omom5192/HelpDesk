"""CLI: ticket code parsing and menu input handling."""

from datetime import datetime

import pytest

from helpdesk.cli.menu import ConsoleMenu, _read_menu_choice, parse_ticket_code


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("HD-3", 3),
        (" hd-42 ", 42),
        ("HD-0007", 7),
        ("7", None),
        ("HD-", None),
        ("HD-abc", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_ticket_code(raw, expected):
    assert parse_ticket_code(raw) == expected


def test_read_menu_choice_strips_whitespace(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: "  2  ")
    assert _read_menu_choice() == "2"


def test_read_menu_choice_exits_cleanly_on_eof(monkeypatch):
    def eof(_):
        raise EOFError

    monkeypatch.setattr("builtins.input", eof)
    with pytest.raises(SystemExit) as caught:
        _read_menu_choice()
    assert caught.value.code == 0


def test_menu_exit_choice_stops_the_loop(monkeypatch, capsys):
    choices = iter(["0"])
    monkeypatch.setattr("builtins.input", lambda _: next(choices))
    ConsoleMenu(service=None, assignment_service=None).run()
    assert "Bye." in capsys.readouterr().out


def test_menu_unknown_choice_is_handled(monkeypatch, capsys):
    choices = iter(["x", "0"])
    monkeypatch.setattr("builtins.input", lambda _: next(choices))
    ConsoleMenu(service=None, assignment_service=None).run()
    output = capsys.readouterr().out
    assert "Unknown option." in output


def test_list_shows_deadline_and_dash_for_missing(monkeypatch, capsys, service):
    service.create_ticket(
        title="Has a deadline",
        description="Ticket with a deadline for the list test.",
        category="TECHNICAL",
        component="email",
        deadline=datetime(2030, 12, 6, 12, 0),
    )
    service.create_ticket(
        title="No deadline",
        description="Ticket without a deadline for the list test.",
        category="ACCOUNT",
        affected_account="student",
    )
    choices = iter(["2", "0"])
    monkeypatch.setattr("builtins.input", lambda _: next(choices))

    ConsoleMenu(service, assignment_service=None).run()

    lines = capsys.readouterr().out.splitlines()
    assert any("DEADLINE" in line and "TITLE" in line for line in lines)
    with_deadline = next(line for line in lines if "Has a deadline" in line)
    without_deadline = next(line for line in lines if "No deadline" in line)
    assert "2030-12-06 12:00" in with_deadline
    assert " - " in without_deadline


def _ticket_for_assignment(service):
    return service.create_ticket(
        title="Assignment input test",
        description="A ticket used by the CLI assignment input tests.",
        category="TECHNICAL",
        component="email",
    )


def test_assignment_accepts_the_literal_word_auto(monkeypatch, capsys,
                                                  service, assignment, staff_repository):
    staff_repository.add("Maya Chen")
    ticket = _ticket_for_assignment(service)
    choices = iter(["5", f"HD-{ticket.id:04d}", "AUTO", "0"])
    monkeypatch.setattr("builtins.input", lambda _: next(choices))

    ConsoleMenu(service, assignment).run()

    output = capsys.readouterr().out
    assert f"Assigned HD-{ticket.id:04d} -> staff #1." in output


def test_assignment_rejects_non_numeric_input_without_crashing(monkeypatch, capsys,
                                                               service, assignment,
                                                               staff_repository):
    staff_repository.add("Maya Chen")
    ticket = _ticket_for_assignment(service)
    choices = iter(["5", f"HD-{ticket.id:04d}", "abc", "0"])
    monkeypatch.setattr("builtins.input", lambda _: next(choices))

    ConsoleMenu(service, assignment).run()

    output = capsys.readouterr().out
    assert "Not a staff id: 'abc'" in output
    assert "Bye." in output
