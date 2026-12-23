from app.goals.models import IncomeGoal


def test_income_goal_table_has_versioning_and_owner_audit_fields():
    columns = IncomeGoal.__table__.columns

    assert "supersedes_goal_id" in columns
    assert "created_by" in columns
    assert "target_amount" in columns
    assert "currency" in columns
    assert "period" in columns
    assert "effective_from" in columns
    assert "effective_until" in columns
    assert "is_active" in columns


def test_income_goal_table_enforces_valid_target_and_period():
    constraints = {
        constraint.name: str(constraint.sqltext)
        for constraint in IncomeGoal.__table__.constraints
        if getattr(constraint, "sqltext", None) is not None
    }

    assert constraints["ck_income_goals_positive_target_amount"] == (
        "target_amount > 0"
    )
    assert constraints["ck_income_goals_three_letter_currency"] == (
        "length(currency) = 3"
    )
    assert "DAILY" in constraints["ck_income_goals_valid_period"]
    assert "YEARLY" in constraints["ck_income_goals_valid_period"]
    assert "effective_until" in constraints[
        "ck_income_goals_valid_effective_window"
    ]


def test_income_goal_table_indexes_active_period_and_creation_time():
    indexes = {
        index.name for index in IncomeGoal.__table__.indexes
    }

    assert "ix_income_goals_active_period" in indexes
    assert "ix_income_goals_created_at" in indexes
