from decimal import Decimal

from app.risk.manager import (
    AccountRiskState,
    CentralRiskManager,
    RiskPolicy,
    RiskRejection,
)

from tests.test_risk_manager import make_signal


def test_loss_beyond_limit_returns_zero_budget_and_blocks(policy):
    result = CentralRiskManager(policy).assess(
        make_signal(),
        AccountRiskState(daily_loss=Decimal("6000")),
        risk_per_unit=Decimal("25"),
    )

    assert result.eligible_for_human_review is False
    assert result.risk_budget == Decimal("0")
    assert result.position_size_units == Decimal("0E-8")
    assert RiskRejection.DAILY_LOSS_LIMIT in result.rejection_reasons
