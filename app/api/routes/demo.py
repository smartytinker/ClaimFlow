"""Hosted-demo maintenance endpoint.

Enabled only when ``CRON_SECRET`` is configured. Vercel Cron calls it with
``Authorization: Bearer <CRON_SECRET>`` to restore the synthetic dataset.
"""

import hmac

from fastapi import APIRouter, Header, HTTPException, status

from app.core.config import get_settings
from app.db.bootstrap import reset_demo_data

router = APIRouter(prefix="/internal/demo", tags=["demo"], include_in_schema=False)


@router.get("/reset")
@router.post("/reset")
def reset_demo(authorization: str | None = Header(default=None)) -> dict[str, str]:
    token = get_settings().demo_reset_token
    if not token:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not Found")
    expected = f"Bearer {token}"
    if authorization is None or not hmac.compare_digest(authorization, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized"
        )
    reset_demo_data()
    return {"status": "reset"}
