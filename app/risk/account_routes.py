"""Private owner account-capital setup and authoritative risk projection."""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.core.config import settings
from app.db.session import get_db
from app.risk.account_models import AccountSettings

router = APIRouter(prefix="/api/v1/account", tags=["Account Settings"])


class AccountCapitalRequest(BaseModel):
    capital: Decimal = Field(gt=0, le=Decimal("1000000000000000"))


def _payload(capital: Decimal, currency: str, *, saved: bool) -> dict:
    baseline = settings.risk_account_capital
    if baseline <= 0:
        raise HTTPException(status_code=503, detail="The reference risk policy is invalid.")
    return {
        "capital": str(capital),
        "currency": currency,
        "saved": saved,
        "source": "OWNER_ACCOUNT_SETTINGS" if saved else "SERVER_DEFAULT",
        "risk_policy": {
            "risk_per_trade": str(capital * settings.risk_per_trade / baseline),
            "daily_loss_limit": str(capital * settings.risk_daily_loss_limit / baseline),
            "weekly_loss_limit": str(capital * settings.risk_weekly_loss_limit / baseline),
            "max_open_trades": settings.risk_max_open_trades,
            "minimum_reward_risk": str(settings.risk_minimum_reward_risk),
            "human_approval_required": True,
            "live_trading_enabled": False,
        },
    }


@router.get("/settings")
def get_account_settings(
    session: Session = Depends(get_db),
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    record = session.get(AccountSettings, owner.id)
    if record is None:
        return _payload(settings.risk_account_capital, settings.risk_account_currency, saved=False)
    return _payload(record.capital, record.currency, saved=True)


@router.put("/settings")
def save_account_settings(
    request: AccountCapitalRequest,
    session: Session = Depends(get_db),
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    record = session.get(AccountSettings, owner.id)
    if record is None:
        record = AccountSettings(
            owner_user_id=owner.id,
            capital=request.capital,
            currency=settings.risk_account_currency.upper(),
        )
        session.add(record)
    else:
        record.capital = request.capital
    try:
        session.commit()
        session.refresh(record)
    except Exception as exc:
        session.rollback()
        raise HTTPException(status_code=503, detail="Account settings could not be saved.") from exc
    return _payload(record.capital, record.currency, saved=True)
