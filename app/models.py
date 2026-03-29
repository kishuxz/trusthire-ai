from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field


class SignupRequest(BaseModel):
    email: EmailStr
    password: str
    role: Literal["seeker", "recruiter"]
    name: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class AuthResponse(BaseModel):
    user_id: str
    token: str
    role: Literal["seeker", "recruiter"]
    expires_at: datetime | None = None


class ProfileUpdateRequest(BaseModel):
    headline: str | None = None
    bio: str | None = None
    location: str | None = None
    skills: list[str] | None = None
    job_type: Literal["full-time", "contract", "both"] | None = None
    remote_preference: Literal["yes", "no", "flexible"] | None = None
    salary_min: int | None = None
    salary_max: int | None = None


class OpenToWorkRequest(BaseModel):
    open_to_work: bool


class ConnectProfileRequest(BaseModel):
    github_url: str | None = None
    portfolio_url: str | None = None


class SyncTriggerResponse(BaseModel):
    job_id: str
    status: Literal["queued"]


class SyncStatusResponse(BaseModel):
    status: str
    stage: str
    message: str
    progress_percent: int


class CreateJobRequest(BaseModel):
    title: str
    description: str
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    location: str | None = None
    remote: bool = False
    employment_type: str | None = None
    seniority: str | None = None
    salary_min: int | None = None
    salary_max: int | None = None


class JobCreateResponse(BaseModel):
    job_id: str
    status: Literal["matching"]


class BiasCheckRequest(BaseModel):
    jd_text: str


class BiasCheckResponse(BaseModel):
    bias_flags: list[dict[str, Any]]
    risk_level: Literal["low", "medium", "high"]


class ApplicationStatusPatch(BaseModel):
    status: Literal["shortlisted", "interview", "offer", "rejected"]
    notes: str | None = None


class CompanyCreateRequest(BaseModel):
    name: str
    website: str | None = None
    industry: str | None = None
    size: str | None = None
