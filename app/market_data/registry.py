
from app.market_data.providers import MarketDataProviderAdapter


class MarketDataProviderRegistry:
    """
    Manages interchangeable market-data provider adapters.
    """

    def __init__(self) -> None:
        self._providers: dict[str, MarketDataProviderAdapter] = {}

    def register(
        self,
        provider: MarketDataProviderAdapter,
    ) -> None:
        name = provider.provider_name.strip().lower()

        if not name:
            raise ValueError("Provider name cannot be empty.")

        if name in self._providers:
            raise ValueError(
                f"Market-data provider '{name}' is already registered."
            )

        self._providers[name] = provider

    def get(
        self,
        provider_name: str,
    ) -> MarketDataProviderAdapter:
        name = provider_name.strip().lower()

        if name not in self._providers:
            raise KeyError(
                f"Market-data provider '{name}' is not registered."
            )

        return self._providers[name]

    def list_providers(self) -> list[str]:
        return sorted(self._providers.keys())

    def unregister(self, provider_name: str) -> None:
        name = provider_name.strip().lower()

        if name not in self._providers:
            raise KeyError(
                f"Market-data provider '{name}' is not registered."
            )

        del self._providers[name]
