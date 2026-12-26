"""HelpDeskFacade - HelpDesk alt sistemlerini koordine eden birleşik giriş noktası."""

from datetime import UTC, datetime
from typing import Any

from helpdesk.models.exceptions import InvalidTicketTypeError
from helpdesk.models.ticket import Ticket
from helpdesk.models.validators import validate_priority
from helpdesk.patterns.decorator.notification import (
    ConsoleNotificationService,
    NotificationService,
)
from helpdesk.patterns.observer.events import TicketEvent, TicketPriorityChanged
from helpdesk.patterns.observer.publisher import TicketEventPublisher
from helpdesk.patterns.strategy.assignment_strategies import AssignmentStrategy
from helpdesk.patterns.strategy.ordering_strategies import TicketOrderingStrategy
from helpdesk.patterns.template_method import PROCESSOR_REGISTRY
from helpdesk.repositories.activity_repository import (
    ActivityRecord,
    ActivityRepository,
)
from helpdesk.repositories.ticket_repository import TicketRepository
from helpdesk.services.assignment_service import AssignmentService
from helpdesk.services.ticket_service import TicketService


# Facade: Alt sistem karmaşıklığını tek bir üst düzey arayüz arkasında toplar.
class HelpDeskFacade:
    """Alt sistem koordinasyon karmaşıklığını gizleyen birleşik üst düzey arayüz.

    İş mantığını yinelemeden TicketService, AssignmentService, TicketRepository,
    ActivityRepository, TicketEventPublisher, NotificationService ve Template Method
    tabanlı TicketProcessor sınıflarını koordine eder.
    """

    def __init__(
        self,
        *,
        ticket_service: TicketService,
        assignment_service: AssignmentService,
        ticket_repository: TicketRepository,
        publisher: TicketEventPublisher,
        activity_repository: ActivityRepository | None = None,
        notification_service: NotificationService | None = None,
    ) -> None:
        """Gerekli servis, depo ve olay yayınlayıcı bağımlılıklarını başlatır."""
        self._tickets = ticket_service
        self._assignments = assignment_service
        self._ticket_repo = ticket_repository
        self._publisher = publisher
        self._activity_repo = activity_repository
        self._notification_service: NotificationService = (
            notification_service or ConsoleNotificationService()
        )

    # ---- Talep oluşturma ----------------------------------------------------

    def create_ticket(
        self,
        *,
        title: str,
        description: str,
        category: str,
        priority: str | None = None,
        deadline: datetime | None = None,
        **category_fields: Any,
    ) -> Ticket:
        """TicketService üzerinden yeni bir talep oluşturur (Factory Method + Observer)."""
        return self._tickets.create_ticket(
            title=title,
            description=description,
            category=category,
            priority=priority,
            deadline=deadline,
            **category_fields,
        )

    def process_ticket(
        self,
        *,
        title: str,
        description: str,
        category: str,
        priority: str | None = None,
        deadline: datetime | None = None,
        staff_id: int | None = None,
        auto_assign: bool = True,
        notify_recipient: str | None = None,
        **category_fields: Any,
    ) -> Ticket:
        """Run the full Template Method workflow for the ticket's category."""
        canonical = (category or "").strip().upper()
        processor_cls = PROCESSOR_REGISTRY.get(canonical)
        if processor_cls is None:
            raise InvalidTicketTypeError(
                f"Category must be one of: {', '.join(sorted(PROCESSOR_REGISTRY))}"
            )
        processor = processor_cls(
            self._tickets,
            self._assignments,
            self._notification_service,
        )
        return processor.process(
            title=title,
            description=description,
            priority=priority,
            deadline=deadline,
            staff_id=staff_id,
            auto_assign=auto_assign,
            notify_recipient=notify_recipient,
            **category_fields,
        )

    # ---- Atama ve yaşam döngüsü durumu --------------------------------------

    def assign_ticket(
        self, ticket_id: int, staff_id: int | None = None
    ) -> Ticket:
        """Talebi doğrudan belirli bir personele veya AssignmentStrategy ile atar (BR-7/BR-8)."""
        return self._assignments.assign(ticket_id, staff_id)

    def update_status(
        self, ticket_id: int, action: str, note: str = ""
    ) -> Ticket:
        """TicketService üzerinden State kalıbı yaşam döngüsü geçişini uygular."""
        return self._tickets.transition(ticket_id, action, note=note)

    def update_priority(self, ticket_id: int, priority: str) -> Ticket:
        """Validate and update a ticket's priority, notifying observers."""
        canonical = validate_priority(priority)
        ticket = self._ticket_repo.get(ticket_id)
        old_priority = ticket.priority
        if old_priority == canonical:
            return ticket

        now = datetime.now(UTC)
        ticket.priority = canonical
        ticket.updated_at = now
        self._ticket_repo.save(ticket)
        self._publisher.publish(
            TicketPriorityChanged(
                ticket_id=ticket.id,  # type: ignore[arg-type]
                occurred_at=now,
                old_priority=old_priority,
                new_priority=canonical,
            )
        )
        return ticket

    # ---- Sorgulama ve çalışma zamanı strateji yapılandırması -----------------

    def get_ticket(self, ticket_id: int) -> Ticket:
        """Kimliğe göre ilgili talep nesnesini getirir."""
        return self._tickets.get_ticket(ticket_id)

    def get_ticket_details(self, ticket_id: int) -> dict[str, Any]:
        """Talebin biçimlendirilmiş ayrıntı sözlüğünü döndürür."""
        return self._tickets.get_ticket(ticket_id).get_details()

    def list_tickets(
        self,
        *,
        status: str | None = None,
        priority: str | None = None,
        category: str | None = None,
        staff_id: int | None = None,
    ) -> list[Ticket]:
        """İsteğe bağlı durum, öncelik, kategori ve personel filtreleriyle talepleri listeler."""
        return self._tickets.list_tickets(
            status=status,
            priority=priority,
            category=category,
            staff_id=staff_id,
        )

    def get_staff_workloads(self) -> list[tuple[int, str, int]]:
        """Personel iş yükü özetini (id, ad, açık talep sayısı) döndürür."""
        return self._assignments.candidate_overview()

    def get_ticket_activity(self, ticket_id: int) -> list[ActivityRecord]:
        self._tickets.get_ticket(ticket_id)
        if self._activity_repo is None:
            return []
        return self._activity_repo.list_for(ticket_id)

    def set_ordering_strategy(self, strategy: TicketOrderingStrategy) -> None:
        """Çalışma zamanında talep sıralama stratejisini değiştirir."""
        self._tickets.set_ordering_strategy(strategy)

    def set_assignment_strategy(self, strategy: AssignmentStrategy) -> None:
        """Çalışma zamanında personel atama stratejisini değiştirir."""
        self._assignments.set_assignment_strategy(strategy)

    # ---- Bildirim ve olay koordinasyonu -------------------------------------

    def notify(self, recipient: str, message: str) -> None:
        """Yapılandırılmış bildirim kanalı üzerinden anlık mesaj gönderir."""
        self._notification_service.send(recipient, message)

    def publish_event(self, event: TicketEvent) -> None:
        """Kayıtlı tüm gözlemcilere bir alan olayı yayınlar."""
        self._publisher.publish(event)
