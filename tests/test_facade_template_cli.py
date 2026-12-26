# Facade ve CLI entegrasyon testleri
import pytest
from helpdesk.main import build_application, build_services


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


def test_missing_ticket_raises_on_process(tmp_path) -> None:
    # Var olmayan bilette sessiz gecmek yerine mevcut hata davranisini koru
    db_file = tmp_path / "missing_ticket.db"
    services = build_services(str(db_file))
    with pytest.raises(Exception):
        services.facade.process_ticket(999999)


def test_priority_update_on_missing_ticket_raises(tmp_path) -> None:
    db_file = tmp_path / "missing_priority.db"
    services = build_services(str(db_file))
    with pytest.raises(Exception):
        services.facade.update_priority(999999, "HIGH", actor="cli")


def test_application_menu_initialization(tmp_path) -> None:
    db_file = tmp_path / "menu_check.db"
    menu = build_application(str(db_file))
    assert menu is not None
    assert callable(getattr(menu, "run", None))


def test_services_share_same_publisher(tmp_path) -> None:
    # Facade ile servislerin ayni event hattina bagli kaldigini kontrol et
    db_file = tmp_path / "publisher_check.db"
    services = build_services(str(db_file))
    facade_pub = getattr(services.facade, "_publisher", None)
    if facade_pub is not None:
        assert facade_pub is services.publisher
