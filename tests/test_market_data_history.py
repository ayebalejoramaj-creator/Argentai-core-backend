from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.market_data.history import load_candles_by_instrument
from app.market_data.models import MarketDataType


class FakeScalarResult:
    def __init__(self, records):
        self.records = records

    def all(self):
        return self.records


class FakeSession:
    def __init__(self, records):
        self.records = records
        self.statement = None

    def scalars(self, statement):
        self.statement = statement
        return FakeScalarResult(self.records)


def make_record(instrument, hour, *, provider="feed_a", timeframe="1h"):
    timestamp = datetime(2026, 12, 24, hour, tzinfo=UTC)
    return SimpleNamespace(
        id=hour,
        instrument=instrument,
        provider=provider,
        data_type=MarketDataType.CANDLE,
        timeframe=timeframe,
        recorded_at=timestamp,
        received_at=timestamp,
        open_price=Decimal("1.0"),
        high_price=Decimal("1.2"),
        low_price=Decimal("0.9"),
        close_price=Decimal("1.1"),
        volume=Decimal("10"),
        source_reference="source-ref",
    )


def test_loads_persisted_candles_by_normalized_instrument():
    records = [
        make_record("EUR/USD", 10),
        make_record("GBP/USD", 10),
        make_record("EUR/USD", 11),
    ]
    session = FakeSession(records)

    result = load_candles_by_instrument(
        session,
        instruments=[" eur/usd ", "gbp/usd"],
        provider_name=" FEED_A ",
        timeframe="1H",
        start=datetime(2026, 12, 24, 9, tzinfo=UTC),
        end=datetime(2026, 12, 24, 12, tzinfo=UTC),
    )

    assert list(result) == ["EUR/USD", "GBP/USD"]
    assert [item.timestamp.hour for item in result["EUR/USD"]] == [10, 11]
    assert result["EUR/USD"][0].provider_name == "feed_a"
    assert result["EUR/USD"][0].close == Decimal("1.1")
    assert result["GBP/USD"][0].source_reference == "source-ref"
    assert session.statement is not None


def test_returns_empty_mapping_without_query_for_no_instruments():
    session = FakeSession([])

    result = load_candles_by_instrument(
        session,
        instruments=[],
        provider_name="feed_a",
        timeframe="1h",
        start=datetime(2026, 12, 24, 9, tzinfo=UTC),
        end=datetime(2026, 12, 24, 12, tzinfo=UTC),
    )

    assert result == {}
    assert session.statement is None


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"provider_name": " "}, "Provider name"),
        ({"timeframe": " "}, "Timeframe"),
        ({"start": datetime(2026, 12, 24, 9)}, "Start timestamp"),
        ({"end": datetime(2026, 12, 24, 12)}, "End timestamp"),
        (
            {
                "start": datetime(2026, 12, 24, 12, tzinfo=UTC),
                "end": datetime(2026, 12, 24, 9, tzinfo=UTC),
            },
            "earlier than end",
        ),
        ({"instruments": ["EUR/USD", " eur/usd "]}, "unique"),
        ({"instruments": [" "]}, "cannot be blank"),
    ],
)
def test_rejects_invalid_history_query(overrides, message):
    arguments = {
        "instruments": ["EUR/USD"],
        "provider_name": "feed_a",
        "timeframe": "1h",
        "start": datetime(2026, 12, 24, 9, tzinfo=UTC),
        "end": datetime(2026, 12, 24, 12, tzinfo=UTC),
    }
    arguments.update(overrides)

    with pytest.raises(ValueError, match=message):
        load_candles_by_instrument(FakeSession([]), **arguments)


def test_rejects_persisted_candle_with_incomplete_ohlc():
    record = make_record("EUR/USD", 10)
    record.close_price = None

    with pytest.raises(ValueError, match="incomplete OHLC"):
        load_candles_by_instrument(
            FakeSession([record]),
            instruments=["EUR/USD"],
            provider_name="feed_a",
            timeframe="1h",
            start=datetime(2026, 12, 24, 9, tzinfo=UTC),
            end=datetime(2026, 12, 24, 12, tzinfo=UTC),
        )
