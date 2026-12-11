"""Presentation-only formatting and filtering helpers for the Tkinter GUI."""

from datetime import datetime, timezone

from helpdesk.models.ticket import Ticket

_DEADLINE_FORMATS = ("%Y-%m-%d %H:%M", "%Y-%m-%d")


def parse_deadline(value: str) -> datetime | None:
    """Parse an optional deadline string into a UTC-aware datetime.

    Accepts ``YYYY-MM-DD HH:MM`` or ``YYYY-MM-DD`` (time defaults to 00:00).
    Empty or whitespace-only input returns ``None``.
    """
    text = (value or "").strip()
    if not text:
        return None

    for fmt in _DEADLINE_FORMATS:
        try:
            parsed = datetime.strptime(text, fmt)
            return parsed.replace(tzinfo=timezone.utc)
        except ValueError:
            continue

    raise ValueError("Deadline must be YYYY-MM-DD HH:MM or YYYY-MM-DD")


def format_datetime(value: datetime | None) -> str:
    """Format a datetime for table/detail display, or '-' when missing."""
    if value is None:
        return "-"
    return value.strftime("%Y-%m-%d %H:%M")


def format_ticket_code(ticket_id: int | None) -> str:
    """Format a numeric ticket id as 'HD-0001'."""
    if ticket_id is None:
        return "-"
    return f"HD-{ticket_id:04d}"


def assigned_label(ticket: Ticket, staff_names: dict[int, str]) -> str:
    """Return a display label for the assigned staff member."""
    staff_id = getattr(ticket, "assigned_staff_id", None)
    if staff_id is None:
        return "Unassigned"
    return staff_names.get(staff_id, f"Staff #{staff_id}")


def category_detail(ticket: Ticket) -> str:
    """Return category-specific detail text using the concrete ticket fields."""
    category = (getattr(ticket, "category", "") or "").strip().upper()
    if category == "TECHNICAL":
        component = (getattr(ticket, "technical_component", None) or "").strip()
        return component or "-"
    if category == "ACCOUNT":
        account = (getattr(ticket, "affected_account", None) or "").strip()
        return account or "-"
    if category == "HARDWARE":
        tag = (getattr(ticket, "asset_tag", None) or "").strip()
        location = (getattr(ticket, "location", None) or "").strip()
        if not tag and not location:
            return "-"
        return f"Asset tag: {tag or '-'}, Location: {location or '-'}"
    return "-"


def ticket_row_values(
    ticket: Ticket, staff_names: dict[int, str]
) -> tuple[str, str, str, str, str, str, str]:
    """Return table columns in exact order:
    (id, status, priority, category, deadline, assigned, title).
    """
    return (
        format_ticket_code(ticket.id),
        ticket.status_code,
        ticket.priority,
        ticket.category,
        format_datetime(ticket.deadline),
        assigned_label(ticket, staff_names),
        ticket.title,
    )


def filter_tickets(
    tickets: list[Ticket],
    query: str,
    staff_names: dict[int, str] | None = None,
) -> list[Ticket]:
    """Case-insensitive search across ID, title, category, status, priority,
    assignee, and category-specific details.
    """
    needle = (query or "").strip().lower()
    if not needle:
        return list(tickets)

    names = staff_names or {}
    matched: list[Ticket] = []
    for ticket in tickets:
        haystack = " ".join(
            [
                str(ticket.id or ""),
                format_ticket_code(ticket.id),
                ticket.title or "",
                ticket.category or "",
                ticket.status_code or "",
                ticket.priority or "",
                assigned_label(ticket, names),
                category_detail(ticket),
            ]
        ).lower()
        if needle in haystack:
            matched.append(ticket)
    return matched
