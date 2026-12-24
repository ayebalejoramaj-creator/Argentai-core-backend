from decimal import Decimal
from types import SimpleNamespace

from app.journal.performance import aggregate_trade_performance


def _trade(
    *,
    environment="DEMO",
    strategy_name="intraday",
    strategy_version="1.0",
    realized_pnl="10",
    pnl_currency="USD",
    result_r="2",
    status="CLOSED",
):
    return SimpleNamespace(
        environment=environment,
        strategy_name=strategy_name,
        strategy_version=strategy_version,
        realized_pnl=(
            Decimal(realized_pnl) if realized_pnl is not None else None
        ),
        pnl_currency=pnl_currency,
        result_r=Decimal(result_r) if result_r is not None else None,
        status=status,
    )


def test_performance_keeps_currencies_and_environments_separate():
    result = aggregate_trade_performance(
        [
            _trade(realized_pnl="10", pnl_currency="USD"),
            _trade(realized_pnl="-4", pnl_currency="USD", result_r="-1"),
            _trade(realized_pnl="20", pnl_currency="UGX"),
            _trade(realized_pnl="100", pnl_currency="USD", environment="LIVE"),
        ]
    )

    summaries = {
        (item["environment"], item["currency"]): item
        for item in result["summaries"]
    }

    demo_usd = summaries[("DEMO", "USD")]
    assert demo_usd["closed_trades"] == 2
    assert demo_usd["net_realized_pnl"] == Decimal("6")
    assert demo_usd["winners"] == 1
    assert demo_usd["losers"] == 1
    assert demo_usd["win_rate"] == Decimal("50")
    assert demo_usd["profit_factor"] == Decimal("2.5")

    assert summaries[("DEMO", "UGX")]["net_realized_pnl"] == Decimal("20")
    assert summaries[("LIVE", "USD")]["net_realized_pnl"] == Decimal("100")
    assert result["currency_conversion"] == "NOT_PERFORMED"


def test_performance_reports_incomplete_records_without_counting_as_losses():
    result = aggregate_trade_performance(
        [
            _trade(realized_pnl="5", pnl_currency="USD"),
            _trade(realized_pnl=None, pnl_currency="USD"),
            _trade(realized_pnl="-3", pnl_currency=None),
            _trade(realized_pnl=None, pnl_currency=None),
            _trade(realized_pnl="-99", pnl_currency="USD", status="OPEN"),
        ]
    )

    summary = result["summaries"][0]
    quality = result["data_quality"][0]

    assert summary["closed_trades"] == 1
    assert summary["winners"] == 1
    assert summary["losers"] == 0
    assert summary["net_realized_pnl"] == Decimal("5")
    assert summary["profit_factor"] is None
    assert summary["profit_factor_status"] == "NO_LOSING_TRADES"

    assert quality["closed_trades"] == 4
    assert quality["included_trades"] == 1
    assert quality["excluded_missing_pnl"] == 1
    assert quality["excluded_missing_currency"] == 1
    assert quality["excluded_missing_both"] == 1


def test_average_r_uses_only_available_r_values():
    result = aggregate_trade_performance(
        [
            _trade(realized_pnl="8", result_r="2"),
            _trade(realized_pnl="-2", result_r=None),
            _trade(realized_pnl="0", result_r="0"),
        ]
    )

    summary = result["summaries"][0]
    assert summary["average_r"] == Decimal("1")
    assert summary["average_r_sample_size"] == 2
    assert summary["breakeven"] == 1


def test_performance_groups_by_strategy_name_and_version():
    result = aggregate_trade_performance(
        [
            _trade(strategy_name="intraday", strategy_version="1.0"),
            _trade(strategy_name="intraday", strategy_version="2.0"),
            _trade(strategy_name="swing", strategy_version="1.0"),
        ]
    )

    assert len(result["summaries"]) == 3
    assert {
        (item["strategy_name"], item["strategy_version"])
        for item in result["summaries"]
    } == {
        ("intraday", "1.0"),
        ("intraday", "2.0"),
        ("swing", "1.0"),
    }
