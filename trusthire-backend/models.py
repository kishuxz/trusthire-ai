from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field


class AuthSignupRequest(BaseModel):
    email: EmailStr
    password: str
    role: Literal["seeker", "recruiter"]
    name: str


class AuthLoginRequest(BaseModel):
    email: EmailStr
    password: str


class AuthResponse(BaseModel):
    user_id: str
    token: str
    role: Literal["seeker", "recruiter"]


class ProfileUpdateRequest(BaseModel):
    headline: str | None = None
    bio: str | None = None
    location: str | None = None
    skills: list[str] | None = None
    job_type: Literal["full-time", "contract", "both"] | None = None
    remote_preference: Literal["yes", "no", "flexible"] | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    years_of_experience: int | None = None
    education_level: (
        Literal["high_school", "bachelors", "masters", "phd", "bootcamp", "self_taught"] | None
    ) = None
    education_field: str | None = None
    work_authorization: (
        Literal[
            "us_citizen",
            "green_card",
            "h1b",
            "opt",
            "need_sponsorship",
            "eu_citizen",
            "other",
        ]
        | None
    ) = None
    certifications: list[str] | None = None
    languages_spoken: list[str] | None = None
    linkedin_url: str | None = None


class ProfileStatusResponse(BaseModel):
    is_complete: bool
    missing_fields: list[str]
    open_to_work: bool
    last_synced_at: str | None = None


class ProfileStatsResponse(BaseModel):
    total_skills: int
    repos_synced: int
    active_matches: int
    profile_views: int


class OpenToWorkRequest(BaseModel):
    open_to_work: bool


class OpenToWorkResponse(BaseModel):
    open_to_work: bool
    updated_at: str


class ProfileConnectRequest(BaseModel):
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
    min_years_experience: int = 0
    education_required: Literal["any", "bachelors", "masters", "phd"] = "any"
    visa_sponsorship: bool = False
    work_auth_required: list[str] = Field(default_factory=lambda: ["any"])
    languages_required: list[str] = Field(default_factory=lambda: ["english"])
    clearance_required: bool = False


class JobCreateResponse(BaseModel):
    job_id: str
    status: Literal["matching"]


class BiasCheckRequest(BaseModel):
    jd_text: str


class BiasCheckResponse(BaseModel):
    bias_flags: list[dict[str, Any]]
    risk_level: Literal["low", "medium", "high"]


class ApplicationStatusPatchRequest(BaseModel):
    status: Literal["shortlisted", "interview", "offer", "rejected"]
    notes: str | None = None


class CompanyCreateRequest(BaseModel):
    name: str
    website: str | None = None
    industry: str | None = None
    size: str | None = None


class CompanyCreateResponse(BaseModel):
    company_id: str
    verified: bool
