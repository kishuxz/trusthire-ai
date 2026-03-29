from __future__ import annotations

from typing import Any, Literal, TypedDict


class TrustHireState(TypedDict, total=False):
    user_id: str
    github_url: str
    portfolio_url: str
    raw_repos: list[dict[str, Any]]
    raw_portfolio: str
    parsed_chunks: list[dict[str, Any]]
    embeddings_stored: bool
    sync_status: Literal["pending", "fetching", "parsing", "embedding", "complete", "error"]
    error_message: str | None
    job_id: str
    jd_text: str
    required_skills: list[str]
    preferred_skills: list[str]
    ats_keywords: list[str]
    seniority_level: str
    jd_embedding: list[float]
    candidate_chunks: list[dict[str, Any]]
    aggregated_candidates: list[dict[str, Any]]
    scored_candidates: list[dict[str, Any]]
    explainability_cards: list[dict[str, Any]]
    bias_report: dict[str, Any]
    final_ranking: list[dict[str, Any]]
    match_status: Literal["pending", "searching", "scoring", "complete", "error"]
    open_to_work: bool
    redis_job_id: str
