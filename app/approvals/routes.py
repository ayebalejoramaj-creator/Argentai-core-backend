"""Owner-protected API for reviewing strategy proposals."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.approvals.models import ApprovalRecord
from app.approvals.service import review_request
from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.db.session import get_db

router = APIRouter(
    prefix="/api/v1/approvals",
    tags=["Approvals"],
)


class ReviewRequest(BaseModel):
    approve: bool
    review_reason: str | None = Field(default=None, max_length=1000)


def _approval_payload(approval: ApprovalRecord) -> dict:
    return {
        "id": str(approval.id),
        "decision_id": (
            str(approval.decision_id) if approval.decision_id else None
        ),
        "action_type": approval.action_type,
        "status": approval.status,
        "requested_action": approval.requested_action,
        "request_reason": approval.request_reason,
        "requested_by": approval.requested_by,
        "reviewed_by": approval.reviewed_by,
        "review_reason": approval.review_reason,
        "expires_at": (
            approval.expires_at.isoformat() if approval.expires_at else None
        ),
        "reviewed_at": (
            approval.reviewed_at.isoformat() if approval.reviewed_at else None
        ),
        "created_at": (
            approval.created_at.isoformat()
            if isinstance(approval.created_at, datetime)
            else None
        ),
        "execution_enabled": False,
    }


@router.get("/pending")
def list_pending_approvals(
    limit: int = Query(default=50, ge=1, le=100),
    session: Session = Depends(get_db),
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    """List pending proposals for the authenticated Argentai owner."""
    approvals = session.scalars(
        select(ApprovalRecord)
        .where(ApprovalRecord.status == "PENDING")
        .order_by(ApprovalRecord.created_at.asc())
        .limit(limit)
    ).all()

    return {
        "status": "success",
        "count": len(approvals),
        "approvals": [_approval_payload(item) for item in approvals],
    }


@router.post("/{approval_id}/review")
def review_approval(
    approval_id: UUID,
    review: ReviewRequest,
    session: Session = Depends(get_db),
    owner: AuthenticatedUser = Depends(require_argentai_owner),
):
    """Record the owner's review; this endpoint never executes a trade."""
    try:
        approval = review_request(
            session,
            approval_id=approval_id,
            approve=review.approve,
            reviewed_by=owner.id,
            review_reason=review.review_reason,
        )
        session.commit()
    except LookupError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review request was not found.",
        ) from exc
    except ValueError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except Exception:
        session.rollback()
        raise

    return {
        "status": "success",
        "approval": _approval_payload(approval),
        "trade_created": False,
        "order_submitted": False,
        "execution_enabled": False,
    }
