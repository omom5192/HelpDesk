"""Command interface for encapsulating ticket operations."""

from abc import ABC, abstractmethod
from typing import Any


# Command: Command
class Command(ABC):
    """Abstract Command declaring the execution contract for ticket actions."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Short uppercase action identifier recorded in command history."""

    @property
    @abstractmethod
    def description(self) -> str:
        """Human-readable summary of the encapsulated operation."""

    @property
    def ticket_id(self) -> int | None:
        """Target ticket ID when known before or after execution."""
        return None

    @abstractmethod
    def execute(self) -> Any:
        """Delegate the encapsulated operation to the appropriate receiver."""
