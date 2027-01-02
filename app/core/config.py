
from decimal import Decimal
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Argentai"
    app_version: str = "0.1.0"
    environment: str = "development"

    database_url: str = Field(
        default="",
        validation_alias="DATABASE_URL",
    )

    database_url_unpooled: str = Field(
        default="",
        validation_alias="DATABASE_URL_UNPOOLED",
    )

    object_storage_endpoint: str = Field(
        default="",
        validation_alias="AWS_ENDPOINT_URL_S3",
    )

    object_storage_bucket: str = Field(
        default="",
        validation_alias="AWS_S3_BUCKET",
    )

    aws_access_key_id: str = Field(
        default="",
        validation_alias="AWS_ACCESS_KEY_ID",
    )

    aws_secret_access_key: str = Field(
        default="",
        validation_alias="AWS_SECRET_ACCESS_KEY",
    )

    aws_region: str = Field(
        default="auto",
        validation_alias="AWS_DEFAULT_REGION",
    )

    assistant_api_key: str = Field(
        default="",
        validation_alias="ARGENTAI_ASSISTANT_API_KEY",
    )

    assistant_api_base_url: str = Field(
        default="https://api.groq.com/openai/v1",
        validation_alias="ARGENTAI_ASSISTANT_API_BASE_URL",
    )

    assistant_model: str = Field(
        default="openai/gpt-oss-120b",
        validation_alias="ARGENTAI_ASSISTANT_MODEL",
    )

    assistant_transcription_model: str = Field(
        default="whisper-large-v3-turbo",
        validation_alias="ARGENTAI_ASSISTANT_TRANSCRIPTION_MODEL",
    )

    twelve_data_api_key: str = Field(
        default="",
        validation_alias="TWELVE_DATA_API_KEY",
    )

    alpha_vantage_api_key: str = Field(
        default="",
        validation_alias="ALPHA_VANTAGE_API_KEY",
    )

    neon_auth_base_url: str = Field(
        default="",
        validation_alias="NEON_AUTH_BASE_URL",
    )

    neon_auth_jwks_url: str = Field(
        default="",
        validation_alias="NEON_AUTH_JWKS_URL",
    )

    argentai_owner_user_id: str = Field(
        default="",
        validation_alias="ARGENTAI_OWNER_USER_ID",
    )

    risk_account_currency: str = Field(
        default="UGX",
        validation_alias="ARGENTAI_RISK_ACCOUNT_CURRENCY",
    )
    risk_account_capital: Decimal = Field(
        default=Decimal("500000"),
        validation_alias="ARGENTAI_RISK_ACCOUNT_CAPITAL",
    )
    risk_per_trade: Decimal = Field(
        default=Decimal("1250"),
        validation_alias="ARGENTAI_RISK_PER_TRADE",
    )
    risk_daily_loss_limit: Decimal = Field(
        default=Decimal("5000"),
        validation_alias="ARGENTAI_RISK_DAILY_LOSS_LIMIT",
    )
    risk_weekly_loss_limit: Decimal = Field(
        default=Decimal("15000"),
        validation_alias="ARGENTAI_RISK_WEEKLY_LOSS_LIMIT",
    )
    risk_max_open_trades: int = Field(
        default=2,
        ge=1,
        validation_alias="ARGENTAI_RISK_MAX_OPEN_TRADES",
    )
    risk_minimum_reward_risk: Decimal = Field(
        default=Decimal("2"),
        validation_alias="ARGENTAI_RISK_MINIMUM_REWARD_RISK",
    )

    live_trading_enabled: bool = False
    require_human_approval: bool = True
    trading_mode: str = "DEMO_FIRST"

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
