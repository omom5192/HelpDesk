# Facade ve CLI entegrasyon testleri
import pytest

from helpdesk import main as main_module
from helpdesk.main import build_application, build_services
from helpdesk.models.exceptions import InvalidTicketTypeError, NotFoundError


def test_facade_methods_available(tmp_path) -> None:
    db_file = tmp_path / "facade_check.db"
    services = build_services(str(db_file))
    facade = services.facade
    assert facade is not None
    assert callable(getattr(facade, "process_ticket", None))
    assert callable(getattr(facade, "update_priority", None))
    assert callable(getattr(facade, "get_ticket_activity", None))


def test_ticket_activity_returns_list(tmp_path) -> None:
    db_file = tmp_path / "activity_check.db"
    services = build_services(str(db_file))
    ticket = services.facade.create_ticket(
        title="Activity check",
        description="Verify get_ticket_activity returns stored records.",
        category="TECHNICAL",
        component="email",
    )
    records = services.facade.get_ticket_activity(ticket.id)
    assert isinstance(records, list)
    assert len(records) >= 1


def test_process_ticket_rejects_unknown_category(tmp_path) -> None:
    db_file = tmp_path / "invalid_category.db"
    services = build_services(str(db_file))
    with pytest.raises(InvalidTicketTypeError):
        services.facade.process_ticket(
            title="Unknown category",
            description="Workflow should reject a category with no processor.",
            category="UNKNOWN",
        )


def test_priority_update_on_missing_ticket_raises(tmp_path) -> None:
    db_file = tmp_path / "missing_priority.db"
    services = build_services(str(db_file))
    with pytest.raises(NotFoundError):
        services.facade.update_priority(999999, "HIGH")


def test_application_menu_initialization(tmp_path) -> None:
    db_file = tmp_path / "menu_check.db"
    menu = build_application(str(db_file))
    assert menu is not None
    assert callable(getattr(menu, "run", None))


def test_build_application_reuses_composition_root_facade(tmp_path, monkeypatch) -> None:
    db_file = tmp_path / "menu_facade.db"
    services = build_services(str(db_file))
    monkeypatch.setattr(
        main_module,
        "build_services",
        lambda *args, **kwargs: services,
    )
    menu = main_module.build_application(str(db_file))
    assert menu._facade is services.facade


def test_services_share_same_publisher(tmp_path) -> None:
    db_file = tmp_path / "publisher_check.db"
    services = build_services(str(db_file))
    assert services.facade._publisher is services.publisher
