from datetime import UTC, datetime

import pytest

from app.news.providers import NewsArticleData
from app.news.validation import NewsValidationError, validate_news_article


def test_news_image_url_must_use_http_or_https():
    article = NewsArticleData(
        provider="test",
        external_id="image-test",
        headline="Source headline",
        summary=None,
        url="https://source.test/article",
        published_at=datetime.now(UTC),
        category="other",
        image_url="javascript:alert(1)",
    )
    with pytest.raises(NewsValidationError, match="HTTP or HTTPS"):
        validate_news_article(article)


def test_news_image_url_accepts_http_and_https_sources():
    article = NewsArticleData(
        provider="test",
        external_id="image-test",
        headline="Source headline",
        summary=None,
        url="https://source.test/article",
        published_at=datetime.now(UTC),
        category="other",
        image_url="https://images.source.test/article.jpg",
    )
    assert validate_news_article(article).image_url == (
        "https://images.source.test/article.jpg"
    )


def test_news_image_url_requires_a_hostname():
    article = NewsArticleData(
        provider="test",
        external_id="image-test",
        headline="Source headline",
        summary=None,
        url="https://source.test/article",
        published_at=datetime.now(UTC),
        category="other",
        image_url="https://",
    )
    with pytest.raises(NewsValidationError, match="valid HTTP or HTTPS"):
        validate_news_article(article)
