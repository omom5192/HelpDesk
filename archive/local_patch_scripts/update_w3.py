from pathlib import Path

# Mevcut çalışma dizinini al
root = Path(".")

# 1) src/helpdesk/cli/menu.py dosyasını güncelle
menu_path = root / "src/helpdesk/cli/menu.py"
menu = menu_path.read_text(encoding="utf-8")

imports_block = """from helpdesk.patterns.adapter import (
    EmailAdapter,
    ExternalEmailClient,
    LegacySMSClient,
    SMSAdapter,
)
from helpdesk.patterns.decorator.notification import NotificationService
from helpdesk.patterns.decorator.notification_decorators import (
    UrgentNotificationDecorator,
)
from helpdesk.patterns.observer.observers import NotificationObserver
from helpdesk.patterns.observer.publisher import TicketEventPublisher
"""

# Gerekli import'ların eklenmesi
anchor_import = (
    "from helpdesk.services.ticket_service import TicketService\n"
)
if "SMSAdapter" not in menu:
  menu = menu.replace(anchor_import, anchor_import + imports_block, 1)

# ConsoleMenu sınıfının __init__ metodunu güncelle
old_init = """    def __init__(
        self,
        service: TicketService,
        assignment_service: AssignmentService | None = None,
    ) -> None:
        self._service = service
        self._assignment = assignment_service"""

new_init = """    def __init__(
        self,
        service: TicketService,
        assignment_service: AssignmentService | None = None,
        publisher: TicketEventPublisher | None = None,
        sms_client: LegacySMSClient | None = None,
        email_client: ExternalEmailClient | None = None,
        sms_adapter: SMSAdapter | None = None,
        email_adapter: EmailAdapter | None = None,
    ) -> None:
        self._service = service
        self._assignment = assignment_service
        self._publisher = publisher
        self._sms_client = sms_client or LegacySMSClient()
        self._email_client = email_client or ExternalEmailClient()
        self._sms_adapter = sms_adapter or SMSAdapter(self._sms_client)
        self._email_adapter = email_adapter or EmailAdapter(self._email_client)
        self._sms_observer: UrgentNotificationDecorator | None = None
        self._email_observer: UrgentNotificationDecorator | None = None
        self._sms_recipient: str | None = None
        self._email_recipient: str | None = None"""

if "_sms_adapter" not in menu:
  menu = menu.replace(old_init, new_init, 1)

# Menüye [9] Notifications seçeneğini ekle
old_menu_print = '"[5] Assign [6] Workloads [7] Transition [0] Exit"'
new_menu_print = (
    '"[5] Assign [6] Workloads [7] Transition [9] Notifications [0] Exit"'
)
if "[9] Notifications" not in menu:
  menu = menu.replace(old_menu_print, new_menu_print, 1)

old_branch = (
    '                elif choice == "7":\n                    self._handle_transition()'
)
new_branch = (
    '                elif choice == "7":\n'
    '                    self._handle_transition()\n'
    '                elif choice == "9":\n'
    '                    self._handle_notifications()'
)
if 'choice == "9"' not in menu:
  menu = menu.replace(old_branch, new_branch, 1)

# Bildirim yönetimi metodlarını ekle
methods_block = """
    def _handle_notifications(self) -> None:
        sms_status = (
            f"ON ({self._sms_recipient})" if self._sms_observer else "OFF"
        )
        email_status = (
            f"ON ({self._email_recipient})" if self._email_observer else "OFF"
        )
        print("Notification channels (Adapter pattern):")
        print(
            f"  SMS   (SMSAdapter -> LegacySMSClient): {sms_status}, "
            f"sent={len(self._sms_client.sent_messages)}"
        )
        print(
            f"  Email (EmailAdapter -> ExternalEmailClient): {email_status}, "
            f"sent={len(self._email_client.sent_emails)}"
        )
        print(
            "[1] Enable SMS  [2] Disable SMS  "
            "[3] Enable Email  [4] Disable Email  "
            "[5] Send test  [6] View sent logs  [0] Back"
        )
        choice = input("Select [0-6]: ").strip()
        if choice == "1":
            self._enable_sms_channel()
        elif choice == "2":
            self._disable_channel("sms")
        elif choice == "3":
            self._enable_email_channel()
        elif choice == "4":
            self._disable_channel("email")
        elif choice == "5":
            self._send_test_notification()
        elif choice == "6":
            self._print_notification_logs()
        elif choice == "0":
            return
        else:
            print("Unknown option.")

    def _enable_sms_channel(self) -> None:
        if self._publisher is None:
            print("Notification publisher is not configured.")
            return
        recipient = (
            input("SMS phone number (empty = +15550100000): ").strip()
            or "+15550100000"
        )
        recipient = self._sms_adapter.resolve_recipient(recipient)
        if self._sms_observer is not None:
            self._publisher.unsubscribe(self._sms_observer)
        self._sms_observer = UrgentNotificationDecorator(
            NotificationObserver(self._sms_adapter, recipient=recipient)
        )
        self._sms_recipient = recipient
        self._publisher.subscribe(self._sms_observer)
        print(f"SMS notifications enabled for {recipient}.")

    def _enable_email_channel(self) -> None:
        if self._publisher is None:
            print("Notification publisher is not configured.")
            return
        recipient = (
            input("Email address (empty = support@helpdesk.local): ").strip()
            or "support@helpdesk.local"
        )
        recipient = self._email_adapter.resolve_recipient(recipient)
        if self._email_observer is not None:
            self._publisher.unsubscribe(self._email_observer)
        self._email_observer = UrgentNotificationDecorator(
            NotificationObserver(self._email_adapter, recipient=recipient)
        )
        self._email_recipient = recipient
        self._publisher.subscribe(self._email_observer)
        print(f"Email notifications enabled for {recipient}.")

    def _disable_channel(self, channel: str) -> None:
        if self._publisher is None:
            print("Notification publisher is not configured.")
            return
        if channel == "sms":
            if self._sms_observer is not None:
                self._publisher.unsubscribe(self._sms_observer)
                self._sms_observer = None
                self._sms_recipient = None
            print("SMS notifications disabled.")
        else:
            if self._email_observer is not None:
                self._publisher.unsubscribe(self._email_observer)
                self._email_observer = None
                self._email_recipient = None
            print("Email notifications disabled.")

    def _send_test_notification(self) -> None:
        channels: dict[str, tuple[str, NotificationService]] = {
            "1": ("SMS", self._sms_adapter),
            "2": ("Email", self._email_adapter),
        }
        selected = input("Channel [1] SMS  [2] Email: ").strip()
        entry = channels.get(selected)
        if entry is None:
            print("Unknown channel.")
            return
        label, adapter = entry
        recipient = input(f"{label} recipient: ").strip()
        message = input("Message: ")
        adapter.send(recipient, message)
        print(f"Dispatched via {label} adapter.")

    def _print_notification_logs(self) -> None:
        print(f"SMS dispatched ({len(self._sms_client.sent_messages)}):")
        for idx, msg in enumerate(self._sms_client.sent_messages, start=1):
            print(
                f"  {idx}. to={msg['to']} sender={msg['sender']} "
                f"body={msg['body']}"
            )
        print(f"Email dispatched ({len(self._email_client.sent_emails)}):")
        for idx, mail in enumerate(self._email_client.sent_emails, start=1):
            print(
                f"  {idx}. [{mail['message_id']}] to={mail['to']} "
                f"subject={mail['subject']}"
            )
"""

if "def _handle_notifications(" not in menu:
  menu = menu.rstrip() + "\n" + methods_block

menu_path.write_text(menu, encoding="utf-8")

# 2) src/helpdesk/main.py dosyasını (build_application) güncelle
main_path = root / "src/helpdesk/main.py"
main_src = main_path.read_text(encoding="utf-8")

main_imports = """from helpdesk.patterns.adapter import (
    EmailAdapter,
    ExternalEmailClient,
    LegacySMSClient,
    SMSAdapter,
)
"""
if "SMSAdapter" not in main_src:
  anchor = (
      "from helpdesk.patterns.observer.publisher import TicketEventPublisher\n"
  )
  main_src = main_src.replace(anchor, anchor + main_imports, 1)

if "sms_adapter=" not in main_src:
  target = "    return ConsoleMenu(services.ticket_service, services.assignment_service)"
  replacement = """    sms_client = LegacySMSClient()
    email_client = ExternalEmailClient()
    sms_adapter = SMSAdapter(sms_client)
    email_adapter = EmailAdapter(email_client)
    return ConsoleMenu(
        services.ticket_service,
        services.assignment_service,
        publisher=services.publisher,
        sms_client=sms_client,
        email_client=email_client,
        sms_adapter=sms_adapter,
        email_adapter=email_adapter,
    )"""
  main_src = main_src.replace(target, replacement, 1)

main_path.write_text(main_src, encoding="utf-8")

# 3) test_cli_command_adapter.py dosyasına entegrasyon testi ekle
test_path = root / "tests/test_cli_command_adapter.py"
test_block = """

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
"""
if test_path.exists():
  existing = test_path.read_text(encoding="utf-8")
  if (
      "test_cli_notifications_enable_adapters_and_dispatch_events"
      not in existing
  ):
    test_path.write_text(existing.rstrip() + test_block, encoding="utf-8")
else:
  test_path.write_text(test_block.lstrip(), encoding="utf-8")

print("Güncelleme tamamlandı: menu.py, main.py ve test_cli_command_adapter.py")