
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


@dataclass(frozen=True)
class EconomicSurprise:
    actual: Decimal | None
    forecast: Decimal | None
    difference: Decimal | None
    percentage: Decimal | None
    direction: str


def _parse_value(value: str | None) -> Decimal | None:
    if value is None:
        return None

    normalized = value.strip().replace(",", "")

    if normalized.endswith("%"):
        normalized = normalized[:-1].strip()

    if not normalized:
        return None

    try:
        number = Decimal(normalized)
    except InvalidOperation:
        return None

    if not number.is_finite():
        return None

    return number


def calculate_economic_surprise(
    actual_value: str | None,
    forecast_value: str | None,
) -> EconomicSurprise:
    actual = _parse_value(actual_value)
    forecast = _parse_value(forecast_value)

    if actual is None or forecast is None:
        return EconomicSurprise(
            actual=actual,
            forecast=forecast,
            difference=None,
            percentage=None,
            direction="insufficient_data",
        )

    difference = actual - forecast

    if difference > 0:
        direction = "above_forecast"
    elif difference < 0:
        direction = "below_forecast"
    else:
        direction = "in_line"

    percentage = None

    if forecast != 0:
        percentage = (difference / abs(forecast)) * Decimal("100")

    return EconomicSurprise(
        actual=actual,
        forecast=forecast,
        difference=difference,
        percentage=percentage,
        direction=direction,
    )
