
from app.news.providers import NewsProviderAdapter


class NewsProviderRegistry:
    """
    Manages interchangeable news and economic-calendar providers.
    """

    def __init__(self) -> None:
        self._providers: dict[str, NewsProviderAdapter] = {}

    def register(self, provider: NewsProviderAdapter) -> None:
        name = provider.provider_name.strip().lower()

        if not name:
            raise ValueError("Provider name cannot be empty.")

        if name in self._providers:
            raise ValueError(
                f"News provider '{name}' is already registered."
            )

        self._providers[name] = provider

    def get(self, provider_name: str) -> NewsProviderAdapter:
        name = provider_name.strip().lower()

        if name not in self._providers:
            raise KeyError(
                f"News provider '{name}' is not registered."
            )

        return self._providers[name]

    def list_providers(self) -> list[str]:
        return sorted(self._providers.keys())

    def unregister(self, provider_name: str) -> None:
        name = provider_name.strip().lower()

        if name not in self._providers:
            raise KeyError(
                f"News provider '{name}' is not registered."
            )

        del self._providers[name]
