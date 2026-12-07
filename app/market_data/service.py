
from datetime import datetime

from app.market_data.ingestion import MarketDataIngestionService
from app.market_data.storage import MarketDataStorageService


class MarketDataService:
    """
    Coordinates market-data collection, validation
    and database storage.
    """

    def __init__(
        self,
        ingestion: MarketDataIngestionService,
        storage: MarketDataStorageService,
    ) -> None:
        self.ingestion = ingestion
        self.storage = storage

    async def collect_and_store_candles(
        self,
        provider_name: str,
        instrument: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> int:

        candles = await self.ingestion.collect_candles(
            provider_name=provider_name,
            instrument=instrument,
            timeframe=timeframe,
            start=start,
            end=end,
        )

        return self.storage.save_candles(
            provider_name=provider_name,
            candles=candles,
        )

    async def collect_and_store_quote(
        self,
        provider_name: str,
        instrument: str,
    ) -> int | None:

        quote = await self.ingestion.collect_quote(
            provider_name=provider_name,
            instrument=instrument,
        )

        if quote is None:
            return None

        return self.storage.save_quote(
            provider_name=provider_name,
            quote=quote,
        )
