import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from app.news.official_rss import OfficialRssNewsProvider

RSS = """<?xml version="1.0"?>
<rss version="2.0"><channel>
  <item>
    <title>Federal Reserve policy update</title>
    <link>https://www.federalreserve.gov/newsevents/pressreleases/test.htm</link>
    <guid>fed-test-001</guid>
    <pubDate>Tue, 22 Dec 2026 15:00:00 GMT</pubDate>
    <description><![CDATA[<p>Policy <b>announcement</b> summary.</p>]]></description>
    <media:thumbnail
      xmlns:media="http://search.yahoo.com/mrss/"
      url="https://images.federalreserve.gov/policy.jpg"
    />
  </item>
  <item>
    <title>Old release</title>
    <link>https://example.com/old</link>
    <pubDate>Tue, 01 Dec 2026 15:00:00 GMT</pubDate>
  </item>
</channel></rss>
"""

ATOM = """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>urn:ecb:test-001</id>
    <title>ECB monetary policy statement</title>
    <link rel="alternate" href="https://www.ecb.europa.eu/press/test.html" />
    <link rel="enclosure" type="image/png" href="https://images.ecb.europa.eu/statement.png" />
    <published>2026-12-22T16:00:00Z</published>
    <summary>ECB statement summary.</summary>
  </entry>
</feed>
"""


def test_parses_rss_and_atom_with_provenance_and_time_filtering():
    provider = OfficialRssNewsProvider()
    now = datetime(2026, 12, 22, 17, 0, tzinfo=UTC)

    fed = provider._parse_feed(
        RSS,
        provider.FEEDS[0],
        now,
        now - timedelta(days=1),
        now,
    )
    ecb = provider._parse_feed(
        ATOM,
        provider.FEEDS[1],
        now,
        now - timedelta(days=1),
        now,
    )

    assert len(fed) == 1
    assert len(ecb) == 1
    assert fed[0].provider == "official_rss"
    assert fed[0].category == "central_bank"
    assert fed[0].headline == "Federal Reserve policy update"
    assert fed[0].url.endswith("/test.htm")
    assert fed[0].published_at == datetime(2026, 12, 22, 15, 0, tzinfo=UTC)
    assert fed[0].summary == "Policy announcement summary."
    assert fed[0].image_url == "https://images.federalreserve.gov/policy.jpg"
    assert len(fed[0].external_id) == 64
    assert ecb[0].headline == "ECB monetary policy statement"
    assert ecb[0].published_at == datetime(2026, 12, 22, 16, 0, tzinfo=UTC)
    assert ecb[0].image_url == "https://images.ecb.europa.eu/statement.png"


def test_rejects_invalid_xml():
    with pytest.raises(ValueError, match="invalid RSS or Atom XML"):
        OfficialRssNewsProvider._parse_feed(
            "<rss>",
            OfficialRssNewsProvider.FEEDS[0],
            datetime.now(UTC),
            datetime.now(UTC) - timedelta(days=1),
            datetime.now(UTC) + timedelta(days=1),
        )


def test_rejects_naive_collection_time_range():
    start = datetime(2026, 12, 22, 10, 0)
    end = datetime(2026, 12, 22, 11, 0)

    with pytest.raises(ValueError, match="include timezones"):
        asyncio.run(
            OfficialRssNewsProvider().fetch_news(start, end)
        )


def test_official_feed_definitions_are_https_and_have_supported_categories():
    for feed in OfficialRssNewsProvider.FEEDS:
        assert feed.url.startswith("https://")
        assert feed.category == "central_bank"


class FakeResponse:
    def __init__(self, content):
        self.text = content

    def raise_for_status(self):
        return None


class FakeAsyncClient:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return None

    async def get(self, url):
        if "federalreserve.gov" in url:
            return FakeResponse(RSS)
        return FakeResponse(ATOM)


def test_fetch_news_requests_all_official_feeds(monkeypatch):
    monkeypatch.setattr(
        "app.news.official_rss.httpx.AsyncClient",
        lambda **kwargs: FakeAsyncClient(),
    )
    provider = OfficialRssNewsProvider()

    articles = asyncio.run(
        provider.fetch_news(
            start=datetime(2026, 12, 22, 14, 0, tzinfo=UTC),
            end=datetime(2026, 12, 22, 17, 0, tzinfo=UTC),
        )
    )

    assert len(articles) == 2
    assert {article.headline for article in articles} == {
        "Federal Reserve policy update",
        "ECB monetary policy statement",
    }
    assert all(article.provider == "official_rss" for article in articles)


def test_fetch_news_continues_when_one_official_feed_fails(monkeypatch):
    class PartiallyFailingClient(FakeAsyncClient):
        async def get(self, url):
            if "rba.gov.au" in url:
                raise RuntimeError("feed unavailable")
            return await super().get(url)

    monkeypatch.setattr(
        "app.news.official_rss.httpx.AsyncClient",
        lambda **kwargs: PartiallyFailingClient(),
    )
    provider = OfficialRssNewsProvider()

    articles = asyncio.run(
        provider.fetch_news(
            start=datetime(2026, 12, 22, 14, 0, tzinfo=UTC),
            end=datetime(2026, 12, 22, 17, 0, tzinfo=UTC),
        )
    )

    assert len(articles) == 2
    assert {article.headline for article in articles} == {
        "Federal Reserve policy update",
        "ECB monetary policy statement",
    }



RDF = """<?xml version="1.0"?>
<rdf:RDF
  xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
  xmlns="http://purl.org/rss/1.0/"
  xmlns:dc="http://purl.org/dc/elements/1.1/">
  <item rdf:about="https://www.snb.ch/en/news/test">
    <title>SNB monetary policy communication</title>
    <link>https://www.snb.ch/en/news/test</link>
    <dc:date>2026-12-22T16:30:00Z</dc:date>
    <description>Official SNB update.</description>
  </item>
</rdf:RDF>
"""


def test_parses_swiss_national_bank_rdf_feed():
    provider = OfficialRssNewsProvider()
    now = datetime(2026, 12, 22, 17, 0, tzinfo=UTC)
    article = provider._parse_feed(
        RDF,
        provider.FEEDS[-2],
        now,
        now - timedelta(days=1),
        now,
    )[0]

    assert article.headline == "SNB monetary policy communication"
    assert article.published_at == datetime(2026, 12, 22, 16, 30, tzinfo=UTC)
    assert article.url == "https://www.snb.ch/en/news/test"
    assert article.category == "central_bank"


def test_official_feed_registry_includes_gbp_and_nzd_central_banks():
    feeds = {feed.name: feed.url for feed in OfficialRssNewsProvider.FEEDS}

    assert feeds["Bank of England"] == "https://www.bankofengland.co.uk/rss/news"
    assert feeds["Reserve Bank of New Zealand"] == "https://www.rbnz.govt.nz/feeds/news"


def test_official_feed_registry_includes_swiss_national_bank_sources():
    names = {feed.name for feed in OfficialRssNewsProvider.FEEDS}
    assert "Swiss National Bank - Press Releases" in names
    assert "Swiss National Bank - Monetary Policy" in names
