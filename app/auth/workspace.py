"""Authenticated Argentai Command Centre workspace page."""

import json
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(tags=["Workspace"])
_PAGE_PATH = Path(__file__).with_name("workspace.html")


@router.get("/workspace", response_class=HTMLResponse, include_in_schema=False)
async def command_centre_page() -> HTMLResponse:
    """Serve the Command Centre shell; the browser verifies the Neon session."""
    from app.core.config import settings

    auth_url = settings.neon_auth_base_url.strip()
    if not auth_url:
        return HTMLResponse(
            content="Neon Auth is not configured for this environment.",
            status_code=503,
        )
    page = _PAGE_PATH.read_text(encoding="utf-8")
    page = page.replace("__AUTH_BASE_URL__", json.dumps(auth_url))
    return HTMLResponse(content=page, headers={"Cache-Control": "no-store"})
