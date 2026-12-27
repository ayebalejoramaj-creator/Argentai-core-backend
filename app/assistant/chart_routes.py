from datetime import UTC, datetime
from decimal import Decimal
from html import escape

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.db.session import get_db
from app.market_data.models import MarketDataRecord, MarketDataType

router = APIRouter(prefix="/api/v1/assistant", tags=["Assistant"])


def _load_candles(
    session: Session,
    instrument: str,
    timeframe: str,
    limit: int,
) -> list[MarketDataRecord]:
    statement = (
        select(MarketDataRecord)
        .where(
            MarketDataRecord.instrument == instrument,
            MarketDataRecord.data_type == MarketDataType.CANDLE,
            MarketDataRecord.timeframe == timeframe,
        )
        .order_by(MarketDataRecord.recorded_at.desc())
        .limit(limit)
    )
    return list(reversed(session.scalars(statement).all()))


@router.get("/chart")
def market_chart_data(
    instrument: str = Query(default="EUR/USD", min_length=3, max_length=30),
    timeframe: str = Query(default="1h", min_length=2, max_length=10),
    limit: int = Query(default=100, ge=10, le=500),
    session: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_argentai_owner),
):
    """Return sourced OHLC observations for the Command Centre chart renderer."""
    del user
    normalized_instrument = instrument.strip().upper()
    normalized_timeframe = timeframe.strip().lower()
    candles = _load_candles(
        session,
        normalized_instrument,
        normalized_timeframe,
        limit,
    )
    if not candles:
        raise HTTPException(
            status_code=404,
            detail="No stored candle observations are available for this chart.",
        )

    return {
        "status": "success",
        "chart_type": "candlestick",
        "instrument": normalized_instrument,
        "timeframe": normalized_timeframe,
        "data_classification": "STORED_MARKET_OBSERVATIONS_NOT_GUARANTEED_LIVE",
        "count": len(candles),
        "source": sorted({item.provider for item in candles}),
        "points": [
            {
                "time": item.recorded_at.isoformat(),
                "open": str(item.open_price),
                "high": str(item.high_price),
                "low": str(item.low_price),
                "close": str(item.close_price),
                "provider": item.provider,
                "received_at": item.received_at.isoformat(),
                "source_reference": item.source_reference,
            }
            for item in candles
        ],
    }


@router.get("/chart.svg")
def market_chart_image(
    instrument: str = Query(default="EUR/USD", min_length=3, max_length=30),
    timeframe: str = Query(default="1h", min_length=2, max_length=10),
    limit: int = Query(default=100, ge=10, le=200),
    session: Session = Depends(get_db),
    user: AuthenticatedUser = Depends(require_argentai_owner),
):
    """Render a lightweight SVG candlestick chart from stored, verified OHLC rows."""
    del user
    normalized_instrument = instrument.strip().upper()
    normalized_timeframe = timeframe.strip().lower()
    candles = _load_candles(
        session,
        normalized_instrument,
        normalized_timeframe,
        limit,
    )
    if not candles:
        raise HTTPException(
            status_code=404,
            detail="No stored candle observations are available for this chart.",
        )

    width, height = 1000, 520
    left, right, top, bottom = 90, 30, 55, 100
    plot_width = width - left - right
    plot_height = height - top - bottom
    required_values = [
        (item.open_price, item.high_price, item.low_price, item.close_price)
        for item in candles
    ]
    if any(any(value is None for value in values) for values in required_values):
        raise HTTPException(
            status_code=422,
            detail="Stored candles contain incomplete OHLC data.",
        )
    highs = [Decimal(item.high_price) for item in candles]
    lows = [Decimal(item.low_price) for item in candles]

    maximum, minimum = max(highs), min(lows)
    span = maximum - minimum
    if span == 0:
        span = max(abs(maximum) * Decimal("0.001"), Decimal("0.00000001"))
        maximum += span
        minimum -= span

    def y_position(value: Decimal) -> float:
        return top + float((maximum - value) / span) * plot_height

    slot = plot_width / len(candles)
    body_width = max(2.0, min(12.0, slot * 0.58))
    elements = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
            f'height="{height}" viewBox="0 0 {width} {height}">'
        ),
        '<rect width="100%" height="100%" fill="#101722"/>',
        (
            f'<text x="{left}" y="30" fill="#f1f5f9" font-size="22" '
            f'font-family="Arial">{escape(normalized_instrument)} · '
            f'{escape(normalized_timeframe)}</text>'
        ),
    ]
    for tick in range(5):
        y = top + plot_height * tick / 4
        value = maximum - span * Decimal(tick) / Decimal(4)
        elements.append(
            (
                f'<line x1="{left}" y1="{y:.2f}" x2="{width-right}" '
                f'y2="{y:.2f}" stroke="#344155" stroke-width="1"/>'
            )
        )
        elements.append(
            (
                f'<text x="{left-10}" y="{y+5:.2f}" text-anchor="end" '
                'fill="#aab6c8" font-size="12" font-family="Arial">'
                f'{value:.5f}</text>'
            )
        )

    for index, candle in enumerate(candles):
        open_value = Decimal(candle.open_price)
        close_value = Decimal(candle.close_price)
        high_value = Decimal(candle.high_price)
        low_value = Decimal(candle.low_price)
        center = left + slot * (index + 0.5)
        color = "#32c98b" if close_value >= open_value else "#f06b75"
        body_top = min(y_position(open_value), y_position(close_value))
        body_height = max(1.5, abs(y_position(open_value) - y_position(close_value)))
        elements.append(
            (
                f'<line x1="{center:.2f}" '
                f'y1="{y_position(high_value):.2f}" '
                f'x2="{center:.2f}" y2="{y_position(low_value):.2f}" '
                f'stroke="{color}" stroke-width="1.5"/>'
            )
        )
        elements.append(
            (
                f'<rect x="{center-body_width/2:.2f}" y="{body_top:.2f}" '
                f'width="{body_width:.2f}" height="{body_height:.2f}" '
                f'fill="{color}"/>'
            )
        )

    source_names = ", ".join(sorted({item.provider for item in candles}))
    latest_time = candles[-1].recorded_at
    if latest_time.tzinfo is None:
        latest_time = latest_time.replace(tzinfo=UTC)
    footer = (
        f"Source: {escape(source_names)} · Last observation: "
        f"{escape(latest_time.isoformat())} · Stored data; may be delayed"
    )
    elements.append(
        (
            f'<text x="{left}" y="{height-28}" fill="#aab6c8" '
            f'font-size="12" font-family="Arial">{footer}</text>'
        )
    )
    elements.append("</svg>")
    return Response(
        content="".join(elements),
        media_type="image/svg+xml",
        headers={"Cache-Control": "private, no-store"},
    )
