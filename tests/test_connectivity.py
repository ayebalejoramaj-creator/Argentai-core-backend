
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.diagnostics.checks import run_runtime_checks
from app.diagnostics.connectivity import ConnectionStatus


@pytest.fixture
def application():
    ingestion = SimpleNamespace(
        registry=SimpleNamespace(
            list_providers=lambda: ["twelve_data", "alpha_vantage"],
        ),
    )

    return SimpleNamespace(
        state=SimpleNamespace(
            market_data_ingestion=ingestion,
        ),
    )


def test_runtime_checks_report_database_and_registered_providers(
    monkeypatch,
    application,
):
    session = MagicMock()
    session.execute.return_value.scalar_one.return_value = 1

    session_context = MagicMock()
    session_context.__enter__.return_value = session
    session_context.__exit__.return_value = False

    session_factory = MagicMock(return_value=session_context)

    monkeypatch.setattr(
        "app.diagnostics.checks.get_session_factory",
        lambda: session_factory,
    )

    snapshot = run_runtime_checks(application)

    nodes = {node.id: node for node in snapshot.nodes}
    connections = {
        connection.id: connection
        for connection in snapshot.connections
    }

    assert nodes["api"].status == ConnectionStatus.CONNECTED
    assert nodes["database"].status == ConnectionStatus.CONNECTED
    assert nodes["market_data"].status == ConnectionStatus.CONNECTED

    assert nodes["twelve_data"].status == ConnectionStatus.NOT_VERIFIED
    assert nodes["alpha_vantage"].status == ConnectionStatus.NOT_VERIFIED

    assert connections["api_database"].status == ConnectionStatus.CONNECTED
    assert connections["api_market_data"].status == ConnectionStatus.CONNECTED

    assert snapshot.generated_at is not None
    assert snapshot.overall_status == ConnectionStatus.NOT_VERIFIED

    session.execute.assert_called_once()


def test_runtime_checks_report_database_failure_without_exposing_error(
    monkeypatch,
    application,
):
    session = MagicMock()
    session.execute.side_effect = RuntimeError("private database details")

    session_context = MagicMock()
    session_context.__enter__.return_value = session
    session_context.__exit__.return_value = False

    session_factory = MagicMock(return_value=session_context)

    monkeypatch.setattr(
        "app.diagnostics.checks.get_session_factory",
        lambda: session_factory,
    )

    snapshot = run_runtime_checks(application)

    nodes = {node.id: node for node in snapshot.nodes}
    connections = {
        connection.id: connection
        for connection in snapshot.connections
    }

    assert nodes["database"].status == ConnectionStatus.DISCONNECTED
    assert connections["api_database"].status == ConnectionStatus.DISCONNECTED

    assert "private database details" not in nodes["database"].detail
    assert "private database details" not in connections["api_database"].detail

    assert nodes["market_data"].status == ConnectionStatus.CONNECTED
    session.execute.assert_called_once()


def test_runtime_checks_mark_missing_market_data_service(
    monkeypatch,
):
    session = MagicMock()
    session.execute.return_value.scalar_one.return_value = 1

    session_context = MagicMock()
    session_context.__enter__.return_value = session
    session_context.__exit__.return_value = False

    monkeypatch.setattr(
        "app.diagnostics.checks.get_session_factory",
        lambda: lambda: session_context,
    )

    application = SimpleNamespace(state=SimpleNamespace())

    snapshot = run_runtime_checks(application)

    nodes = {node.id: node for node in snapshot.nodes}

    assert nodes["market_data"].status == ConnectionStatus.NOT_CONFIGURED
    assert nodes["twelve_data"].status == ConnectionStatus.NOT_CONFIGURED
    assert nodes["alpha_vantage"].status == ConnectionStatus.NOT_CONFIGURED
