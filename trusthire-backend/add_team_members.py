from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from database import get_supabase_admin
from pipelines.pipeline_a import run_pipeline_a

load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")


TEAM_MEMBERS = [
    {
        "name": "Mohammed Fahad",
        "email": "fahad@demo.dev",
        "github_url": "https://github.com/mofahad",
    },
    {
        "name": "Ramcharan Suresh",
        "email": "ramcharan@demo.dev",
        "github_url": "https://github.com/Ramcharxn",
    },
]


def _find_user_id_by_email(supabase: Any, email: str) -> str | None:
    row = supabase.table("users").select("id").eq("email", email).limit(1).execute().data
    if row:
        return str(row[0]["id"])
    return None


def _create_or_get_user_id(supabase: Any, name: str, email: str) -> str:
    try:
        resp = supabase.auth.admin.create_user(
            {
                "email": email,
                "password": "password123",
                "email_confirm": True,
                "user_metadata": {"name": name},
            }
        )
        user_id = str(resp.user.id)
    except Exception as exc:
        text = str(exc).lower()
        if "already" in text or "registered" in text or "exists" in text:
            existing = _find_user_id_by_email(supabase, email)
            if existing:
                return existing
            # Fallback: enumerate auth users if app table row is missing
            users_page = supabase.auth.admin.list_users()
            for user in getattr(users_page, "users", []) or []:
                if getattr(user, "email", "").lower() == email.lower():
                    return str(user.id)
            raise RuntimeError(f"User exists in auth but no id found for {email}") from exc
        raise
    return user_id


def _upsert_user_and_profile(supabase: Any, user_id: str, email: str, github_url: str) -> None:
    supabase.table("users").upsert(
        {"id": user_id, "email": email, "role": "seeker"},
        on_conflict="id",
    ).execute()

    profile_payload = {
        "user_id": user_id,
        "github_url": github_url,
        "open_to_work": True,
        "years_of_experience": 2,
        "headline": "Masters Student | Software Engineer",
        "location": "Bloomington, IN",
        "sync_status": "pending",
        "github_connected": True,
        "work_authorization": "opt",
    }

    existing_profile = (
        supabase.table("profiles").select("id").eq("user_id", user_id).limit(1).execute().data
    )
    if existing_profile:
        supabase.table("profiles").update(profile_payload).eq("user_id", user_id).execute()
    else:
        supabase.table("profiles").insert(profile_payload).execute()


def main() -> None:
    supabase = get_supabase_admin()
    user_ids: dict[str, str] = {}

    # STEP 1: create users + profiles
    for person in TEAM_MEMBERS:
        name = person["name"]
        email = person["email"]
        github_url = person["github_url"]
        user_id = _create_or_get_user_id(supabase, name=name, email=email)
        _upsert_user_and_profile(supabase, user_id=user_id, email=email, github_url=github_url)
        user_ids[name] = user_id
        print(f"{name} user_id: {user_id}")

    # STEP 2: sequential Pipeline A sync
    for person in TEAM_MEMBERS:
        name = person["name"]
        github_url = person["github_url"]
        user_id = user_ids[name]
        print(f"Syncing {name}...")
        try:
            asyncio.run(
                run_pipeline_a(
                    user_id=user_id,
                    github_url=github_url,
                    portfolio_url="",
                    open_to_work=True,
                )
            )
            print(f"Done syncing {name}")
        except Exception as exc:
            print(f"Sync failed for {name}: {exc}")

    # STEP 3: summary
    print("All done. User IDs:")
    print(f"Mohammed Fahad: {user_ids.get('Mohammed Fahad', '')}")
    print(f"Ramcharan Suresh: {user_ids.get('Ramcharan Suresh', '')}")


if __name__ == "__main__":
    main()
