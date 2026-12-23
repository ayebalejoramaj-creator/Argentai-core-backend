"""Currency- and environment-aware journal performance calculations."""

from collections.abc import Iterable
from collections import defaultdict
from decimal import Decimal

from app.journal.models import Trade


ZERO = Decimal("0")


def aggregate_trade_performance(trades: Iterable[Trade]) -> dict:
    """Summarize eligible closed trades without mixing currencies or environments.

    Trades missing realized P&L or its currency are excluded from profitability
    metrics and reported separately as data-quality issues.
    """

    metrics = defaultdict(
        lambda: {
            "closed_trades": 0,
            "winners": 0,
            "losers": 0,
            "breakeven": 0,
            "net_realized_pnl": ZERO,
            "gross_profit": ZERO,
            "gross_loss": ZERO,
            "result_r_total": ZERO,
            "result_r_count": 0,
        }
    )
    quality = defaultdict(
        lambda: {
            "closed_trades": 0,
            "included_trades": 0,
            "excluded_missing_pnl": 0,
            "excluded_missing_currency": 0,
            "excluded_missing_both": 0,
        }
    )

    for trade in trades:
        if trade.status != "CLOSED":
            continue

        quality_key = (
            trade.environment,
            trade.strategy_name,
            trade.strategy_version,
        )
        quality_item = quality[quality_key]
        quality_item["closed_trades"] += 1

        if trade.realized_pnl is None and not trade.pnl_currency:
            quality_item["excluded_missing_both"] += 1
            continue
        if trade.realized_pnl is None:
            quality_item["excluded_missing_pnl"] += 1
            continue
        if not trade.pnl_currency:
            quality_item["excluded_missing_currency"] += 1
            continue

        currency = trade.pnl_currency.upper()
        metric_key = (
            trade.environment,
            currency,
            trade.strategy_name,
            trade.strategy_version,
        )
        item = metrics[metric_key]
        pnl = Decimal(trade.realized_pnl)

        quality_item["included_trades"] += 1
        item["closed_trades"] += 1
        item["net_realized_pnl"] += pnl

        if pnl > ZERO:
            item["winners"] += 1
            item["gross_profit"] += pnl
        elif pnl < ZERO:
            item["losers"] += 1
            item["gross_loss"] += abs(pnl)
        else:
            item["breakeven"] += 1

        if trade.result_r is not None:
            item["result_r_total"] += Decimal(trade.result_r)
            item["result_r_count"] += 1

    summaries = []
    for key in sorted(metrics):
        environment, currency, strategy_name, strategy_version = key
        item = metrics[key]
        closed_trades = item["closed_trades"]
        result_r_count = item["result_r_count"]
        gross_loss = item["gross_loss"]

        summaries.append(
            {
                "environment": environment,
                "currency": currency,
                "strategy_name": strategy_name,
                "strategy_version": strategy_version,
                "closed_trades": closed_trades,
                "winners": item["winners"],
                "losers": item["losers"],
                "breakeven": item["breakeven"],
                "win_rate": (
                    Decimal(item["winners"]) * Decimal("100")
                    / Decimal(closed_trades)
                ),
                "net_realized_pnl": item["net_realized_pnl"],
                "gross_profit": item["gross_profit"],
                "gross_loss": gross_loss,
                "profit_factor": (
                    item["gross_profit"] / gross_loss
                    if gross_loss > ZERO
                    else None
                ),
                "profit_factor_status": (
                    "CALCULATED" if gross_loss > ZERO else "NO_LOSING_TRADES"
                ),
                "average_r": (
                    item["result_r_total"] / Decimal(result_r_count)
                    if result_r_count
                    else None
                ),
                "average_r_sample_size": result_r_count,
            }
        )

    quality_summaries = [
        {
            "environment": key[0],
            "strategy_name": key[1],
            "strategy_version": key[2],
            **quality[key],
        }
        for key in sorted(quality)
    ]

    return {
        "summaries": summaries,
        "data_quality": quality_summaries,
        "currency_conversion": "NOT_PERFORMED",
    }
