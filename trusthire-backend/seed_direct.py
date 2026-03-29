from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

import httpx
from dotenv import load_dotenv

from database import get_supabase_admin, get_supabase_anon
from utils.qdrant_helpers import store_chunk

load_dotenv()

BASE_URL = "http://127.0.0.1:8000"
PASSWORD = "Demo1234!"


SEED_USERS: list[dict[str, Any]] = [
    {
        "email": "seeker1@demo.dev",
        "name": "Jordan Lee",
        "headline": "ML Engineer",
        "years_of_experience": 5,
        "education_level": "masters",
        "education_field": "Computer Science",
        "work_authorization": "us_citizen",
        "certifications": ["AWS Solutions Architect"],
        "chunks": [
            {
                "project_name": "transformer-from-scratch",
                "tech_stack": ["PyTorch", "Python", "CUDA", "NumPy"],
                "skills_demonstrated": [
                    "deep learning",
                    "transformers",
                    "GPU optimization",
                    "model training",
                ],
                "problem_solved": "Built GPT-style transformer from scratch, trained on Wikipedia corpus",
                "impact_metrics": "Achieved 92% accuracy on benchmark, 3x faster than baseline",
                "source": "github",
            },
            {
                "project_name": "mlops-pipeline",
                "tech_stack": ["Python", "Docker", "Kubernetes", "MLflow", "AWS"],
                "skills_demonstrated": ["MLOps", "model deployment", "CI/CD", "containerization"],
                "problem_solved": "End-to-end ML pipeline with automated retraining and A/B testing",
                "impact_metrics": "Reduced model deployment time from 2 weeks to 4 hours",
                "source": "github",
            },
            {
                "project_name": "rag-system",
                "tech_stack": ["Python", "LangChain", "Qdrant", "FastAPI", "OpenAI"],
                "skills_demonstrated": ["RAG", "vector search", "LLMs", "API development"],
                "problem_solved": "Production RAG system for enterprise document Q&A",
                "impact_metrics": "Serving 10K queries/day with 95% relevance score",
                "source": "github",
            },
        ],
    },
    {
        "email": "seeker2@demo.dev",
        "name": "Priya Sharma",
        "headline": "Full Stack Engineer",
        "years_of_experience": 4,
        "education_level": "bachelors",
        "education_field": "Software Engineering",
        "work_authorization": "h1b",
        "certifications": [],
        "chunks": [
            {
                "project_name": "nextjs-saas-boilerplate",
                "tech_stack": ["Next.js", "React", "TypeScript", "Tailwind", "Supabase"],
                "skills_demonstrated": [
                    "full-stack development",
                    "authentication",
                    "database design",
                    "UI/UX",
                ],
                "problem_solved": "Production-ready SaaS starter with auth, billing, and dashboard",
                "impact_metrics": "Used by 500+ developers, 1.2K GitHub stars",
                "source": "github",
            },
            {
                "project_name": "fastapi-microservices",
                "tech_stack": ["FastAPI", "Python", "PostgreSQL", "Redis", "Docker"],
                "skills_demonstrated": ["REST API design", "microservices", "async Python", "caching"],
                "problem_solved": "Microservices architecture for e-commerce platform",
                "impact_metrics": "Handles 50K requests/day, 99.9% uptime",
                "source": "github",
            },
            {
                "project_name": "realtime-dashboard",
                "tech_stack": ["React", "WebSockets", "Node.js", "PostgreSQL", "Chart.js"],
                "skills_demonstrated": [
                    "real-time systems",
                    "data visualization",
                    "frontend development",
                ],
                "problem_solved": "Live analytics dashboard for operations team",
                "impact_metrics": "Reduced reporting lag from 24h to real-time",
                "source": "github",
            },
        ],
    },
    {
        "email": "seeker3@demo.dev",
        "name": "Marcus Chen",
        "headline": "Backend / DevOps Engineer",
        "years_of_experience": 7,
        "education_level": "bachelors",
        "education_field": "Computer Science",
        "work_authorization": "us_citizen",
        "certifications": ["Kubernetes Administrator (CKA)", "AWS DevOps Engineer"],
        "chunks": [
            {
                "project_name": "k8s-autoscaler",
                "tech_stack": ["Kubernetes", "Go", "Prometheus", "Grafana", "AWS EKS"],
                "skills_demonstrated": ["Kubernetes", "infrastructure", "monitoring", "Go programming"],
                "problem_solved": "Custom autoscaler based on business metrics, not just CPU",
                "impact_metrics": "Reduced cloud costs by 40%, handles 10x traffic spikes",
                "source": "github",
            },
            {
                "project_name": "distributed-cache",
                "tech_stack": ["Python", "Redis", "Consistent hashing", "Docker"],
                "skills_demonstrated": ["distributed systems", "caching", "system design"],
                "problem_solved": "Distributed caching layer for high-traffic API",
                "impact_metrics": "Cut database load by 70%, sub-1ms cache hits",
                "source": "github",
            },
            {
                "project_name": "event-streaming",
                "tech_stack": ["Apache Kafka", "Python", "PostgreSQL", "Docker"],
                "skills_demonstrated": ["event-driven architecture", "streaming", "data pipelines"],
                "problem_solved": "Real-time event streaming for audit logs and analytics",
                "impact_metrics": "Processing 1M events/day with zero message loss",
                "source": "github",
            },
        ],
    },
    {
        "email": "seeker4@demo.dev",
        "name": "Sofia Martinez",
        "headline": "Frontend Engineer",
        "years_of_experience": 3,
        "education_level": "bachelors",
        "education_field": "Graphic Design",
        "work_authorization": "eu_citizen",
        "certifications": [],
        "chunks": [
            {
                "project_name": "design-system",
                "tech_stack": ["React", "TypeScript", "Storybook", "CSS", "Figma"],
                "skills_demonstrated": [
                    "component libraries",
                    "design systems",
                    "TypeScript",
                    "accessibility",
                ],
                "problem_solved": "Company-wide design system used across 8 products",
                "impact_metrics": "Reduced UI development time by 60% across teams",
                "source": "github",
            },
            {
                "project_name": "data-viz-dashboard",
                "tech_stack": ["React", "D3.js", "Python", "FastAPI"],
                "skills_demonstrated": ["data visualization", "React", "basic Python", "API integration"],
                "problem_solved": "Interactive charts for business intelligence reporting",
                "impact_metrics": "Used daily by 200 analysts",
                "source": "github",
            },
            {
                "project_name": "portfolio-site",
                "tech_stack": ["Next.js", "Tailwind", "Vercel"],
                "skills_demonstrated": ["Next.js", "CSS", "deployment"],
                "problem_solved": "Personal portfolio and blog",
                "impact_metrics": None,
                "source": "github",
            },
        ],
    },
    {
        "email": "seeker5@demo.dev",
        "name": "Kwame Asante",
        "headline": "Junior Developer",
        "years_of_experience": 1,
        "education_level": "bootcamp",
        "education_field": "Web Development",
        "work_authorization": "need_sponsorship",
        "certifications": [],
        "chunks": [
            {
                "project_name": "todo-app",
                "tech_stack": ["JavaScript", "HTML", "CSS", "localStorage"],
                "skills_demonstrated": ["JavaScript basics", "DOM manipulation", "CSS"],
                "problem_solved": "Simple todo list with local storage",
                "impact_metrics": None,
                "source": "github",
            },
            {
                "project_name": "weather-app",
                "tech_stack": ["React", "OpenWeather API", "CSS"],
                "skills_demonstrated": ["React basics", "API calls", "basic frontend"],
                "problem_solved": "Weather lookup app using public API",
                "impact_metrics": None,
                "source": "github",
            },
        ],
    },
]


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def signup_or_login(
    supabase_anon: Any, supabase_admin: Any, email: str, password: str, name: str
) -> dict[str, Any] | None:
    created_user_id: str | None = None
    try:
        signup_res = supabase_anon.auth.sign_up({"email": email, "password": password})
        if getattr(signup_res, "user", None):
            created_user_id = signup_res.user.id
    except Exception:
        created_user_id = None

    if created_user_id:
        # Mirror behavior of /api/auth/signup route to ensure app tables are ready.
        supabase_admin.table("users").upsert(
            {"id": created_user_id, "email": email, "role": "seeker"},
            on_conflict="id",
        ).execute()
        existing_profile = (
            supabase_admin.table("profiles")
            .select("id")
            .eq("user_id", created_user_id)
            .limit(1)
            .execute()
            .data
        )
        if not existing_profile:
            supabase_admin.table("profiles").insert({"user_id": created_user_id, "headline": name}).execute()

    for attempt in range(2):
        try:
            auth = supabase_anon.auth.sign_in_with_password({"email": email, "password": password})
            if not getattr(auth, "user", None) or not getattr(auth, "session", None):
                print(f"[seed_direct] login failed for {email}: no session returned")
                return None
            user_id = auth.user.id
            token = auth.session.access_token
            # Backfill users/profiles rows for accounts that pre-existed outside app signup.
            supabase_admin.table("users").upsert(
                {"id": user_id, "email": email, "role": "seeker"},
                on_conflict="id",
            ).execute()
            existing_profile = (
                supabase_admin.table("profiles")
                .select("id")
                .eq("user_id", user_id)
                .limit(1)
                .execute()
                .data
            )
            if not existing_profile:
                supabase_admin.table("profiles").insert({"user_id": user_id, "headline": name}).execute()
            return {"user_id": user_id, "token": token, "role": "seeker"}
        except httpx.ReadError as exc:
            print(f"[seed_direct] login ReadError for {email} attempt={attempt + 1}/2: {exc}")
            if attempt == 0:
                time.sleep(2)
                continue
            return None
        except Exception as exc:
            print(f"[seed_direct] login exception for {email}: {exc}")
            return None
    return None


def main() -> None:
    supabase = get_supabase_admin()
    supabase_anon = get_supabase_anon()
    total_chunks = 0
    seeded_users = 0

    with httpx.Client(base_url=BASE_URL, timeout=30.0) as client:
        for user in SEED_USERS:
            email = user["email"]
            name = user["name"]
            print(f"[seed_direct] auth seeker {email}")
            auth = signup_or_login(supabase_anon, supabase, email, PASSWORD, name)
            if auth is None:
                print(f"[seed_direct] warning: skipping {email} due to signup/login failure")
                continue
            token = str(auth.get("token", ""))
            user_id = str(auth.get("user_id", ""))
            if not token or not user_id:
                print(f"[seed_direct] skipping {email}: auth failed")
                continue

            print(f"[seed_direct] set open_to_work=True for {email}")
            otw_resp = client.patch(
                "/api/profile/open-to-work",
                headers=auth_headers(token),
                json={"open_to_work": True},
            )
            otw_resp.raise_for_status()

            print(f"[seed_direct] update profile headline for {email}")
            client.patch(
                "/api/profile/update",
                headers=auth_headers(token),
                json={
                    "headline": user.get("headline"),
                    "years_of_experience": user.get("years_of_experience"),
                    "education_level": user.get("education_level"),
                    "education_field": user.get("education_field"),
                    "work_authorization": user.get("work_authorization"),
                    "certifications": user.get("certifications", []),
                },
            )

            user_chunk_count = 0
            for chunk in user["chunks"]:
                qdrant_id = store_chunk(chunk, user_id=user_id, open_to_work=True)
                if not qdrant_id:
                    continue
                supabase.table("profile_chunks").insert(
                    {
                        "user_id": user_id,
                        "project_name": chunk.get("project_name"),
                        "description": chunk.get("problem_solved"),
                        "tech_stack": chunk.get("tech_stack", []),
                        "skills_demonstrated": chunk.get("skills_demonstrated", []),
                        "impact_metrics": chunk.get("impact_metrics"),
                        "problem_solved": chunk.get("problem_solved"),
                        "source": chunk.get("source", "github"),
                        "qdrant_id": qdrant_id,
                    }
                ).execute()
                user_chunk_count += 1
                total_chunks += 1

            supabase.table("profiles").update(
                {
                    "last_synced_at": datetime.now(timezone.utc).isoformat(),
                    "sync_status": "complete",
                    "open_to_work": True,
                }
            ).eq("user_id", user_id).execute()

            seeded_users += 1
            print(f"[seed_direct] seeded {user_chunk_count} chunks for {email} ({name})")

    print(f"Seeded {total_chunks} chunks for {seeded_users} users. Qdrant and Supabase updated.")


if __name__ == "__main__":
    main()
