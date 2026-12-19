"""Adapter deseni W1 sÃƒÂ¶zleÃ…Å¸me ve doÃ„Å¸rulama testleri."""

import pytest

from helpdesk.patterns.adapter.providers import ExternalEmailClient, LegacySMSClient
from helpdesk.patterns.decorator.notification import NotificationService


def test_providers_do_not_implement_target_interface_directly():
    sms_client = LegacySMSClient()
    email_client = ExternalEmailClient()

    assert not isinstance(sms_client, NotificationService)
    assert not isinstance(email_client, NotificationService)
    assert not hasattr(sms_client, "send")
    assert not hasattr(email_client, "send")


def test_legacy_sms_client_default_state_and_sender():
    client = LegacySMSClient()
    assert client.sender_id == "HELPDESK"
    assert client.max_length == 160
    assert client.sent_messages == []


def test_legacy_sms_client_enforces_phone_and_length_rules():
    client = LegacySMSClient(max_length=20)
    receipt = client.dispatch_sms("+15551234", "Ticket #1")
    assert receipt["status"] == "SENT"
    assert receipt["to"] == "+15551234"
    assert receipt["sender"] == "HELPDESK"
    assert receipt["length"] == "9"

    with pytest.raises(ValueError, match="exceeds 20"):
        client.dispatch_sms("+15551234", "X" * 21)


@pytest.mark.parametrize(
    "phone",
    ["", "   ", "abc", "12-34", "+123", "invalid@phone"],
)
def test_legacy_sms_client_rejects_invalid_phone_numbers(phone: str):
    client = LegacySMSClient()
    with pytest.raises(ValueError, match="Invalid phone number"):
        client.dispatch_sms(phone, "Alert body")


@pytest.mark.parametrize("body", ["", "   ", "\n\t"])
def test_legacy_sms_client_rejects_empty_body(body: str):
    client = LegacySMSClient()
    with pytest.raises(ValueError, match="must not be empty"):
        client.dispatch_sms("+905551234567", body)


def test_legacy_sms_client_custom_sender_and_formatting():
    client = LegacySMSClient(sender_id="DEFAULT_GW")
    receipt = client.dispatch_sms(
        "  +90 (555) 123-4567  ",
        "  Incident #99  ",
        sender="NOC-ALERT",
    )
    assert receipt["sender"] == "NOC-ALERT"
    assert client.sent_messages[-1] == {
        "to": "+90 (555) 123-4567",
        "body": "Incident #99",
        "sender": "NOC-ALERT",
    }

    fallback = client.dispatch_sms("+155598765", "Fallback", sender="   ")
    assert fallback["sender"] == "DEFAULT_GW"


def test_legacy_sms_client_accumulates_history():
    client = LegacySMSClient()
    client.dispatch_sms("+15550001", "First")
    client.dispatch_sms("+15550002", "Second")
    assert len(client.sent_messages) == 2
    assert [m["body"] for m in client.sent_messages] == ["First", "Second"]


def test_external_email_client_delivers_and_increments_ids():
    client = ExternalEmailClient(from_address="alerts@helpdesk.local")
    msg_1 = client.deliver_mail("ops@example.com", "Down", "<p>DB down</p>")
    msg_2 = client.deliver_mail(
        "sec@example.com",
        "Alert",
        "<p>Auth spike</p>",
        from_addr="soc@helpdesk.local",
    )

    assert msg_1 == "msg-0001"
    assert msg_2 == "msg-0002"
    assert client.sent_emails[0]["from"] == "alerts@helpdesk.local"
    assert client.sent_emails[1]["from"] == "soc@helpdesk.local"
    assert client.sent_emails[1]["html_body"] == "<p>Auth spike</p>"


@pytest.mark.parametrize(
    "bad_email",
    ["", "plain-text", "user@", "@domain.com", "user@localhost"],
)
def test_external_email_client_rejects_invalid_addresses(bad_email: str):
    client = ExternalEmailClient()
    with pytest.raises(ValueError, match="Invalid email address"):
        client.deliver_mail(bad_email, "Subject", "<p>Body</p>")


@pytest.mark.parametrize("subject", ["", "   "])
def test_external_email_client_rejects_empty_subject(subject: str):
    client = ExternalEmailClient()
    with pytest.raises(ValueError, match="subject must not be empty"):
        client.deliver_mail("user@example.com", subject, "<p>Body</p>")


@pytest.mark.parametrize("html_body", ["", "   "])
def test_external_email_client_rejects_empty_html_body(html_body: str):
    client = ExternalEmailClient()
    with pytest.raises(ValueError, match="html_body must not be empty"):
        client.deliver_mail("user@example.com", "Subject", html_body)


def test_external_email_client_trims_fields_and_fallback_sender():
    client = ExternalEmailClient(from_address="default@helpdesk.local")
    msg_id = client.deliver_mail(
        "  admin@example.com  ",
        "  Status Update  ",
        "  <p>All OK</p>  ",
        from_addr="  ",
    )
    assert msg_id == "msg-0001"
    record = client.sent_emails[0]
    assert record["to"] == "admin@example.com"
    assert record["subject"] == "Status Update"
    assert record["html_body"] == "<p>All OK</p>"
    assert record["from"] == "default@helpdesk.local"
    # --- M2:W2 Adapter ve entegrasyon testleri ---

from datetime import UTC, datetime

from helpdesk.models.exceptions import ValidationError
from helpdesk.patterns.adapter import (
    EmailAdapter,
    ExternalEmailClient,
    LegacySMSClient,
    SMSAdapter,
)
from helpdesk.patterns.decorator.notification import NotificationService
from helpdesk.patterns.decorator.notification_decorators import (
    UrgentNotificationDecorator,
)
from helpdesk.patterns.observer.events import TicketCreated
from helpdesk.patterns.observer.observers import NotificationObserver
from helpdesk.patterns.observer.publisher import TicketEventPublisher
from helpdesk.repositories.staff_repository import StaffRepository
from helpdesk.repositories.ticket_repository import TicketRepository
from helpdesk.services.ticket_service import TicketService


def test_adapters_implement_notification_service_interface():
    # Adaptorlerin hedef NotificationService arayuzunu sagladigini dogrular.
    sms_adapter = SMSAdapter(LegacySMSClient())
    email_adapter = EmailAdapter(ExternalEmailClient())

    assert isinstance(sms_adapter, NotificationService)
    assert isinstance(email_adapter, NotificationService)


def test_adapters_reject_incompatible_clients():
    with pytest.raises(TypeError, match="LegacySMSClient"):
        SMSAdapter(object())  # type: ignore[arg-type]

    with pytest.raises(TypeError, match="ExternalEmailClient"):
        EmailAdapter(object())  # type: ignore[arg-type]


def test_sms_adapter_translates_and_truncates():
    client = LegacySMSClient(sender_id="DEFAULT", max_length=25)
    adapter = SMSAdapter(client, sender="IT-DESK")

    adapter.send("+905551234567", "A" * 40)

    assert len(client.sent_messages) == 1
    assert client.sent_messages[0]["sender"] == "IT-DESK"
    assert len(client.sent_messages[0]["body"]) == 25
    assert client.sent_messages[0]["body"].endswith("...")


def test_sms_adapter_resolves_alias_and_default_phone():
    client = LegacySMSClient()
    adapter = SMSAdapter(
        client,
        default_phone="+15550001111",
        recipient_phones={"dana": "+15559998888"},
    )
    adapter.register_recipient("ops", "+905321112233")

    adapter.send("dana", "Merhaba")
    adapter.send("ops", "Acil")
    adapter.send("console", "Yedek")

    assert [m["to"] for m in client.sent_messages] == [
        "+15559998888",
        "+905321112233",
        "+15550001111",
    ]


def test_email_adapter_translates_subject_and_escapes_html():
    client = ExternalEmailClient(from_address="desk@helpdesk.local")
    adapter = EmailAdapter(client, subject_prefix="[HD]")

    adapter.send(
        "admin@example.com",
        "Talep #42\n<script>alert(1)</script>",
    )

    sent = client.sent_emails[0]
    assert sent["subject"] == "[HD] Talep #42"
    assert sent["html_body"] == "<p>Talep #42<br>&lt;script&gt;alert(1)&lt;/script&gt;</p>"


def test_email_adapter_validates_invalid_inputs():
    adapter = EmailAdapter(ExternalEmailClient())

    with pytest.raises(ValidationError, match="Gecersiz"):
        adapter.send("gecersiz-adres", "Mesaj")

    with pytest.raises(ValidationError, match="bos olamaz"):
        adapter.send("user@example.com", "   ")


def test_adapters_work_with_observer_and_urgent_decorator():
    sms_client = LegacySMSClient()
    email_client = ExternalEmailClient()
    publisher = TicketEventPublisher()

    sms_adapter = SMSAdapter(sms_client, default_phone="+15551112222")
    email_adapter = EmailAdapter(email_client, default_email="support@helpdesk.local")

    urgent_sms = UrgentNotificationDecorator(sms_adapter)

    publisher.subscribe(NotificationObserver(sms_adapter))
    publisher.subscribe(NotificationObserver(email_adapter))

    publisher.publish(
        TicketCreated(
            ticket_id=9,
            occurred_at=datetime.now(UTC),
            title="Sunucu kesintisi",
            category="TECHNICAL",
            priority="CRITICAL",
        )
    )

    assert len(sms_client.sent_messages) == 1
    assert "Sunucu kesintisi" in sms_client.sent_messages[0]["body"]
    assert len(email_client.sent_emails) == 1
    assert "Sunucu kesintisi" in email_client.sent_emails[0]["html_body"]


def test_adapters_receive_ticket_service_events(database):
    sms_client = LegacySMSClient()
    email_client = ExternalEmailClient()
    publisher = TicketEventPublisher()

    publisher.subscribe(
        NotificationObserver(SMSAdapter(sms_client, default_phone="+15557778888"))
    )
    publisher.subscribe(
        NotificationObserver(
            EmailAdapter(email_client, default_email="team@helpdesk.local")
        )
    )

    service = TicketService(
        TicketRepository(database),
        StaffRepository(database),
        publisher,
    )
    ticket = service.create_ticket(
        title="Posta kuyrugu",
        description="Giden posta kuyrugu gecikti.",
        category="TECHNICAL",
        component="email",
    )

    assert f"#{ticket.id}" in sms_client.sent_messages[0]["body"]
    assert f"#{ticket.id}" in email_client.sent_emails[0]["subject"]
