from __future__ import annotations

import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from routes.applications import router as applications_router
from routes.auth import router as auth_router
from routes.company import router as company_router
from routes.jobs import recruiter_router, router as jobs_router
from routes.matches import router as matches_router
from routes.profile import router as profile_router
from routes.sync import router as sync_router

load_dotenv()

app = FastAPI(title="TrustHire AI", version="1.0.0")

frontend_env = os.getenv("FRONTEND_URL", "http://localhost:3000")
allow_origins = {
    frontend_env,
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:3001",
    "http://127.0.0.1:3001",
}

app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(allow_origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(sync_router)
app.include_router(jobs_router)
app.include_router(recruiter_router)
app.include_router(matches_router)
app.include_router(applications_router)
app.include_router(company_router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
