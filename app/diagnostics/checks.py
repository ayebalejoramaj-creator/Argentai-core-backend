
"""Read-only runtime checks for the Argentai connectivity monitor."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text

from app.db.session import get_session_factory
from app.diagnostics.connectivity import (
    ConnectionStatus,
    ConnectivitySnapshot,
    build_connectivity_snapshot,
)


def _now() -> datetime:
    return datetime.now(UTC)


def _set_connection(snapshot, connection_id, status, detail, checked_at):
    for connection in snapshot.connections:
        if connection.id == connection_id:
            connection.status = status
            connection.detail = detail
            connection.last_checked_at = checked_at
            return


def _set_node(snapshot, node_id, status, detail, checked_at):
    for node in snapshot.nodes:
        if node.id == node_id:
            node.status = status
            node.detail = detail
            node.last_checked_at = checked_at
            return


def run_runtime_checks(application: Any) -> ConnectivitySnapshot:
    """Check services available in this worker without modifying data."""

    snapshot = build_connectivity_snapshot()
    checked_at = _now()

    _set_node(
        snapshot, "api", ConnectionStatus.CONNECTED,
        "FastAPI is serving this diagnostics request.", checked_at,
    )

    # Read-only database check.
    try:
        with get_session_factory()() as session:
            result = session.execute(text("SELECT 1")).scalar_one()
            if result != 1:
                raise RuntimeError("Unexpected database diagnostic result.")

        _set_node(
            snapshot, "database", ConnectionStatus.CONNECTED,
            "Read-only SELECT 1 succeeded.", checked_at,
        )
        _set_connection(
            snapshot, "api_database", ConnectionStatus.CONNECTED,
            "API successfully queried PostgreSQL.", checked_at,
        )
    except Exception:
        _set_node(
            snapshot, "database", ConnectionStatus.DISCONNECTED,
            "Database check failed. Sensitive error details are withheld.",
            checked_at,
        )
        _set_connection(
            snapshot, "api_database", ConnectionStatus.DISCONNECTED,
            "API could not complete its read-only database check.",
            checked_at,
        )

    ingestion = getattr(application.state, "market_data_ingestion", None)
    providers = (
        ingestion.registry.list_providers()
        if ingestion is not None
        else []
    )

    if ingestion is None:
        market_status = ConnectionStatus.NOT_CONFIGURED
        market_detail = "Market-data service is not initialised."
    else:
        market_status = ConnectionStatus.CONNECTED
        market_detail = "API can access the in-process market-data service."

    _set_node(
        snapshot, "market_data", market_status, market_detail, checked_at,
    )
    _set_connection(
        snapshot, "api_market_data", market_status, market_detail, checked_at,
    )

    provider_nodes = {
        "twelve_data": "twelve_data",
        "alpha_vantage": "alpha_vantage",
    }

    for provider_name, node_id in provider_nodes.items():
        registered = provider_name in providers
        status = (
            ConnectionStatus.NOT_VERIFIED
            if registered
            else ConnectionStatus.NOT_CONFIGURED
        )
        detail = (
            "Adapter registered; external API reachability not yet tested."
            if registered
            else "Adapter not registered; credentials may be absent."
        )
        _set_node(snapshot, node_id, status, detail, checked_at)

        connection_id = f"market_{provider_name}"
        _set_connection(
            snapshot, connection_id, status, detail, checked_at,
        )

    snapshot.generated_at = checked_at
    snapshot.overall_status = ConnectionStatus.NOT_VERIFIED
    snapshot.inspection_summary = (
        "Runtime checks completed. Database and in-process market-data "
        "availability were checked. External provider APIs and remaining "
        "application links still require verification."
    )
    return snapshot
