from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

BASE_URL = "http://127.0.0.1:8000"
SEEKER_PASSWORD = "test123456"
RECRUITER_EMAIL = "recruiter@company.com"
RECRUITER_PASSWORD = "test123456"

GITHUB_URLS = [
    "https://github.com/karpathy",
    "https://github.com/tiangolo",
    "https://github.com/eriklindernoren",
    "https://github.com/donnemartin",
    "https://github.com/vinta",
    "https://github.com/yangshun",
    "https://github.com/kennethreitz",
    "https://github.com/jwasham",
    "https://github.com/nicowillis",
    "https://github.com/kishuxz",
]


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def _seeker_email(idx: int) -> str:
    return f"demo.seeker{idx + 1}@trusthire.dev"


def _seeker_name(idx: int) -> str:
    return f"Demo Seeker {idx + 1}"


async def _signup_or_login(
    client: httpx.AsyncClient, email: str, password: str, role: str, name: str
) -> dict[str, Any]:
    signup_payload = {"email": email, "password": password, "role": role, "name": name}
    try:
        print(f"[auth] signup attempt email={email}")
        resp = await client.post("/api/auth/signup", json=signup_payload)
        if resp.status_code < 400:
            data = resp.json()
            print(f"[auth] signup success email={email} user_id={data.get('user_id')}")
            return data
        print(f"[auth] signup failed email={email} status={resp.status_code} body={resp.text}")
    except Exception as exc:
        print(f"[auth] signup exception email={email}: {exc}")

    print(f"[auth] fallback login email={email}")
    login_resp = await client.post("/api/auth/login", json={"email": email, "password": password})
    login_resp.raise_for_status()
    data = login_resp.json()
    print(f"[auth] login success email={email} user_id={data.get('user_id')}")
    return data


async def _poll_sync_status(client: httpx.AsyncClient, job_id: str, timeout_sec: int = 300) -> dict[str, Any]:
    start = time.monotonic()
    while True:
        resp = await client.get(f"/api/sync/status/{job_id}")
        resp.raise_for_status()
        data = resp.json()
        status = str(data.get("status", "unknown"))
        stage = str(data.get("stage", "pending"))
        pct = int(data.get("progress_percent", 0))
        msg = str(data.get("message", ""))
        print(f"[sync] job_id={job_id} status={status} stage={stage} pct={pct} msg={msg}")
        if status in {"complete", "error"}:
            return data
        if (time.monotonic() - start) > timeout_sec:
            print(f"[sync] WARNING: polling timed out for job_id={job_id} after {timeout_sec}s")
            return {"status": "timeout", "stage": stage, "message": "Polling timed out", "progress_percent": pct}
        await asyncio.sleep(4)


async def _poll_match_status(
    client: httpx.AsyncClient, token: str, job_id: str, timeout_sec: int = 180
) -> dict[str, Any]:
    start = time.monotonic()
    while True:
        resp = await client.get(f"/api/jobs/{job_id}/status", headers=_headers(token))
        resp.raise_for_status()
        data = resp.json()
        match_status = str(data.get("match_status", "pending"))
        found = int(data.get("candidates_found", 0))
        print(f"[match] job_id={job_id} match_status={match_status} candidates_found={found}")
        if match_status in {"complete", "error"}:
            return data
        if (time.monotonic() - start) > timeout_sec:
            raise TimeoutError(f"Match polling timed out for job_id={job_id}")
        await asyncio.sleep(5)


def _realistic_job_description() -> str:
    return (
        "We are hiring a Senior Full-Stack + ML Engineer to build production-grade AI features in a "
        "high-growth B2B SaaS product.\n\n"
        "You will own end-to-end delivery: design APIs, build React/TypeScript experiences, implement "
        "Python services, and productionize ML/NLP workflows for matching and ranking systems. You will "
        "work closely with product and recruiting teams to improve candidate-job matching quality, "
        "explainability, and fairness.\n\n"
        "Responsibilities:\n"
        "- Build scalable backend services with Python (FastAPI) and PostgreSQL\n"
        "- Develop modern frontend interfaces with React and TypeScript\n"
        "- Design and optimize vector search and retrieval pipelines (Qdrant)\n"
        "- Implement model inference workflows and LLM integrations\n"
        "- Improve ranking quality with offline/online evaluation metrics\n"
        "- Own observability, reliability, and performance tuning in production\n\n"
        "Must-have:\n"
        "- 5+ years in full-stack engineering\n"
        "- Strong Python, TypeScript, SQL, and API design experience\n"
        "- Hands-on experience with ML systems, embeddings, and model serving\n"
        "- Experience shipping production systems on cloud infrastructure\n\n"
        "Nice-to-have:\n"
        "- Experience with LangGraph, Redis queues, and prompt engineering\n"
        "- Knowledge of hiring tech or recommendation systems\n"
        "- Familiarity with bias/fairness evaluation for ML outputs"
    )


def _print_ranked_table(matches: list[dict[str, Any]]) -> None:
    print("\n=== Ranked Matches ===")
    if not matches:
        print("No matches returned.")
        return
    print(f"{'Rank':<6}{'Name':<22}{'Score':<8}{'Band':<10}{'Top Skills':<40}{'Gaps'}")
    for idx, m in enumerate(matches, start=1):
        user_id = str(m.get("user_id", "unknown"))
        name = user_id[:18]
        score = m.get("final_score", m.get("overall_score", 0))
        band = m.get("band", "")
        skill_evidence = m.get("skill_evidence", []) or []
        skills = [str(s.get("skill", "")) for s in skill_evidence if isinstance(s, dict) and s.get("skill")]
        gaps = m.get("gaps", []) or []
        top_skills = ", ".join(skills[:3]) if skills else "-"
        gap_text = ", ".join(str(g) for g in gaps[:3]) if gaps else "-"
        print(f"{idx:<6}{name:<22}{str(score):<8}{str(band):<10}{top_skills:<40}{gap_text}")


async def main() -> None:
    print(f"[seed] starting with BASE_URL={BASE_URL}")
    timeout = httpx.Timeout(30.0, connect=10.0)
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=timeout) as client:
        sync_results: list[tuple[str, str]] = []

        for idx, gh_url in enumerate(GITHUB_URLS):
            email = _seeker_email(idx)
            name = _seeker_name(idx)
            print(f"\n[seed] ===== Seeker {idx + 1}/10 email={email} github={gh_url} =====")
            auth = await _signup_or_login(client, email, SEEKER_PASSWORD, "seeker", name)
            token = str(auth.get("token", ""))
            user_id = str(auth.get("user_id", ""))
            if not token:
                print(f"[seed] missing token for {email}; skipping")
                continue

            connect_payload = {"github_url": gh_url}
            print(f"[seed] connecting profile source for user_id={user_id}")
            connect_resp = await client.post("/api/profile/connect", headers=_headers(token), json=connect_payload)
            connect_resp.raise_for_status()

            print(f"[seed] setting open_to_work=True for user_id={user_id}")
            otw_resp = await client.patch(
                "/api/profile/open-to-work",
                headers=_headers(token),
                json={"open_to_work": True},
            )
            otw_resp.raise_for_status()

            print(f"[seed] triggering sync for user_id={user_id}")
            trigger_resp = await client.post("/api/sync/trigger", headers=_headers(token), json={})
            trigger_resp.raise_for_status()
            trigger_data = trigger_resp.json()
            job_id = str(trigger_data.get("job_id", ""))
            print(f"[seed] sync queued job_id={job_id}")
            if not job_id:
                continue

            final_sync = await _poll_sync_status(client, job_id, timeout_sec=300)
            sync_results.append((email, str(final_sync.get("status", "unknown"))))
            print(f"[seed] sync finished email={email} status={final_sync.get('status')}")

        print("\n[seed] ===== Sync Summary =====")
        for email, status in sync_results:
            print(f"[seed] {email}: {status}")

        print("\n[seed] logging in recruiter")
        recruiter_auth = await _signup_or_login(
            client,
            RECRUITER_EMAIL,
            RECRUITER_PASSWORD,
            "recruiter",
            "Recruiter Demo",
        )
        recruiter_token = str(recruiter_auth.get("token", ""))
        if not recruiter_token:
            raise RuntimeError("Recruiter auth failed: missing token")

        job_payload = {
            "title": "Senior Full-Stack + ML Engineer",
            "description": _realistic_job_description(),
            "required_skills": [
                "Python",
                "FastAPI",
                "TypeScript",
                "React",
                "PostgreSQL",
                "Machine Learning",
                "LLM Integration",
                "Vector Search",
            ],
            "preferred_skills": ["LangGraph", "Redis", "MLOps", "Docker", "Kubernetes"],
            "location": "Remote (US)",
            "remote": True,
            "employment_type": "full-time",
            "seniority": "senior",
            "salary_min": 150000,
            "salary_max": 220000,
        }

        print("[seed] creating recruiter job")
        create_job_resp = await client.post("/api/jobs/create", headers=_headers(recruiter_token), json=job_payload)
        create_job_resp.raise_for_status()
        create_job_data = create_job_resp.json()
        job_id = str(create_job_data.get("job_id", ""))
        print(f"[seed] job created job_id={job_id} status={create_job_data.get('status')}")
        if not job_id:
            raise RuntimeError("jobs/create returned no job_id")

        await _poll_match_status(client, recruiter_token, job_id, timeout_sec=180)

        print("[seed] fetching ranked matches")
        matches_resp = await client.get(
            f"/api/jobs/{job_id}/matches",
            headers=_headers(recruiter_token),
            params={"sort": "score"},
        )
        matches_resp.raise_for_status()
        matches = matches_resp.json()
        _print_ranked_table(matches if isinstance(matches, list) else [])

    print("\n[seed] done")


if __name__ == "__main__":
    asyncio.run(main())
