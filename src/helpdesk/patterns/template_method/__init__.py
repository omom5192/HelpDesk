"""Template Method pattern package exports."""

from helpdesk.patterns.template_method.base_processor import (
    TicketProcessingResult,
    TicketProcessor,
)
from helpdesk.patterns.template_method.processors import (
    PROCESSOR_REGISTRY,
    AccountTicketProcessor,
    HardwareTicketProcessor,
    TechnicalTicketProcessor,
)

__all__ = [
    "TicketProcessor",
    "TicketProcessingResult",
    "TechnicalTicketProcessor",
    "AccountTicketProcessor",
    "HardwareTicketProcessor",
    "PROCESSOR_REGISTRY",
]
