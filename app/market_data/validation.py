
from app.market_data.providers import MarketCandle, MarketQuote


class MarketDataValidationError(ValueError):
    """Raised when incoming market data is invalid."""


def validate_candle(candle: MarketCandle) -> MarketCandle:
    if not candle.instrument.strip():
        raise MarketDataValidationError(
            "Instrument cannot be empty."
        )

    if not candle.timeframe.strip():
        raise MarketDataValidationError(
            "Timeframe cannot be empty."
        )

    if candle.timestamp.tzinfo is None:
        raise MarketDataValidationError(
            "Candle timestamp must include a timezone."
        )

    if min(
        candle.open,
        candle.high,
        candle.low,
        candle.close,
    ) <= 0:
        raise MarketDataValidationError(
            "Candle prices must be greater than zero."
        )

    if candle.high < candle.low:
        raise MarketDataValidationError(
            "Candle high cannot be lower than its low."
        )

    if candle.high < max(candle.open, candle.close):
        raise MarketDataValidationError(
            "Candle high cannot be lower than open or close."
        )

    if candle.low > min(candle.open, candle.close):
        raise MarketDataValidationError(
            "Candle low cannot be higher than open or close."
        )

    if candle.volume is not None and candle.volume < 0:
        raise MarketDataValidationError(
            "Candle volume cannot be negative."
        )

    return candle


def validate_quote(quote: MarketQuote) -> MarketQuote:
    if not quote.instrument.strip():
        raise MarketDataValidationError(
            "Instrument cannot be empty."
        )

    if quote.timestamp.tzinfo is None:
        raise MarketDataValidationError(
            "Quote timestamp must include a timezone."
        )

    if quote.bid <= 0 or quote.ask <= 0:
        raise MarketDataValidationError(
            "Bid and ask prices must be greater than zero."
        )

    if quote.ask < quote.bid:
        raise MarketDataValidationError(
            "Ask price cannot be lower than bid price."
        )

    return quote
