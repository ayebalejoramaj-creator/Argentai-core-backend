from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import app.db.models  # noqa: F401
from app.db.base import Base
from app.journal.models import Trade
from app.risk.ledger import build_account_risk_state
from app.risk.manager import RiskPolicy


def _policy():
    return RiskPolicy(
        account_currency="USD",
        capital=Decimal("10000"),
        risk_per_trade=Decimal("25"),
        daily_loss_limit=Decimal("100"),
        weekly_loss_limit=Decimal("300"),
        max_open_trades=2,
        minimum_reward_risk=Decimal("2"),
    )


def _trade(**overrides):
    values = {
        "instrument": "EUR/USD",
        "market": "FOREX",
        "timeframe": "1h",
        "strategy_name": "Trend Pullback",
        "strategy_version": "1.0",
        "environment": "DEMO",
        "side": "LONG",
        "status": "OPEN",
    }
    values.update(overrides)
    return Trade(**values)


def test_ledger_separates_currency_and_environment_and_counts_open_positions():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    now = datetime(2026, 12, 24, 12, tzinfo=UTC)

    with Session(engine) as session:
        session.add_all(
            [
                _trade(
                    status="OPEN",
                    planned_risk_amount=Decimal("15"),
                    risk_currency="USD",
                ),
                _trade(
                    status="OPEN",
                    planned_risk_amount=Decimal("40"),
                    risk_currency="UGX",
                ),
                _trade(
                    status="CLOSED",
                    realized_pnl=Decimal("-20"),
                    pnl_currency="USD",
                    opened_at=now - timedelta(hours=3),
                    closed_at=now - timedelta(hours=1),
                ),
                _trade(
                    status="CLOSED",
                    realized_pnl=Decimal("-90"),
                    pnl_currency="USD",
                    environment="LIVE",
                    opened_at=now - timedelta(hours=3),
                    closed_at=now - timedelta(hours=1),
                ),
                _trade(
                    status="CLOSED",
                    realized_pnl=Decimal("-50"),
                    pnl_currency="UGX",
                    opened_at=now - timedelta(hours=3),
                    closed_at=now - timedelta(hours=1),
                ),
            ]
        )
        session.commit()

        state, issues = build_account_risk_state(
            session,
            environment="DEMO",
            policy=_policy(),
            now=now,
        )

    engine.dispose()
    assert state.daily_loss == Decimal("20")
    assert state.weekly_loss == Decimal("20")
    assert state.open_trades == 2
    assert state.open_risk_reserved == Decimal("15")
    assert state.ledger_complete is True
    assert issues == ()


def test_ledger_fails_closed_when_open_trade_risk_currency_is_missing():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        session.add(_trade(planned_risk_amount=Decimal("12"), risk_currency=None))
        session.commit()
        state, issues = build_account_risk_state(
            session,
            environment="DEMO",
            policy=_policy(),
            now=datetime(2026, 12, 24, 12, tzinfo=UTC),
        )

    engine.dispose()
    assert state.open_trades == 1
    assert state.ledger_complete is False
    assert any("OPEN_TRADE_MISSING_RISK_CURRENCY_OR_AMOUNT" in issue for issue in issues)


def test_ledger_fails_closed_for_recent_closed_trade_missing_pnl_currency():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    now = datetime(2026, 12, 24, 12, tzinfo=UTC)

    with Session(engine) as session:
        session.add(
            _trade(
                status="CLOSED",
                realized_pnl=Decimal("-12"),
                pnl_currency=None,
                opened_at=now - timedelta(hours=3),
                closed_at=now - timedelta(hours=1),
            )
        )
        session.commit()
        state, issues = build_account_risk_state(
            session,
            environment="DEMO",
            policy=_policy(),
            now=now,
        )

    engine.dispose()
    assert state.ledger_complete is False
    assert any("RECENT_CLOSED_TRADE_MISSING_PNL_CURRENCY_OR_AMOUNT" in issue for issue in issues)
