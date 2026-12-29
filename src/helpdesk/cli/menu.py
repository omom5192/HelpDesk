"""Interactive console menu (create/list/view/order/assign/workloads/transition).

All printing and input live here; the domain and service layers never print.
"""

from datetime import datetime

from helpdesk.models.exceptions import HelpDeskError
from helpdesk.patterns.adapter import (
    EmailAdapter,
    ExternalEmailClient,
    LegacySMSClient,
    SMSAdapter,
)
from helpdesk.patterns.command import (
    AssignTicketCommand,
    CloseTicketCommand,
    CommandInvoker,
    CreateTicketCommand,
    ReopenTicketCommand,
    ResolveTicketCommand,
    StartProgressCommand,
)
from helpdesk.repositories.activity_repository import ActivityRepository
from helpdesk.services.assignment_service import AssignmentService
from helpdesk.services.ticket_service import TicketService
from helpdesk.patterns.decorator.notification import NotificationService
from helpdesk.patterns.decorator.notification_decorators import (
    UrgentNotificationDecorator,
)
from helpdesk.patterns.facade import HelpDeskFacade
from helpdesk.patterns.observer.observers import (
    NotificationObserver,
    TicketObserver,
)
from helpdesk.patterns.observer.publisher import TicketEventPublisher


def parse_ticket_code(raw: str) -> int | None:
    """'HD-3', ' hd-42 ' -> id. Anything else -> None (caller prints a hint)."""
    code = (raw or "").strip().upper()
    if not code.startswith("HD-"):
        return None
    digits = code[3:]
    return int(digits) if digits.isdigit() else None


def _read_menu_choice() -> str:
    """Read a menu choice; EOF/Ctrl-C exits cleanly instead of crashing."""
    try:
        return input("Choose: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\nLeaving HelpDesk.")
        raise SystemExit(0) from None



class _RecipientAdapter(NotificationService):
    # Observer'in gonderdigi "console" hedefini secilen aliciyla degistirir
    def __init__(self, inner: NotificationService, recipient: str) -> None:
        self._inner = inner
        self._recipient = recipient

    def send(self, recipient: str, message: str) -> None:
        target = self._recipient if recipient == "console" else recipient
        self._inner.send(target, message)


class ConsoleMenu:
    def __init__(
        self,
        service: TicketService,
        assignment_service: AssignmentService | None = None,
        *,
        invoker: CommandInvoker | None = None,
        publisher: TicketEventPublisher | None = None,
        sms_client: LegacySMSClient | None = None,
        email_client: ExternalEmailClient | None = None,
        sms_adapter: SMSAdapter | None = None,
        email_adapter: EmailAdapter | None = None,
        activity_repository: ActivityRepository | None = None,
        facade: HelpDeskFacade | None = None,
    ) -> None:
        self._service = service
        self._assignment = assignment_service
        self._invoker = invoker or CommandInvoker()
        self._publisher = publisher or getattr(service, "_events", None)
        self._sms_client = sms_client or LegacySMSClient()
        self._email_client = email_client or ExternalEmailClient()
        self._sms_adapter = sms_adapter or SMSAdapter(
            self._sms_client, default_phone="+15550100000"
        )
        self._email_adapter = email_adapter or EmailAdapter(
            self._email_client, default_email="support@helpdesk.local"
        )
        self._activity = activity_repository
        self._facade = facade
        if (
            self._facade is None
            and service is not None
            and assignment_service is not None
            and getattr(service, "_tickets", None) is not None
            and self._publisher is not None
        ):
            self._facade = HelpDeskFacade(
                ticket_service=service,
                assignment_service=assignment_service,
                ticket_repository=service._tickets,
                publisher=self._publisher,
                activity_repository=activity_repository,
            )
        self._sms_observer: TicketObserver | None = None
        self._sms_recipient: str | None = None
        self._email_observer: TicketObserver | None = None
        self._email_recipient: str | None = None

    def run(self) -> None:
        print("HelpDesk - Ticket Management System")
        while True:
            print(
                "\n[1] Create  [2] List  [3] View  [4] Ordering  "
                "[5] Assign  [6] Workloads  [7] Transition  "
                "[8] History  [9] Notifications  [10] Workflow  "
                "[11] Priority  [0] Exit"
            )
            choice = _read_menu_choice()
            try:
                if choice == "1":
                    self._handle_create()
                elif choice == "2":
                    self._handle_list()
                elif choice == "3":
                    self._handle_view()
                elif choice == "4":
                    self._handle_choose_ordering()
                elif choice == "5":
                    self._handle_assign()
                elif choice == "6":
                    self._handle_workloads()
                elif choice == "7":
                    self._handle_transition()
                elif choice == "8":
                    self._handle_history()
                elif choice == "9":
                    self._handle_notifications()
                elif choice == "10":
                    self._handle_process_workflow()
                elif choice == "11":
                    self._handle_update_priority()
                elif choice == "0":
                    print("Bye.")
                    return
                else:
                    print("Unknown option.")
            except HelpDeskError as exc:
                print(f"Rejected: {exc}")

    def _handle_create(self) -> None:
        title = input("Title: ")
        description = input("Description (min 10 chars): ")
        category = self._ask_choice(
            "Category", {"1": "TECHNICAL", "2": "ACCOUNT", "3": "HARDWARE"}
        )
        priority = self._ask_choice(
            "Priority",
            {"1": "LOW", "2": "MEDIUM", "3": "HIGH", "4": "CRITICAL"},
        )
        deadline = self._ask_optional_date(
            "Deadline (YYYY-MM-DD HH:MM, empty = none): "
        )

        fields: dict = {}
        if category == "TECHNICAL":
            fields["component"] = input("Component (network/email/...): ").strip()
        elif category == "ACCOUNT":
            fields["affected_account"] = input("Affected account: ").strip()
        else:
            fields["asset_tag"] = input("Asset tag (PC-1234): ").strip()
            fields["location"] = input("Location: ").strip()

        ticket = self._invoker.execute(
            CreateTicketCommand(
                self._service,
                title=title,
                description=description,
                category=category,
                priority=priority,
                deadline=deadline,
                **fields,
            )
        )
        print(f"Created ticket HD-{ticket.id:04d} [{ticket.status_code}]")

    def _handle_list(self) -> None:
        tickets = self._service.list_tickets()
        if not tickets:
            print("No tickets yet.")
            return
        print(
            f"{'ID':<10} {'STATUS':<12} {'PRIORITY':<9} {'CATEGORY':<10} "
            f"{'DEADLINE':<16} TITLE"
        )
        for ticket in tickets:
            code = f"HD-{ticket.id:04d}"
            deadline = (
                ticket.deadline.strftime("%Y-%m-%d %H:%M")
                if ticket.deadline is not None
                else "-"
            )
            print(
                f"{code:<10} {ticket.status_code:<12} "
                f"{ticket.priority:<9} {ticket.category:<10} "
                f"{deadline:<16} {ticket.title[:40]}"
            )

    def _handle_view(self) -> None:
        ticket_id = parse_ticket_code(input("Ticket code (HD-0001 or digits): "))
        if ticket_id is None:
            print("Use the HD-<id> form.")
            return
        for key, value in self._service.get_ticket(ticket_id).get_details().items():
            print(f"{key}: {value}")

    def _handle_choose_ordering(self) -> None:
        from helpdesk.patterns.strategy.ordering_strategies import (
            DeadlineOrderingStrategy,
            PriorityOrderingStrategy,
        )

        print("Ordering strategy:")
        print(" 1. Priority (BR-4: CRITICAL > HIGH > MEDIUM > LOW, oldest first)")
        print(" 2. Deadline (BR-5: earliest first, no-deadline last)")
        choice = input("Select [1/2]: ").strip()
        strategies = {
            "1": (PriorityOrderingStrategy(), "priority ordering active"),
            "2": (DeadlineOrderingStrategy(), "deadline ordering active"),
        }
        entry = strategies.get(choice)
        if entry is None:
            print("Unknown option - ordering strategy unchanged.")
            return
        strategy, label = entry
        self._service.set_ordering_strategy(strategy)
        print(f"OK - {label}.")

    def _handle_assign(self) -> None:
        if self._assignment is None:
            print("Assignment is not configured.")
            return
        ticket_id = parse_ticket_code(input("Ticket code (HD-<id>): "))
        if ticket_id is None:
            print("Use the HD-<id> form - nothing changed.")
            return
        ticket = self._service.get_ticket(ticket_id)
        print(f"HD-{ticket.id:04d}: {ticket.title} [{ticket.status_code}]")
        if ticket.status_code not in ("OPEN", "IN_PROGRESS"):
            print("BR-7: only OPEN or IN_PROGRESS tickets can be assigned.")
            return
        print("Staff (id, name, open workload):")
        for staff_id, name, load in self._assignment.candidate_overview():
            print(f"  {staff_id}. {name} ({load})")
        chosen = input(
            "Press Enter (or type AUTO) for fewest-open assignment, or a staff id: "
        ).strip()
        if chosen.upper() == "AUTO":
            staff_choice = None
        elif not chosen:
            staff_choice = None
        else:
            try:
                staff_choice = int(chosen)
            except ValueError:
                print(f"Not a staff id: {chosen!r} - nothing changed.")
                return
        tail = self._invoker.execute(
            AssignTicketCommand(self._assignment, ticket_id, staff_choice)
        )
        print(f"Assigned HD-{ticket.id:04d} -> staff #{tail.assigned_staff_id}.")

    def _handle_workloads(self) -> None:
        if self._assignment is None:
            print("Assignment is not configured.")
            return
        print("Staff workloads (OPEN + IN_PROGRESS - BR-8):")
        for staff_id, name, load in self._assignment.candidate_overview():
            print(f"  {staff_id:>3}. {name:<20} {load:>2} {'#' * min(load, 10)}")

    def _handle_transition(self) -> None:
        ticket_id = parse_ticket_code(input("Ticket code (HD-<id>): "))
        if ticket_id is None:
            print("Use the HD-<id> form.")
            return
        print("Action: [1] start progress  [2] resolve  [3] close  [4] reopen")
        action = input("Select [1/2/3/4]: ").strip()
        command_builders = {
            "1": lambda: StartProgressCommand(self._service, ticket_id),
            "2": lambda: ResolveTicketCommand(
                self._service,
                ticket_id,
                input("Resolution note (min 3 chars): "),
            ),
            "3": lambda: CloseTicketCommand(self._service, ticket_id),
            "4": lambda: ReopenTicketCommand(self._service, ticket_id),
        }
        builder = command_builders.get(action)
        if builder is None:
            print("Unknown action - nothing changed.")
            return
        ticket = self._invoker.execute(builder())
        print(f"Ticket HD-{ticket.id:04d} is now {ticket.status_code}.")

    def _handle_history(self) -> None:
        raw = input(
            "Ticket code (HD-0001, empty = all session actions): "
        ).strip()
        ticket_id: int | None = None
        if raw:
            ticket_id = parse_ticket_code(raw)
            if ticket_id is None:
                print("Use the HD-<id> form.")
                return
            if self._service is not None:
                self._service.get_ticket(ticket_id)

        records = self._invoker.get_history(ticket_id)
        if records:
            print("Command history:")
            for idx, record in enumerate(records, start=1):
                code = (
                    f"HD-{record.ticket_id:04d}"
                    if record.ticket_id is not None
                    else "-"
                )
                stamp = record.executed_at.strftime("%Y-%m-%d %H:%M:%S")
                print(
                    f"  {idx}. [{stamp}] {code} {record.command_name}: "
                    f"{record.description}"
                )
        else:
            label = f"HD-{ticket_id:04d}" if ticket_id is not None else "this session"
            print(f"No command history recorded for {label}.")

        if ticket_id is not None and self._activity is not None:
            persisted = self._activity.list_for(ticket_id)
            if persisted:
                print("Persisted activity log:")
                for item in persisted:
                    stamp = item.created_at.strftime("%Y-%m-%d %H:%M:%S")
                    print(f"  - [{stamp}] {item.action}: {item.description or ''}")

    def _handle_process_workflow(self) -> None:
        if self._facade is None:
            print("Workflow facade is not configured.")
            return
        title = input("Title: ")
        description = input("Description (min 10 chars): ")
        category = self._ask_choice(
            "Category", {"1": "TECHNICAL", "2": "ACCOUNT", "3": "HARDWARE"}
        )
        raw_priority = input(
            "Priority [LOW/MEDIUM/HIGH/CRITICAL] (empty = auto): "
        ).strip()
        deadline = self._ask_optional_date(
            "Deadline (YYYY-MM-DD HH:MM, empty = none): "
        )
        fields = self._ask_category_fields(category)
        raw_staff = input("Staff id (empty = AUTO): ").strip()
        staff_id: int | None = None
        if raw_staff:
            try:
                staff_id = int(raw_staff)
            except ValueError:
                print(f"Not a staff id: {raw_staff!r} - nothing changed.")
                return

        ticket = self._facade.process_ticket(
            title=title,
            description=description,
            category=category,
            priority=raw_priority or None,
            deadline=deadline,
            staff_id=staff_id,
            **fields,
        )
        print(
            f"Processed ticket HD-{ticket.id:04d} "
            f"[{ticket.status_code}/{ticket.priority}] -> staff #{ticket.assigned_staff_id}"
        )

    def _handle_update_priority(self) -> None:
        if self._facade is None:
            print("Facade is not configured.")
            return
        ticket_id = parse_ticket_code(input("Ticket code (HD-<id>): "))
        if ticket_id is None:
            print("Use the HD-<id> form.")
            return
        priority = self._ask_choice(
            "New priority",
            {"1": "LOW", "2": "MEDIUM", "3": "HIGH", "4": "CRITICAL"},
        )
        ticket = self._facade.update_priority(ticket_id, priority)
        print(f"Updated HD-{ticket.id:04d} priority -> {ticket.priority}.")

    @staticmethod
    def _ask_category_fields(category: str) -> dict[str, str]:
        """Ask the mandatory category-specific fields for the workflow handler."""
        fields: dict[str, str] = {}
        if category == "TECHNICAL":
            fields["component"] = input("Component (network/email/...): ").strip()
        elif category == "ACCOUNT":
            fields["affected_account"] = input("Affected account: ").strip()
        else:
            fields["asset_tag"] = input("Asset tag (PC-1234): ").strip()
            fields["location"] = input("Location: ").strip()
        return fields

    @staticmethod
    def _ask_choice(label: str, options: dict[str, str]) -> str:
        menu = ", ".join(f"[{key}] {value}" for key, value in options.items())
        while True:
            chosen = input(f"{label} {menu}: ").strip()
            if chosen in options:
                return options[chosen]
            print("Option not recognized.")

    @staticmethod
    def _ask_optional_date(prompt: str) -> datetime | None:
        raw = input(prompt).strip()
        if not raw:
            return None
        while True:
            try:
                return datetime.fromisoformat(raw)
            except ValueError:
                raw = input(
                    "That is not a date. Retry (YYYY-MM-DD HH:MM) or empty: "
                ).strip()
                if not raw:
                    return None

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
            NotificationObserver(_RecipientAdapter(self._sms_adapter, recipient))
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
            NotificationObserver(_RecipientAdapter(self._email_adapter, recipient))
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
