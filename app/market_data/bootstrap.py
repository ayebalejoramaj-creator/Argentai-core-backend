
from app.core.config import get_settings
from app.market_data.alpha_vantage import AlphaVantageProvider
from app.market_data.frankfurter import (
    FrankfurterReferenceRateProvider,
)
from app.market_data.ingestion import MarketDataIngestionService
from app.market_data.registry import MarketDataProviderRegistry
from app.market_data.twelve_data import TwelveDataProvider
from app.market_data.twelve_data_rates import TwelveDataExchangeRateProvider


def create_market_data_ingestion_service() -> MarketDataIngestionService:
    """
    Build the market-data provider registry and register
    providers whose credentials are configured.
    """

    settings = get_settings()
    registry = MarketDataProviderRegistry()

    if settings.twelve_data_api_key:
        registry.register(
            TwelveDataProvider(
                api_key=settings.twelve_data_api_key,
            )
        )

    if settings.alpha_vantage_api_key:
        registry.register(
            AlphaVantageProvider(
                api_key=settings.alpha_vantage_api_key,
            )
        )

    return MarketDataIngestionService(registry)


def create_reference_rate_provider() -> FrankfurterReferenceRateProvider:
    """Create the independent daily reference-rate provider."""

    return FrankfurterReferenceRateProvider()



def create_twelve_data_exchange_rate_provider() -> (
    TwelveDataExchangeRateProvider | None
):
    """Create a live FX reference provider when Twelve Data credentials exist."""
    settings = get_settings()
    if not settings.twelve_data_api_key:
        return None
    return TwelveDataExchangeRateProvider(api_key=settings.twelve_data_api_key)
