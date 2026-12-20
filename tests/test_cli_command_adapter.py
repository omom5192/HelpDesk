"""CLI and composition-root integration tests."""

from helpdesk.cli.menu import ConsoleMenu
from helpdesk.main import build_services


def test_cli_notifications_enable_adapters_and_dispatch_events(
    monkeypatch, capsys, tmp_path
):
    from helpdesk.main import build_application

    menu = build_application(str(tmp_path / "cli_notify.db"))
    inputs = iter(
        [
            "9", "1", "+15551230000",
            "9", "3", "oncall@helpdesk.local",
            "1", "DB outage", "Primary database server unreachable from app tier.", "1", "4", "", "database",
            "9", "6",
            "9", "2",
            "9", "5", "2", "ops@helpdesk.local", "Manual adapter check",
            "9", "6",
            "0",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))

    menu.run()
    out = capsys.readouterr().out

    assert "SMS notifications enabled for +15551230000." in out
    assert "Email notifications enabled for oncall@helpdesk.local." in out
    assert "SMS dispatched (1):" in out
    assert "to=+15551230000" in out
    assert "[URGENT]" in out
    assert "Email dispatched (1):" in out
    assert "Email dispatched (2):" in out
    assert "to=oncall@helpdesk.local" in out
    assert "to=ops@helpdesk.local" in out
    assert "SMS notifications disabled." in out


def test_cli_executes_commands_and_shows_ticket_history(
    monkeypatch, capsys, tmp_path
):
    services = build_services(
        str(tmp_path / "cli_cmd.db"), console_notifications=False
    )
    services.staff_repository.add("Dana Nasser")

    menu = ConsoleMenu(
        services.ticket_service,
        services.assignment_service,
        invoker=services.invoker,
        publisher=services.publisher,
        sms_client=services.sms_client,
        email_client=services.email_client,
        sms_adapter=services.sms_adapter,
        email_adapter=services.email_adapter,
        activity_repository=services.activity_repository,
    )

    inputs = iter(
        [
            "1", "Router down", "Main router stopped forwarding packets.", "1", "3", "", "network",
            "5", "HD-0001", "AUTO",
            "7", "HD-0001", "1",
            "7", "HD-0001", "2", "Restarted BGP peer",
            "7", "HD-0001", "3",
            "8", "HD-0001",
            "0",
        ]
    )
    monkeypatch.setattr("builtins.input", lambda _: next(inputs))

    menu.run()
    out = capsys.readouterr().out

    assert "Created ticket HD-0001 [OPEN]" in out
    assert "Assigned HD-0001 -> staff #1." in out
    assert "Ticket HD-0001 is now CLOSED." in out
    assert [r.command_name for r in services.invoker.get_history(1)] == [
        "CREATE_TICKET",
        "ASSIGN_TICKET",
        "START_PROGRESS",
        "RESOLVE_TICKET",
        "CLOSE_TICKET",
    ]
