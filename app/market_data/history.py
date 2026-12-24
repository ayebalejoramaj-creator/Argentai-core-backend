"""Read persisted, source-consistent candle history for portfolio analysis."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.market_data.models import MarketDataRecord, MarketDataType
from app.market_data.providers import MarketCandle


def load_candles_by_instrument(
    session: Session,
    *,
    instruments: list[str],
    provider_name: str,
    timeframe: str,
    start: datetime,
    end: datetime,
) -> dict[str, list[MarketCandle]]:
    """Load stored candles for several instruments from one source/timeframe.

    The function is read-only. It does not fetch missing observations, bridge
    gaps, infer provider identity, or decide whether the returned history is
    fresh or sufficient for a correlation policy.
    """
    provider = provider_name.strip().lower()
    normalized_timeframe = timeframe.strip().lower()
    if not provider:
        raise ValueError("Provider name cannot be blank.")
    if not normalized_timeframe:
        raise ValueError("Timeframe cannot be blank.")
    if start.tzinfo is None or start.utcoffset() is None:
        raise ValueError("Start timestamp must be timezone-aware.")
    if end.tzinfo is None or end.utcoffset() is None:
        raise ValueError("End timestamp must be timezone-aware.")
    if start >= end:
        raise ValueError("Start timestamp must be earlier than end timestamp.")

    normalized_instruments = [item.strip().upper() for item in instruments]
    if any(not item for item in normalized_instruments):
        raise ValueError("Instrument names cannot be blank.")
    if len(set(normalized_instruments)) != len(normalized_instruments):
        raise ValueError("Instrument names must be unique after normalization.")
    if not normalized_instruments:
        return {}

    statement = (
        select(MarketDataRecord)
        .where(
            MarketDataRecord.data_type == MarketDataType.CANDLE,
            MarketDataRecord.provider == provider,
            MarketDataRecord.timeframe == normalized_timeframe,
            MarketDataRecord.instrument.in_(normalized_instruments),
            MarketDataRecord.recorded_at >= start,
            MarketDataRecord.recorded_at <= end,
        )
        .order_by(MarketDataRecord.instrument, MarketDataRecord.recorded_at)
    )
    records = session.scalars(statement).all()
    result = {instrument: [] for instrument in normalized_instruments}

    for record in records:
        if (
            record.open_price is None
            or record.high_price is None
            or record.low_price is None
            or record.close_price is None
        ):
            raise ValueError(
                f"Persisted candle {record.id} has incomplete OHLC values."
            )
        instrument = record.instrument.strip().upper()
        result[instrument].append(
            MarketCandle(
                instrument=instrument,
                timeframe=normalized_timeframe,
                timestamp=record.recorded_at,
                open=Decimal(record.open_price),
                high=Decimal(record.high_price),
                low=Decimal(record.low_price),
                close=Decimal(record.close_price),
                volume=(
                    Decimal(record.volume) if record.volume is not None else None
                ),
                source_reference=record.source_reference,
                received_at=record.received_at,
                provider_name=provider,
            )
        )

    return result
