from __future__ import annotations

import operator
from typing import Annotated, Any, Literal, TypedDict


def keep_last(left: Any, right: Any) -> Any:
    return right


class TrustHireState(TypedDict, total=False):
    # Pipeline A
    user_id: str
    github_url: str
    portfolio_url: str
    raw_repos: Annotated[list[dict[str, Any]], operator.add]
    raw_portfolio: Annotated[str, keep_last]
    parsed_chunks: list[dict[str, Any]]
    embeddings_stored: bool
    open_to_work: bool
    sync_status: Annotated[str, keep_last]
    github_error: str | None
    portfolio_error: str | None
    error_message: str | None
    redis_job_id: str

    # Pipeline B
    job_id: str
    jd_text: str
    required_skills: list[str]
    preferred_skills: list[str]
    ats_keywords: list[str]
    seniority_level: str
    role_type: str
    years_experience: int | None
    jd_embedding: list[float]
    candidate_chunks: list[dict[str, Any]]
    aggregated_candidates: list[dict[str, Any]]
    scored_candidates: list[dict[str, Any]]
    explainability_cards: list[dict[str, Any]]
    bias_report: dict[str, Any]
    final_ranking: list[dict[str, Any]]
    match_status: Literal["pending", "searching", "scoring", "bias_check", "complete", "error"]
