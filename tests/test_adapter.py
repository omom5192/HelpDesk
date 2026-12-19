"""Adapter deseni W1 sözleşme ve doğrulama testleri."""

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
    