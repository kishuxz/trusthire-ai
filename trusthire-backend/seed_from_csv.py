from __future__ import annotations

import asyncio
import csv
import os
import random
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from supabase import create_client

from database import get_supabase_admin
from utils.groq_client import groq_chat_json
from utils.qdrant_helpers import store_chunk

load_dotenv()

BASE_URL = "http://127.0.0.1:8000"
PASSWORD = "Demo1234!"

TECH_KEYWORDS = [
    "Python",
    "JavaScript",
    "TypeScript",
    "React",
    "Node.js",
    "SQL",
    "PostgreSQL",
    "Redis",
    "Docker",
    "Kubernetes",
    "AWS",
    "GCP",
    "Azure",
    "API",
    "REST",
    "GraphQL",
    "FastAPI",
    "Django",
    "Flask",
    "Go",
    "Java",
    "Kafka",
    "Spark",
    "ML",
    "AI",
    "CI/CD",
    "Microservices",
    "MongoDB",
    "Elasticsearch",
    "Terraform",
    "Linux",
]


def _csv_path() -> Path:
    here = Path(__file__).resolve().parent
    candidates = [
        here / "candidates_seed_v2.csv",
        here / "candidates.seed.v2.csv",
        here.parent / "candidates_seed_v2.csv",
        here.parent / "candidates.seed.v2.csv",
    ]
    path = next((p for p in candidates if p.exists()), None)
    if not path:
        raise FileNotFoundError(
            "Could not find candidates_seed_v2.csv or candidates.seed.v2.csv "
            "in trusthire-backend/ or claude_hackathon/."
        )
    return path


def _read_rows() -> list[dict[str, str]]:
    csv_path = _csv_path()
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    print(f"[seed] loaded {len(rows)} rows from {csv_path}")
    return rows


def _parse_yyyy_mm(value: str) -> datetime | None:
    v = (value or "").strip()
    if not v:
        return None
    try:
        return datetime.strptime(v, "%Y-%m")
    except ValueError:
        return None


def _calc_years(date_joined: str, date_ended: str) -> int:
    start = _parse_yyyy_mm(date_joined)
    if not start:
        return 0
    end = _parse_yyyy_mm(date_ended) or datetime.utcnow()
    months = (end.year - start.year) * 12 + (end.month - start.month)
    months = max(0, months)
    return int(round(months / 12.0))


def _parse_education_level(education: str) -> str:
    text = (education or "").lower()
    if "ph.d" in text or "phd" in text:
        return "phd"
    if "m.s." in text or "m.tech" in text or "master" in text:
        return "masters"
    if "b.s." in text or "b.tech" in text or "bachelor" in text:
        return "bachelors"
    return "bachelors"


def _extract_education_field(education: str) -> str:
    # Keep field + institution (example target: "Computer Science, UC Irvine")
    text = (education or "").strip()
    text = re.sub(
        r"^\s*(B\.S\.|B\.Tech|Bachelor(?:'s)?|M\.S\.|M\.Tech|Master(?:'s)?|Ph\.D\.?|PhD)\s*",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()
    return text


def extract_tech(text: str) -> list[str]:
    body = (text or "").lower()
    found: list[str] = []
    for keyword in TECH_KEYWORDS:
        pattern = r"\b" + re.escape(keyword.lower()) + r"\b"
        if re.search(pattern, body):
            found.append(keyword)
    return found


def _signup_or_login(email: str, password: str, name: str) -> dict | None:
    # Use public client (not admin) to avoid "User not allowed" error
    supabase_public = create_client(
        os.getenv("SUPABASE_URL"),
        os.getenv("SUPABASE_ANON_KEY")
    )
    
    # Try signup with public client
    try:
        resp = supabase_public.auth.sign_up({
            "email": email,
            "password": password,
            "options": {"data": {"name": name}}
        })
        if resp.user:
            user_id = resp.user.id
            # Get token
            session = supabase_public.auth.sign_in_with_password({
                "email": email,
                "password": password
            })
            return {
                "user_id": user_id,
                "token": session.session.access_token
            }
    except Exception as e:
        if "already registered" in str(e) or "already exists" in str(e):
            pass  # fall through to login
        else:
            print(f"[seed] signup error for {email}: {e}")
    
    # Try login
    try:
        supabase_public = create_client(
            os.getenv("SUPABASE_URL"),
            os.getenv("SUPABASE_ANON_KEY")
        )
        session = supabase_public.auth.sign_in_with_password({
            "email": email,
            "password": password
        })
        admin = get_supabase_admin()
        user_row = admin.table("users").select("id").eq("email", email).limit(1).execute()
        user_id = user_row.data[0]["id"] if user_row.data else session.user.id
        return {
            "user_id": user_id,
            "token": session.session.access_token
        }
    except Exception as e:
        print(f"[seed] login failed for {email}: {e}")
        return None


async def _generate_achievement_bullets(
    company_name: str, job_title: str, role_description: str
) -> list[str]:
    prompt = f"""Convert this job experience into exactly 3 resume achievement bullets:

Company: {company_name}
Role: {job_title}
Description: {role_description}

Rules:
- Start each bullet with action verb: Built/Developed/Implemented/Designed/
  Engineered/Deployed/Optimized/Reduced/Improved/Automated/Integrated/Led
- Include specific technology from the description
- Include metric if present, otherwise concrete outcome
- Keep each bullet under 25 words
- XYZ format: Accomplished X as measured by Y by doing Z

Return this JSON:
{{
  "achievement_bullets": [
    "bullet 1",
    "bullet 2",
    "bullet 3"
  ]
}}"""
    try:
        result_any = await groq_chat_json(
            system=(
                "You are a resume writer. Convert job descriptions into "
                "3 resume bullets in XYZ format. Return ONLY valid JSON."
            ),
            user=prompt,
            model="llama-3.3-70b-versatile",
            temperature=0.2,
        )
        if isinstance(result_any, dict):
            bullets = result_any.get("achievement_bullets", [])
            if isinstance(bullets, list) and bullets:
                return [str(b).strip() for b in bullets[:3] if str(b).strip()]
    except Exception as exc:
        print(f"[seed] Groq bullet generation failed: {exc}")

    tech = extract_tech(role_description)
    tech_label = ", ".join(tech[:2]) if tech else "modern stack"
    fallback = [
        f"Built core services with {tech_label}, delivering measurable improvements to production workflows",
        f"Implemented scalable features using {tech_label}, improving reliability and maintainability for the team",
        f"Optimized delivery pipeline with {tech_label}, accelerating releases and improving system outcomes",
    ]
    return fallback


def main() -> None:
    rows = _read_rows()
    supabase = get_supabase_admin()

    for row in rows:
        name = (row.get("name") or "").strip()
        email = (row.get("email") or "").strip()
        if not name or not email:
            print(f"[seed] skipping malformed row: {row}")
            continue

        auth_payload = _signup_or_login(email=email, password=PASSWORD, name=name)
        if auth_payload is None:
            print(f"[seed] SKIP {name} — auth failed")
            continue
        user_id = str(auth_payload["user_id"])

        supabase.table("profiles").update({"open_to_work": True}).eq("user_id", user_id).execute()

        years = _calc_years(row.get("date_joined", ""), row.get("date_ended", ""))
        education_level = _parse_education_level(row.get("education", ""))
        education_field = _extract_education_field(row.get("education", ""))

        role_description = (row.get("role_description") or "").strip()
        company_name = (row.get("company_name") or "").strip()
        job_title = (row.get("job_title") or "").strip()
        work_authorization = str(row.get("work_authorization") or "us_citizen").strip().lower()
        if work_authorization not in {
            "us_citizen",
            "green_card",
            "h1b",
            "opt",
            "need_sponsorship",
            "eu_citizen",
            "other",
        }:
            work_authorization = "us_citizen"
        sponsorship_needed = work_authorization in {"h1b", "opt", "need_sponsorship", "eu_citizen"}
        disability_status = random.choice(["no", "no", "no", "no", "prefer_not_to_say", "yes"])
        veteran_status = random.choice(
            [
                "not_a_veteran",
                "not_a_veteran",
                "not_a_veteran",
                "not_a_veteran",
                "veteran",
                "prefer_not_to_say",
            ]
        )

        supabase.table("profiles").update(
            {
                "years_of_experience": years,
                "education_level": education_level,
                "education_field": education_field,
                "headline": job_title,
                "work_authorization": work_authorization,
                "sponsorship_needed": sponsorship_needed,
                "disability_status": disability_status,
                "veteran_status": veteran_status,
                "bio": role_description,
            }
        ).eq("user_id", user_id).execute()

        bullets = asyncio.run(_generate_achievement_bullets(company_name, job_title, role_description))
        work_experience = [
            {
                "company": row.get("company_name", ""),
                "role": row.get("job_title", ""),
                "start_date": row.get("date_joined", ""),
                "end_date": row.get("date_ended", ""),
                "description": row.get("role_description", ""),
                "achievement_bullets": bullets,
            }
        ]
        supabase.table("profiles").update(
            {
                "work_experience": work_experience
            }
        ).eq("user_id", user_id).execute()
        chunk = {
            "project_name": f"{company_name} — {job_title}".strip(" —"),
            "tech_stack": extract_tech(role_description),
            "skills_demonstrated": extract_tech(role_description),
            "problem_solved": role_description,
            "impact_metrics": None,
            "source": "manual",
            "achievement_bullets": bullets,
        }

        qdrant_id = store_chunk(chunk=chunk, user_id=user_id, open_to_work=True)
        supabase.table("profile_chunks").insert(
            {
                "user_id": user_id,
                "project_name": chunk["project_name"],
                "description": role_description,
                "tech_stack": chunk["tech_stack"],
                "skills_demonstrated": chunk["skills_demonstrated"],
                "impact_metrics": chunk["impact_metrics"],
                "problem_solved": chunk["problem_solved"],
                "source": chunk["source"],
                "achievement_bullets": chunk["achievement_bullets"],
                "qdrant_id": qdrant_id or None,
            }
        ).execute()

        print(f"[seed] {name} — {years}yrs — {education_level} — {len(bullets)} bullets")
        time.sleep(2)

    # Explicit override for kishuxz profile
    supabase.table("profiles").update(
        {
            "work_authorization": "opt",
            "sponsorship_needed": True,
            "disability_status": "no",
            "veteran_status": "not_a_veteran",
        }
    ).eq("user_id", "183dcae1-b991-475f-bdef-1ea768182fbe").execute()
    supabase.table("profiles").update(
        {
            "work_authorization": "need_sponsorship",
            "sponsorship_needed": True,
            "disability_status": "no",
            "veteran_status": "not_a_veteran",
        }
    ).eq("user_id", "4ca32c78-3275-48f1-8b94-16cc7fd13769").execute()
    supabase.table("profiles").update(
        {
            "work_authorization": "us_citizen",
            "sponsorship_needed": False,
            "disability_status": "no",
            "veteran_status": "veteran",
        }
    ).eq("user_id", "8d61b339-0c82-4134-b20e-a3ceffe9486c").execute()
    print("[seed] updated kishuxz/karpathy/tiangolo profile override values")


if __name__ == "__main__":
    main()
