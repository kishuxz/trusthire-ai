from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from gotrue.errors import AuthApiError

from database import get_supabase_admin, get_supabase_anon
from dependencies import get_current_user
from models import AuthLoginRequest, AuthResponse, AuthSignupRequest

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/signup", response_model=AuthResponse)
async def signup(body: AuthSignupRequest) -> AuthResponse:
    supa_admin = get_supabase_admin()
    supa_anon = get_supabase_anon()
    try:
        created = supa_admin.auth.admin.create_user(
            {"email": body.email, "password": body.password, "email_confirm": True}
        )
    except AuthApiError as exc:
        if "already been registered" in str(exc).lower():
            raise HTTPException(status_code=409, detail="email_exists") from exc
        raise HTTPException(status_code=400, detail=f"signup_failed: {exc}") from exc
    if not created.user:
        raise HTTPException(400, "Failed to create auth user")
    user_id = created.user.id
    try:
        supa_admin.table("users").upsert({"id": user_id, "email": body.email, "role": body.role}).execute()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"users_insert_failed: {exc}") from exc

    # Ensure a profile row exists for every new account.
    try:
        supa_admin.table("profiles").upsert({"user_id": user_id, "headline": body.name or ""}).execute()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"profile_create_failed: {exc}") from exc

    try:
        sign_in = supa_anon.auth.sign_in_with_password({"email": body.email, "password": body.password})
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"signin_after_signup_failed: {exc}") from exc
    token = sign_in.session.access_token if sign_in.session else ""
    if not token:
        raise HTTPException(status_code=401, detail="signin_after_signup_failed: missing session token")
    return AuthResponse(user_id=user_id, token=token, role=body.role)


@router.post("/login", response_model=AuthResponse)
async def login(body: AuthLoginRequest) -> AuthResponse:
    supa_anon = get_supabase_anon()
    supa_admin = get_supabase_admin()
    try:
        auth = supa_anon.auth.sign_in_with_password({"email": body.email, "password": body.password})
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"login_failed: {exc}") from exc
    if not auth.user or not auth.session:
        raise HTTPException(401, "Invalid credentials")
    user = supa_admin.table("users").select("id, role").eq("id", auth.user.id).limit(1).execute().data
    if not user:
        # Recover if users table row was not created previously.
        supa_admin.table("users").upsert({"id": auth.user.id, "email": body.email, "role": "seeker"}).execute()
        role = "seeker"
    else:
        role = user[0].get("role", "seeker")
    return AuthResponse(user_id=auth.user.id, token=auth.session.access_token, role=role)


@router.post("/logout")
async def logout(current_user=Depends(get_current_user)) -> dict[str, str]:
    _ = current_user
    return {"status": "ok", "message": "logged_out"}
