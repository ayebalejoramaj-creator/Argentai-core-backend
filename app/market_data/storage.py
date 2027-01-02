
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.market_data.models import (
    MarketDataRecord,
    MarketDataType,
)
from app.market_data.providers import (
    MarketCandle,
    MarketQuote,
)


class MarketDataStorageService:
    """Persists validated market observations in PostgreSQL and SQLite tests."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _insert(self, model):
        get_bind = getattr(self.session, "get_bind", None)
        dialect = get_bind().dialect.name if callable(get_bind) else "postgresql"
        if dialect == "sqlite":
            return sqlite_insert(model)
        return postgresql_insert(model)

    @staticmethod
    def _normalize_provider_name(provider_name: str) -> str:
        provider = provider_name.strip().lower()

        if not provider:
            raise ValueError("Provider name cannot be empty.")

        return provider

    def save_candles(
        self,
        provider_name: str,
        candles: list[MarketCandle],
    ) -> int:
        provider = self._normalize_provider_name(provider_name)
        saved = 0

        for candle in candles:
            statement = (
                self._insert(MarketDataRecord)
                .values(
                    provider=provider,
                    instrument=candle.instrument,
                    data_type=MarketDataType.CANDLE,
                    timeframe=candle.timeframe,
                    recorded_at=candle.timestamp,
                    received_at=candle.received_at,
                    source_reference=candle.source_reference,
                    open_price=candle.open,
                    high_price=candle.high,
                    low_price=candle.low,
                    close_price=candle.close,
                    volume=candle.volume,
                )
                .on_conflict_do_nothing(
                    index_elements=[
                        MarketDataRecord.provider,
                        MarketDataRecord.instrument,
                        MarketDataRecord.data_type,
                        MarketDataRecord.timeframe,
                        MarketDataRecord.recorded_at,
                    ]
                )
                .returning(MarketDataRecord.id)
            )

            result = self.session.execute(statement)

            if result.scalar_one_or_none() is not None:
                saved += 1

        self.session.flush()
        return saved

    def save_quote(
        self,
        provider_name: str,
        quote: MarketQuote,
    ) -> int:
        provider = self._normalize_provider_name(provider_name)

        statement = (
            self._insert(MarketDataRecord)
            .values(
                provider=provider,
                instrument=quote.instrument,
                data_type=MarketDataType.QUOTE,
                timeframe="tick",
                recorded_at=quote.timestamp,
                received_at=quote.received_at,
                source_reference=quote.source_reference,
                bid_price=quote.bid,
                ask_price=quote.ask,
            )
            .on_conflict_do_nothing(
                index_elements=[
                    MarketDataRecord.provider,
                    MarketDataRecord.instrument,
                    MarketDataRecord.data_type,
                    MarketDataRecord.timeframe,
                    MarketDataRecord.recorded_at,
                ]
            )
            .returning(MarketDataRecord.id)
        )

        result = self.session.execute(statement)
        saved = int(result.scalar_one_or_none() is not None)

        self.session.flush()
        return saved
