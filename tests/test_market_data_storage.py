
from datetime import UTC, datetime
from decimal import Decimal

from app.market_data.providers import MarketCandle, MarketQuote
from app.market_data.storage import MarketDataStorageService


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value


class FakeSession:
    def __init__(self, returned_ids):
        self.returned_ids = iter(returned_ids)
        self.statements = []
        self.flush_count = 0

    def execute(self, statement):
        self.statements.append(statement)
        return FakeResult(next(self.returned_ids))

    def flush(self):
        self.flush_count += 1


def make_candle(timestamp):
    return MarketCandle(
        instrument="EUR/USD",
        timeframe="1h",
        timestamp=timestamp,
        open=Decimal("1.0800"),
        high=Decimal("1.0850"),
        low=Decimal("1.0780"),
        close=Decimal("1.0830"),
        source_reference="https://example.com/candle",
    )


def test_save_candles_counts_inserted_records():
    session = FakeSession([101, 102])
    storage = MarketDataStorageService(session)

    candles = [
        make_candle(datetime(2026, 12, 14, 10, 0, tzinfo=UTC)),
        make_candle(datetime(2026, 12, 14, 11, 0, tzinfo=UTC)),
    ]

    saved = storage.save_candles(" Twelve_Data ", candles)

    assert saved == 2
    assert len(session.statements) == 2
    assert session.flush_count == 1


def test_save_candles_does_not_count_duplicates():
    session = FakeSession([None])
    storage = MarketDataStorageService(session)

    saved = storage.save_candles(
        "twelve_data",
        [make_candle(datetime(2026, 12, 14, 10, 0, tzinfo=UTC))],
    )

    assert saved == 0
    assert len(session.statements) == 1
    assert session.flush_count == 1


def test_save_quote_counts_inserted_record():
    session = FakeSession([103])
    storage = MarketDataStorageService(session)

    quote = MarketQuote(
        instrument="EUR/USD",
        timestamp=datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
        bid=Decimal("1.0820"),
        ask=Decimal("1.0830"),
        source_reference="https://example.com/quote",
    )

    saved = storage.save_quote("twelve_data", quote)

    assert saved == 1
    assert len(session.statements) == 1
    assert session.flush_count == 1


def test_save_quote_does_not_count_duplicate():
    session = FakeSession([None])
    storage = MarketDataStorageService(session)

    quote = MarketQuote(
        instrument="EUR/USD",
        timestamp=datetime(2026, 12, 14, 12, 0, tzinfo=UTC),
        bid=Decimal("1.0820"),
        ask=Decimal("1.0830"),
        source_reference="https://example.com/quote",
    )

    saved = storage.save_quote("twelve_data", quote)

    assert saved == 0
    assert session.flush_count == 1
