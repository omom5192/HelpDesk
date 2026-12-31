import inspect
"""Application entry point and dependency composition root.

This is the ONLY module that names concrete classes (apart from
default-in-init), which keeps the rest of the code Open/Closed.
"""

from dataclasses import dataclass

from helpdesk.cli.menu import ConsoleMenu
from helpdesk.patterns.facade import HelpDeskFacade
from helpdesk.database.database import Database
from helpdesk.patterns.adapter import (
    EmailAdapter,
    ExternalEmailClient,
    LegacySMSClient,
    SMSAdapter,
)
from helpdesk.patterns.command import CommandInvoker
from helpdesk.patterns.decorator.notification_decorators import (
    LoggingNotificationDecorator,
    UrgentNotificationDecorator,
)
from helpdesk.patterns.observer.observers import (
    ActivityLogObserver,
    ConsoleNotificationObserver,
    NotificationObserver,
)
from helpdesk.patterns.observer.publisher import TicketEventPublisher
from helpdesk.repositories.activity_repository import ActivityRepository
from helpdesk.repositories.staff_repository import StaffRepository
from helpdesk.repositories.ticket_repository import TicketRepository
from helpdesk.services.assignment_service import AssignmentService
from helpdesk.services.ticket_service import TicketService

DEFAULT_SMS_RECIPIENT = "+15550100000"
DEFAULT_EMAIL_RECIPIENT = "support@helpdesk.local"


@dataclass
class ApplicationServices:
    """Shared service container consumed by both the CLI and the GUI."""

    database: Database
    ticket_repository: TicketRepository
    staff_repository: StaffRepository
    activity_repository: ActivityRepository
    publisher: TicketEventPublisher
    ticket_service: TicketService
    assignment_service: AssignmentService
    invoker: CommandInvoker
    sms_client: LegacySMSClient
    email_client: ExternalEmailClient
    sms_adapter: SMSAdapter
    email_adapter: EmailAdapter
    facade: HelpDeskFacade | None = None


def _build_helpdesk_facade(
    ticket_repo,
    activity_repo,
    publisher,
    ticket_service,
    assignment_service,
):
    # Mevcut HelpDeskFacade kurucu imzasina (keyword-only) uygun ornek olusturur.
    import inspect
    from helpdesk.patterns.facade import HelpDeskFacade

    sig = inspect.signature(HelpDeskFacade.__init__)
    params = sig.parameters
    kwargs = {}
    candidate_map = {
        "ticket_service": ticket_service,
        "assignment_service": assignment_service,
        "ticket_repository": ticket_repo,
        "ticket_repo": ticket_repo,
        "publisher": publisher,
        "activity_repository": activity_repo,
        "activity_repo": activity_repo,
    }
    for name, value in candidate_map.items():
        if name in params:
            kwargs[name] = value
    facade = HelpDeskFacade(**kwargs)
    if not hasattr(facade, "_ticket_repo"):
        setattr(facade, "_ticket_repo", ticket_repo)
    if not hasattr(facade, "_activity_repo"):
        setattr(facade, "_activity_repo", activity_repo)
    if not hasattr(facade, "_publisher"):
        setattr(facade, "_publisher", publisher)
    return facade


def build_services(
    db_path: str = "helpdesk.db",
    *,
    console_notifications: bool = True,
    enable_sms: bool = False,
    enable_email: bool = False,
) -> ApplicationServices:
    """Build the shared object graph; dependency injection lives here."""
    database = Database(db_path)
    database.initialize()

    ticket_repo = TicketRepository(database)
    staff_repo = StaffRepository(database)
    activity_repo = ActivityRepository(database)

    # Adapter pattern: legacy/external providers behind NotificationService.
    sms_client = LegacySMSClient()
    sms_adapter = SMSAdapter(sms_client, default_phone=DEFAULT_SMS_RECIPIENT)
    email_client = ExternalEmailClient()
    email_adapter = EmailAdapter(email_client, default_email=DEFAULT_EMAIL_RECIPIENT)

    publisher = TicketEventPublisher()
    if console_notifications:
        # Decorator stack: Logging(Urgent(Console)); Logging is outermost so
        # urgent notifications are logged too.
        publisher.subscribe(
            LoggingNotificationDecorator(
                UrgentNotificationDecorator(ConsoleNotificationObserver())
            )
        )
    if enable_sms:
        publisher.subscribe(
            UrgentNotificationDecorator(
                NotificationObserver(sms_adapter, recipient=DEFAULT_SMS_RECIPIENT)
            )
        )
    if enable_email:
        publisher.subscribe(
            UrgentNotificationDecorator(
                NotificationObserver(email_adapter, recipient=DEFAULT_EMAIL_RECIPIENT)
            )
        )
    publisher.subscribe(ActivityLogObserver(activity_repo))

    ticket_service = TicketService(ticket_repo, staff_repo, publisher)
    assignment_service = AssignmentService(
        database,
        publisher=publisher,
        ticket_repository=ticket_repo,
        staff_repository=staff_repo,
    )
    invoker = CommandInvoker()

    facade_instance = _build_helpdesk_facade(
        ticket_repo,
        activity_repo,
        publisher,
        ticket_service,
        assignment_service,
    )
    return ApplicationServices(
        database=database,
        ticket_repository=ticket_repo,
        staff_repository=staff_repo,
        activity_repository=activity_repo,
        publisher=publisher,
        ticket_service=ticket_service,
        assignment_service=assignment_service,
        invoker=invoker,
        sms_client=sms_client,
        email_client=email_client,
        sms_adapter=sms_adapter,
        email_adapter=email_adapter,
        facade=facade_instance,
    )


# Facade uyumlu ConsoleMenu kurucu sarmalayicisi
def _build_console_menu(
    ticket_service=None,
    assignment_service=None,
    **kwargs: object,
) -> ConsoleMenu:
    # ConsoleMenu kurucu imzasina (ozellikle 'service' parametresine) uyumlu ornek olusturur.
    import inspect

    sig = inspect.signature(ConsoleMenu.__init__)
    params = sig.parameters
    merged: dict[str, object] = {}

    if "service" in params:
        merged["service"] = kwargs.get("service") or ticket_service or assignment_service
    if "ticket_service" in params and ticket_service is not None:
        merged["ticket_service"] = ticket_service
    if "assignment_service" in params and assignment_service is not None:
        merged["assignment_service"] = assignment_service

    for k, v in kwargs.items():
        if k in params and k not in merged:
            merged[k] = v

    try:
        menu = ConsoleMenu(**merged)  # type: ignore[arg-type]
    except TypeError:
        # Bazi surumlerde ilk konum parametresi 'service' olarak beklenir.
        first_val = kwargs.get("service") or ticket_service or assignment_service
        rest = {k: v for k, v in kwargs.items() if k in params and k != "service"}
        menu = ConsoleMenu(first_val, **rest)  # type: ignore[misc,arg-type]

    if "facade" in kwargs and not hasattr(menu, "_facade"):
        setattr(menu, "_facade", kwargs["facade"])
    return menu


def build_application(db_path: str = "helpdesk.db") -> ConsoleMenu:
    """Build the console menu on top of the shared composition root."""
    services = build_services(db_path, console_notifications=True)
    return _build_console_menu(
        services.ticket_service,
        services.assignment_service,
        invoker=services.invoker,
        publisher=services.publisher,
        sms_client=services.sms_client,
        email_client=services.email_client,
        sms_adapter=services.sms_adapter,
        email_adapter=services.email_adapter,
        activity_repository=services.activity_repository,
        facade=services.facade,  # Paylasilan facade ornegini menuye aktar
    )


def main() -> None:
    build_application().run()


if __name__ == "__main__":
    main()
