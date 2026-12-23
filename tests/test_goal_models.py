from sqlalchemy import create_engine

import app.db.models  # noqa: F401
from app.db.base import Base
from app.goals.models import CapitalMovement, GoalEvaluation, IncomeGoal


def test_goal_and_capital_models_are_registered():
    assert "income_goals" in Base.metadata.tables
    assert "capital_movements" in Base.metadata.tables
    assert "goal_evaluations" in Base.metadata.tables


def test_income_goal_stores_growth_rate_and_opening_capital():
    columns = IncomeGoal.__table__.columns

    assert "target_amount" in columns
    assert "opening_capital" in columns
    assert "target_rate" in columns
    assert "supersedes_goal_id" in columns
    assert "created_by" in columns


def test_capital_movements_distinguish_profit_and_principal_withdrawals():
    constraints = {
        str(constraint.sqltext)
        for constraint in CapitalMovement.__table__.constraints
        if getattr(constraint, "sqltext", None) is not None
    }

    assert any("PROFIT_WITHDRAWAL" in item for item in constraints)
    assert any("CAPITAL_WITHDRAWAL" in item for item in constraints)


def test_goal_evaluation_snapshots_actual_profit_and_capital_flows():
    columns = GoalEvaluation.__table__.columns

    assert "realized_pnl" in columns
    assert "deposits" in columns
    assert "profit_withdrawals" in columns
    assert "capital_withdrawals" in columns
    assert "closing_capital" in columns
    assert "target_met" in columns


def test_all_goal_tables_create_on_postgresql_compatible_sqlite():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    assert set(
        ("income_goals", "capital_movements", "goal_evaluations")
    ).issubset(Base.metadata.tables)
    engine.dispose()
