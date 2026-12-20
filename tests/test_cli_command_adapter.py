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
