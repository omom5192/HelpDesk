"""CommandInvoker - executes Command objects and records ticket action history."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from helpdesk.patterns.command.base_command import Command


@dataclass(frozen=True)
class CommandRecord:
    """Immutable entry representing one successfully executed command."""

    command_name: str
    ticket_id: int | None
    description: str
    executed_at: datetime
    command: Command


# Command: Invoker
class CommandInvoker:
    """Executes commands without knowing concrete receivers or parameters."""

    def __init__(self) -> None:
        self._history: list[CommandRecord] = []

    def execute(self, command: Command) -> Any:
        """Execute a command and append a history record on success."""
        if not isinstance(command, Command):
            raise TypeError("command must implement Command")

        result = command.execute()
        resolved_ticket_id = (
            command.ticket_id
            if command.ticket_id is not None
            else getattr(result, "id", None)
        )
        self._history.append(
            CommandRecord(
                command_name=command.name,
                ticket_id=resolved_ticket_id,
                description=command.description,
                executed_at=datetime.now(UTC),
                command=command,
            )
        )
        return result

    def get_history(self, ticket_id: int | None = None) -> list[CommandRecord]:
        """Return executed command records, optionally filtered by ticket ID."""
        if ticket_id is None:
            return list(self._history)
        return [
            record for record in self._history if record.ticket_id == ticket_id
        ]

    def clear_history(self) -> None:
        """Clear recorded session command history."""
        self._history.clear()
