import asyncio
import hashlib
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import urlparse
from xml.etree import ElementTree

import httpx

from app.news.providers import (
    EconomicEventData,
    NewsArticleData,
    NewsProviderAdapter,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RssFeed:
    name: str
    url: str
    category: str


class OfficialRssNewsProvider(NewsProviderAdapter):
    """Collects headline metadata from official central-bank RSS feeds."""

    PROVIDER_NAME = "official_rss"
    FEEDS = (
        RssFeed(
            name="Federal Reserve",
            url="https://www.federalreserve.gov/feeds/press_all.xml",
            category="central_bank",
        ),
        RssFeed(
            name="European Central Bank",
            url="https://www.ecb.europa.eu/rss/press.html",
            category="central_bank",
        ),
        RssFeed(
            name="Reserve Bank of Australia",
            url="https://www.rba.gov.au/rss/rss-cb-media-releases.xml",
            category="central_bank",
        ),
        RssFeed(
            name="Bank of Canada",
            url="https://www.bankofcanada.ca/content_type/press-releases/feed/",
            category="central_bank",
        ),
        RssFeed(
            name="Bank for International Settlements",
            url="https://www.bis.org/doclist/all_pressrels.rss",
            category="central_bank",
        ),
        RssFeed(
            name="Bank of England",
            url="https://www.bankofengland.co.uk/rss/news",
            category="central_bank",
        ),
        RssFeed(
            name="Reserve Bank of New Zealand",
            url="https://www.rbnz.govt.nz/feeds/news",
            category="central_bank",
        ),
        RssFeed(
            name="Swiss National Bank - Press Releases",
            url="https://www.snb.ch/public/rss/en/pressrel",
            category="central_bank",
        ),
        RssFeed(
            name="Swiss National Bank - Monetary Policy",
            url="https://www.snb.ch/public/rss/en/mopo",
            category="central_bank",
        ),
    )

    def __init__(self, timeout: float = 15.0) -> None:
        self.timeout = timeout

    @property
    def provider_name(self) -> str:
        return self.PROVIDER_NAME

    async def fetch_news(
        self,
        start: datetime,
        end: datetime,
    ) -> list[NewsArticleData]:
        self._validate_time_range(start, end)
        received_at = datetime.now(UTC)

        async with httpx.AsyncClient(
            timeout=self.timeout,
            follow_redirects=True,
            headers={"User-Agent": "Argentai/0.1 (+https://argentai-core-backend.vercel.app)"},
        ) as client:
            responses = await asyncio.gather(
                *(client.get(feed.url) for feed in self.FEEDS),
                return_exceptions=True,
            )

        articles = []
        successful_feeds = 0
        for feed, response in zip(self.FEEDS, responses, strict=True):
            if isinstance(response, Exception):
                logger.warning(
                    "Official RSS feed request failed: feed=%s error_type=%s",
                    feed.name,
                    type(response).__name__,
                )
                continue
            try:
                response.raise_for_status()
                parsed = self._parse_feed(
                    response.text,
                    feed,
                    received_at,
                    start,
                    end,
                )
            except (httpx.HTTPError, ValueError) as exc:
                logger.warning(
                    "Official RSS feed could not be processed: "
                    "feed=%s error_type=%s",
                    feed.name,
                    type(exc).__name__,
                )
                continue
            successful_feeds += 1
            articles.extend(parsed)

        if successful_feeds == 0:
            raise RuntimeError("All configured official RSS feeds are unavailable.")

        unique_articles = {}
        for article in articles:
            unique_articles[article.external_id] = article

        return sorted(
            unique_articles.values(),
            key=lambda article: article.published_at or article.received_at,
            reverse=True,
        )

    async def fetch_economic_events(
        self,
        start: datetime,
        end: datetime,
    ) -> list[EconomicEventData]:
        self._validate_time_range(start, end)
        return []

    @classmethod
    def _parse_feed(
        cls,
        content: str,
        feed: RssFeed,
        received_at: datetime,
        start: datetime,
        end: datetime,
    ) -> list[NewsArticleData]:
        try:
            root = ElementTree.fromstring(content)
        except ElementTree.ParseError as exc:
            raise ValueError(
                f"{feed.name} returned invalid RSS or Atom XML."
            ) from exc

        articles = []
        for item in root.iter():
            if cls._local_name(item.tag) not in {"item", "entry"}:
                continue

            title = cls._child_text(item, "title")
            link = cls._child_link(item)
            if not title or not link:
                continue

            published_at = cls._published_at(item)
            reference_time = published_at or received_at
            if not start <= reference_time <= end:
                continue

            identifier = cls._child_text(item, "guid") or cls._child_text(
                item,
                "id",
            ) or link
            external_id = hashlib.sha256(
                identifier.encode("utf-8")
            ).hexdigest()

            summary = (
                cls._child_text(item, "description")
                or cls._child_text(item, "summary")
                or cls._child_text(item, "encoded")
                or cls._child_text(item, "content")
            )

            articles.append(
                NewsArticleData(
                    provider=cls.PROVIDER_NAME,
                    external_id=external_id,
                    headline=title,
                    summary=cls._clean_summary(summary),
                    url=link,
                    published_at=published_at,
                    category=feed.category,
                    received_at=received_at,
                    image_url=cls._child_image_url(item),
                )
            )

        return articles

    @staticmethod
    def _local_name(tag: str) -> str:
        return tag.rsplit("}", 1)[-1].lower()

    @classmethod
    def _child_text(
        cls,
        parent: ElementTree.Element,
        name: str,
    ) -> str | None:
        for child in parent:
            if cls._local_name(child.tag) == name.lower():
                value = "".join(child.itertext()).strip()
                if value:
                    return value
        return None

    @classmethod
    def _child_link(
        cls,
        parent: ElementTree.Element,
    ) -> str | None:
        for child in parent:
            if cls._local_name(child.tag) != "link":
                continue

            relation = child.attrib.get("rel", "alternate").lower()
            if relation != "alternate":
                continue

            href = child.attrib.get("href")
            value = href or "".join(child.itertext()).strip()
            if value.startswith(("https://", "http://")):
                return value

        return None

    @classmethod
    def _child_image_url(
        cls,
        parent: ElementTree.Element,
    ) -> str | None:
        for element in parent.iter():
            name = cls._local_name(element.tag)
            media_type = element.attrib.get("type", "").lower()
            medium = element.attrib.get("medium", "").lower()
            candidate = None

            if name == "thumbnail":
                candidate = element.attrib.get("url") or element.attrib.get("href")
            elif name == "content" and (
                medium == "image" or media_type.startswith("image/")
            ):
                candidate = element.attrib.get("url") or element.attrib.get("href")
            elif name == "enclosure" and media_type.startswith("image/"):
                candidate = element.attrib.get("url")
            elif (
                name == "link"
                and element.attrib.get("rel", "").lower() == "enclosure"
                and media_type.startswith("image/")
            ):
                candidate = element.attrib.get("href")

            if not candidate:
                continue
            parsed = urlparse(candidate.strip())
            if (
                parsed.scheme in {"http", "https"}
                and parsed.netloc
                and parsed.hostname
            ):
                return candidate.strip()

        return None

    @classmethod
    def _published_at(
        cls,
        item: ElementTree.Element,
    ) -> datetime | None:
        raw = (
            cls._child_text(item, "pubDate")
            or cls._child_text(item, "published")
            or cls._child_text(item, "updated")
            or cls._child_text(item, "date")
        )
        if not raw:
            return None

        try:
            parsed = parsedate_to_datetime(raw)
        except (TypeError, ValueError, OverflowError):
            try:
                parsed = datetime.fromisoformat(
                    raw.replace("Z", "+00:00")
                )
            except ValueError:
                return None

        if parsed.tzinfo is None or parsed.utcoffset() is None:
            return None

        return parsed.astimezone(UTC)

    @staticmethod
    def _clean_summary(value: str | None) -> str | None:
        if not value:
            return None

        cleaned = unescape(re.sub(r"<[^>]*>", " ", value))
        cleaned = " ".join(cleaned.split())
        return cleaned[:4000] or None

    @staticmethod
    def _validate_time_range(
        start: datetime,
        end: datetime,
    ) -> None:
        if (
            start.tzinfo is None
            or start.utcoffset() is None
            or end.tzinfo is None
            or end.utcoffset() is None
        ):
            raise ValueError(
                "Collection time range must include timezones."
            )

        if start >= end:
            raise ValueError(
                "Start time must be earlier than end time."
            )
