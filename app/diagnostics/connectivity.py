
"""Read-only system connectivity map and AI inspection contract."""

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class ConnectionStatus(StrEnum):
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    CHECKING = "checking"
    DEGRADED = "degraded"
    NOT_CONFIGURED = "not_configured"
    NOT_VERIFIED = "not_verified"


class SystemNode(BaseModel):
    id: str
    label: str
    icon_key: str
    category: str
    status: ConnectionStatus = ConnectionStatus.NOT_VERIFIED
    detail: str | None = None
    last_checked_at: datetime | None = None
    response_time_ms: float | None = None


class SystemConnection(BaseModel):
    id: str
    source: str
    target: str
    status: ConnectionStatus = ConnectionStatus.NOT_VERIFIED
    detail: str | None = None
    last_checked_at: datetime | None = None
    response_time_ms: float | None = None


class ConnectivitySnapshot(BaseModel):
    schema_version: str = "1.0"
    generated_at: datetime = Field(
        default_factory=lambda: datetime.now(UTC)
    )
    overall_status: ConnectionStatus = ConnectionStatus.NOT_VERIFIED
    nodes: list[SystemNode]
    connections: list[SystemConnection]
    inspection_summary: str = (
        "Connectivity has not yet been fully verified."
    )


# Stable IDs and icon keys are part of the future visual and AI contract.
# Icon keys are semantic identifiers; the frontend chooses the artwork.
SYSTEM_NODES = [
    SystemNode(
        id="api",
        label="Argentai API",
        icon_key="argentai",
        category="backend",
    ),
    SystemNode(
        id="database",
        label="Neon Database",
        icon_key="neon",
        category="infrastructure",
    ),
    SystemNode(
        id="market_data",
        label="Market Data",
        icon_key="market-data",
        category="market_intelligence",
    ),
    SystemNode(
        id="twelve_data",
        label="Twelve Data",
        icon_key="twelve-data",
        category="provider",
    ),
    SystemNode(
        id="alpha_vantage",
        label="Alpha Vantage",
        icon_key="alpha-vantage",
        category="provider",
    ),
    SystemNode(
        id="news",
        label="News Sources",
        icon_key="news",
        category="market_intelligence",
    ),
    SystemNode(
        id="knowledge",
        label="Knowledge Library",
        icon_key="knowledge",
        category="intelligence",
    ),
    SystemNode(
        id="intelligence",
        label="Intelligence Processor",
        icon_key="intelligence",
        category="intelligence",
    ),
    SystemNode(
        id="strategies",
        label="Strategy Engines",
        icon_key="strategies",
        category="trading",
    ),
    SystemNode(
        id="risk",
        label="Risk Manager",
        icon_key="risk",
        category="trading",
    ),
    SystemNode(
        id="decision_gate",
        label="Human Approval Gate",
        icon_key="approval",
        category="safety",
    ),
    SystemNode(
        id="chat_inspection",
        label="Chat Inspection AI",
        icon_key="chat-ai",
        category="inspection",
    ),
]

SYSTEM_CONNECTIONS = [
    SystemConnection(
        id="api_database",
        source="api",
        target="database",
    ),
    SystemConnection(
        id="api_market_data",
        source="api",
        target="market_data",
    ),
    SystemConnection(
        id="market_twelve_data",
        source="market_data",
        target="twelve_data",
    ),
    SystemConnection(
        id="market_alpha_vantage",
        source="market_data",
        target="alpha_vantage",
    ),
    SystemConnection(
        id="api_news",
        source="api",
        target="news",
    ),
    SystemConnection(
        id="intelligence_knowledge",
        source="intelligence",
        target="knowledge",
    ),
    SystemConnection(
        id="intelligence_market",
        source="intelligence",
        target="market_data",
    ),
    SystemConnection(
        id="strategies_risk",
        source="strategies",
        target="risk",
    ),
    SystemConnection(
        id="risk_decision_gate",
        source="risk",
        target="decision_gate",
    ),
    SystemConnection(
        id="inspection_monitor",
        source="chat_inspection",
        target="api",
    ),
]


def build_connectivity_snapshot() -> ConnectivitySnapshot:
    """Return the stable, read-only topology for dashboards and AI tools."""

    nodes = [node.model_copy(deep=True) for node in SYSTEM_NODES]
    connections = [
        connection.model_copy(deep=True)
        for connection in SYSTEM_CONNECTIONS
    ]

    return ConnectivitySnapshot(
        nodes=nodes,
        connections=connections,
    )
