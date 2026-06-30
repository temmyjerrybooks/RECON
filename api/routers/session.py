"""Session router — who am I. The portal calls this on load to learn the
principal's role, org, and current engagement (drives nav + the auth bar), and to
obtain the session's CSRF token for state-changing requests."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from ..auth import AuthContext
from ..deps import authenticate
from ..schemas import SessionInfoOut

router = APIRouter(prefix="/api/session", tags=["session"])


@router.get("/me", response_model=SessionInfoOut)
async def me(ctx: AuthContext = Depends(authenticate)) -> SessionInfoOut:
    p = ctx.principal
    return SessionInfoOut(
        display_name=p.display_name,
        role=p.role,  # type: ignore[arg-type]
        organization_id=p.organization_id,
        engagement_id=p.engagement_id,
        csrf_token=ctx.csrf_token,
    )
