from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException

from database import get_supabase_admin
from dependencies import get_current_user
from models import CompanyCreateRequest, CompanyCreateResponse

router = APIRouter(prefix="/api/company", tags=["company"])


def _require_recruiter(user: dict[str, Any]) -> None:
    if user.get("role") != "recruiter":
        raise HTTPException(status_code=403, detail="recruiter role required")


@router.post("/create", response_model=CompanyCreateResponse)
async def create_company(
    body: CompanyCreateRequest, current_user: dict[str, Any] = Depends(get_current_user)
) -> CompanyCreateResponse:
    _require_recruiter(current_user)
    supa = get_supabase_admin()
    domain = urlparse(body.website).netloc.replace("www.", "") if body.website else ""
    email_domain = current_user["email"].split("@")[-1]
    verified = bool(domain and domain.endswith(email_domain))
    row = (
        supa.table("companies")
        .insert(
            {
                "name": body.name,
                "website": body.website,
                "industry": body.industry,
                "size": body.size,
                "domain": domain,
                "verified": verified,
            }
        )
        .execute()
        .data
    )[0]
    return CompanyCreateResponse(company_id=row["id"], verified=verified)

