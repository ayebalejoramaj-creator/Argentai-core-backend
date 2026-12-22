from decimal import Decimal

from app.news.analysis import calculate_economic_surprise


def test_actual_above_forecast():
    result = calculate_economic_surprise("105", "100")

    assert result.actual == Decimal("105")
    assert result.forecast == Decimal("100")
    assert result.difference == Decimal("5")
    assert result.percentage == Decimal("5")
    assert result.direction == "above_forecast"


def test_actual_below_forecast():
    result = calculate_economic_surprise("95", "100")

    assert result.difference == Decimal("-5")
    assert result.percentage == Decimal("-5")
    assert result.direction == "below_forecast"


def test_actual_matches_forecast():
    result = calculate_economic_surprise("100", "100")

    assert result.difference == Decimal("0")
    assert result.percentage == Decimal("0")
    assert result.direction == "in_line"


def test_zero_forecast_has_no_percentage():
    result = calculate_economic_surprise("5", "0")

    assert result.difference == Decimal("5")
    assert result.percentage is None
    assert result.direction == "above_forecast"


def test_missing_actual_returns_insufficient_data():
    result = calculate_economic_surprise(None, "100")

    assert result.actual is None
    assert result.difference is None
    assert result.direction == "insufficient_data"


def test_invalid_value_returns_insufficient_data():
    result = calculate_economic_surprise("N/A", "100")

    assert result.actual is None
    assert result.difference is None
    assert result.direction == "insufficient_data"


def test_percentage_values_are_supported():
    result = calculate_economic_surprise("3.5%", "3.0%")

    assert result.difference == Decimal("0.5")
    assert result.direction == "above_forecast"


def test_comma_separated_values_are_supported():
    result = calculate_economic_surprise("1,500", "1,200")

    assert result.difference == Decimal("300")
    assert result.direction == "above_forecast"
