from __future__ import annotations

from typing import Any

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from database import get_supabase_admin

security = HTTPBearer()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> dict[str, Any]:
    token = (credentials.credentials or "").strip()
    if not token:
        raise HTTPException(status_code=401, detail="Missing bearer token")
    supa = get_supabase_admin()

    try:
        user_info = supa.auth.get_user(token)
        if not user_info or not user_info.user:
            raise HTTPException(status_code=401, detail="Invalid token")

        user_id = user_info.user.id
        rows = (
            supa.table("users")
            .select("*")
            .eq("id", user_id)
            .limit(1)
            .execute()
            .data
        )
        if not rows:
            raise HTTPException(status_code=401, detail="User not found")
        row = rows[0]
        return {
            **row,
            "id": row.get("id", user_id),
            "user_id": row.get("id", user_id),
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"auth_validation_failed: {exc}") from exc
