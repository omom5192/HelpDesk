"""Template Method tests: base workflow, processors, validation, and integration."""

import pytest

from helpdesk.models.exceptions import ValidationError
from helpdesk.patterns.decorator.notification import NotificationService
from helpdesk.patterns.template_method import TicketProcessor


class RecordingNotificationChannel(NotificationService):
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def send(self, recipient: str, message: str) -> None:
        self.sent.append((recipient, message))


def test_ticket_processor_is_abstract(service, assignment):
    with pytest.raises(TypeError):
        TicketProcessor(service, assignment)  # type: ignore[abstract]


def test_template_method_executes_all_six_steps_in_exact_order(
    service, assignment, staff_repository
):
    staff = staff_repository.add("Dana Nasser")
    channel = RecordingNotificationChannel()
    call_order: list[str] = []

    class SpyProcessor(TicketProcessor):
        category = "TECHNICAL"

        def _validate_category_fields(self, category_fields):
            call_order.append("validate")
            return {"component": "database"}

        def _analyze_and_classify(self, title, description, category_fields):
            call_order.append("classify")
            return "TECHNICAL:DATABASE"

        def _default_priority_for(self, description, classification, category_fields):
            call_order.append("prioritize")
            return "HIGH"

        def _save_ticket(self, **kwargs):
            call_order.append("save")
            return super()._save_ticket(**kwargs)

        def _assign_ticket(self, ticket, staff_id):
            call_order.append("assign")
            return super()._assign_ticket(ticket, staff_id)

        def _notify_stakeholders(self, ticket, classification, *, recipient=None):
            call_order.append("notify")
            return super()._notify_stakeholders(
                ticket, classification, recipient=recipient
            )

    processor = SpyProcessor(service, assignment, channel)
    ticket = processor.process(
        title="DB deadlock alert",
        description="Reporting queries are deadlocking on primary DB.",
        notify_recipient="oncall-dba",
    )

    assert call_order == ["validate", "classify", "prioritize", "save", "assign", "notify"]
    assert processor.last_result is not None
    assert processor.last_result.steps_executed == tuple(call_order)
    assert ticket.assigned_staff_id == staff.id
    assert ticket.priority == "HIGH"
    assert processor.last_result.classification == "TECHNICAL:DATABASE"
    assert processor.last_result.determined_priority == "HIGH"
    assert processor.last_result.escalation_targets == ()
    assert len(channel.sent) == 1
    assert channel.sent[0][0] == "oncall-dba"
    assert "TECHNICAL:DATABASE" in channel.sent[0][1]


def test_validation_failure_aborts_before_saving_or_notifying(
    service, assignment, staff_repository, recording_observer
):
    staff_repository.add("Dana Nasser")
    channel = RecordingNotificationChannel()

    class InvalidComponentProcessor(TicketProcessor):
        category = "TECHNICAL"

        def _validate_category_fields(self, category_fields):
            raise ValidationError("Component 'quantum' is unknown.")

        def _analyze_and_classify(self, title, description, category_fields):
            return "TECHNICAL:NEVER"

        def _default_priority_for(self, description, classification, category_fields):
            return "HIGH"

    processor = InvalidComponentProcessor(service, assignment, channel)
    with pytest.raises(ValidationError, match="Component"):
        processor.process(
            title="Unknown tech issue",
            description="Trying to submit an unsupported component name.",
            component="quantum",
        )

    assert service.list_tickets() == []
    assert channel.sent == []
    assert recording_observer.received == []
