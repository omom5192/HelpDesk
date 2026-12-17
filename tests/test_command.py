"""Command pattern tests (W1: Command ABC and CommandInvoker contract)."""

import pytest

from helpdesk.patterns.command.base_command import Command
from helpdesk.patterns.command.invoker import CommandInvoker


def test_command_interface_is_abstract():
    with pytest.raises(TypeError):
        Command()  # type: ignore[abstract]


def test_invoker_rejects_non_command_objects():
    invoker = CommandInvoker()
    with pytest.raises(TypeError, match="Command"):
        invoker.execute(object())  # type: ignore[arg-type]
