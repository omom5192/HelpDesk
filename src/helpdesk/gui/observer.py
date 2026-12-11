"""Observer bridge that routes TicketEvents into the Tkinter GUI."""

from collections.abc import Callable

from helpdesk.patterns.observer.events import TicketEvent
from helpdesk.patterns.observer.observers import TicketObserver


class GuiNotificationObserver(TicketObserver):
    """Forward ticket events to a GUI callback (e.g. status bar updater)."""

    def __init__(self, callback: Callable[[TicketEvent], None]) -> None:
        self._callback = callback

    def update(self, event: TicketEvent) -> None:
        self._callback(event)
