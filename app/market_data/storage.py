
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.market_data.models import (
    MarketDataProvider,
    MarketDataRecord,
    MarketDataType,
)
from app.market_data.providers import (
    MarketCandle,
    MarketQuote,
)


class MarketDataStorageService:
    """
    Persists validated market observations in PostgreSQL.
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    def save_candles(
        self,
        provider_name: str,
        candles: list[MarketCandle],
    ) -> int:
        provider = MarketDataProvider(provider_name)
        saved = 0

        for candle in candles:
            statement = (
                insert(MarketDataRecord)
                .values(
                    provider=provider,
                    instrument=candle.instrument,
                    data_type=MarketDataType.CANDLE,
                    timeframe=candle.timeframe,
                    recorded_at=candle.timestamp,
                    open_price=candle.open,
                    high_price=candle.high,
                    low_price=candle.low,
                    close_price=candle.close,
                    volume=candle.volume,
                )
                .on_conflict_do_nothing(
                    constraint="uq_market_data_observation"
                )
            )

            result = self.session.execute(statement)
            saved += result.rowcount or 0

        self.session.flush()
        return saved

    def save_quote(
        self,
        provider_name: str,
        quote: MarketQuote,
    ) -> int:
        provider = MarketDataProvider(provider_name)

        statement = (
            insert(MarketDataRecord)
            .values(
                provider=provider,
                instrument=quote.instrument,
                data_type=MarketDataType.QUOTE,
                timeframe=None,
                recorded_at=quote.timestamp,
                bid_price=quote.bid,
                ask_price=quote.ask,
            )
            .on_conflict_do_nothing(
                constraint="uq_market_data_observation"
            )
        )

        result = self.session.execute(statement)
        self.session.flush()

        return result.rowcount or 0
