"""Unit tests for HelpDesk GUI presentation and formatting helpers."""

from datetime import datetime, timezone

import pytest

from helpdesk.gui.formatting import (
    assigned_label,
    filter_tickets,
    format_datetime,
    parse_deadline,
    ticket_row_values,
)
from helpdesk.models.ticket import AccountTicket, HardwareTicket, TechnicalTicket


def test_ticket_row_values_column_order():
    ticket = TechnicalTicket(
        id=12,
        title="Mail server queue stuck",
        description="Outbound SMTP queue has not drained since morning.",
        category="TECHNICAL",
        priority="CRITICAL",
        deadline=datetime(2026, 12, 20, 17, 30, tzinfo=timezone.utc),
        assigned_staff_id=1,
        technical_component="email",
    )

    row = ticket_row_values(ticket, {1: "Dana N."})

    assert row == (
        "HD-0012",
        "OPEN",
        "CRITICAL",
        "TECHNICAL",
        "2026-12-20 17:30",
        "Dana N.",
        "Mail server queue stuck",
    )


def test_format_datetime_formats_timestamp():
    dt = datetime(2026, 11, 2, 9, 5, tzinfo=timezone.utc)
    assert format_datetime(dt) == "2026-11-02 09:05"


def test_format_datetime_empty_deadline_returns_dash():
    assert format_datetime(None) == "-"


def test_parse_deadline_formats_empty_and_invalid():
    assert parse_deadline("") is None
    assert parse_deadline("   ") is None

    full = parse_deadline(" 2026-12-20 17:30 ")
    assert full == datetime(2026, 12, 20, 17, 30, tzinfo=timezone.utc)
    assert full.tzinfo is timezone.utc

    date_only = parse_deadline("2026-12-20")
    assert date_only == datetime(2026, 12, 20, 0, 0, tzinfo=timezone.utc)
    assert date_only.tzinfo is timezone.utc

    with pytest.raises(ValueError):
        parse_deadline("tomorrow")


def test_filter_tickets_by_title():
    t1 = TechnicalTicket(
        id=1,
        title="Mail server queue stuck",
        description="Outbound SMTP queue has not drained.",
        category="TECHNICAL",
        technical_component="email",
    )
    t2 = HardwareTicket(
        id=2,
        title="Projector flickers",
        description="Auditorium projector flickers at full brightness.",
        category="HARDWARE",
        asset_tag="PC-1004",
        location="Auditorium A",
    )

    result = filter_tickets([t1, t2], "PROJECTOR")
    assert result == [t2]


def test_filter_tickets_by_category_specific_details():
    t1 = TechnicalTicket(
        id=1,
        title="Queue issue",
        description="Outbound SMTP queue has not drained.",
        category="TECHNICAL",
        technical_component="email",
    )
    t2 = AccountTicket(
        id=2,
        title="Locked account",
        description="User is locked out after five attempts.",
        category="ACCOUNT",
        affected_account="s2026001",
    )
    t3 = HardwareTicket(
        id=3,
        title="Broken dock",
        description="Docking station does not power on.",
        category="HARDWARE",
        asset_tag="PC-1100",
        location="Lab 3",
    )

    assert filter_tickets([t1, t2, t3], "s2026001") == [t2]
    assert filter_tickets([t1, t2, t3], "PC-1100") == [t3]
    assert filter_tickets([t1, t2, t3], "lab 3") == [t3]


def test_assigned_label_and_unassigned_fallback():
    assigned = TechnicalTicket(
        id=1,
        title="Assigned ticket",
        description="Some valid description text.",
        category="TECHNICAL",
        assigned_staff_id=2,
        technical_component="network",
    )
    unassigned = TechnicalTicket(
        id=2,
        title="Unassigned ticket",
        description="Some valid description text.",
        category="TECHNICAL",
        assigned_staff_id=None,
        technical_component="network",
    )
    unknown = TechnicalTicket(
        id=3,
        title="Unknown staff ticket",
        description="Some valid description text.",
        category="TECHNICAL",
        assigned_staff_id=99,
        technical_component="network",
    )

    staff = {2: "Hadi S."}
    assert assigned_label(assigned, staff) == "Hadi S."
    assert assigned_label(unassigned, staff) == "Unassigned"
    assert assigned_label(unknown, staff) == "Staff #99"
