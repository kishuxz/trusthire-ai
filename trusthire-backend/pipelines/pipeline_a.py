from __future__ import annotations

from typing import Any

from langgraph.constants import Send
from langgraph.graph import END, START, StateGraph

from agents.embed_store import embed_store_node
from agents.github_fetch import github_fetch_node
from agents.llm_parse import llm_parse_node
from agents.portfolio_scrape import portfolio_scrape_node
from context import current_sync_context
from state import TrustHireState


def trigger_node(state: TrustHireState) -> TrustHireState:
    return {**state, "sync_status": "pending", "error_message": None}


def _parallel_fetches(_: TrustHireState) -> list[Send]:
    return [Send("github_fetch", {}), Send("portfolio_scrape", {})]


def build_pipeline_a_graph():
    graph = StateGraph(TrustHireState)
    graph.add_node("trigger", trigger_node)
    graph.add_node("github_fetch", github_fetch_node)
    graph.add_node("portfolio_scrape", portfolio_scrape_node)
    graph.add_node("llm_parse", llm_parse_node)
    graph.add_node("embed_store", embed_store_node)

    graph.add_edge(START, "trigger")
    graph.add_conditional_edges("trigger", _parallel_fetches, ["github_fetch", "portfolio_scrape"])
    graph.add_edge(["github_fetch", "portfolio_scrape"], "llm_parse")
    graph.add_edge("llm_parse", "embed_store")
    graph.add_edge("embed_store", END)
    return graph.compile()


def build_pipeline_a_initial_state(
    user_id: str,
    github_url: str,
    portfolio_url: str,
    open_to_work: bool,
    redis_job_id: str | None = None,
) -> TrustHireState:
    initial_state: TrustHireState = {
        "user_id": user_id,
        "github_url": github_url,
        "portfolio_url": portfolio_url,
        "open_to_work": open_to_work,
        "raw_repos": [],
        "raw_portfolio": "",
        "parsed_chunks": [],
        "embeddings_stored": False,
        "sync_status": "pending",
        "error_message": None,
    }
    if redis_job_id:
        initial_state["redis_job_id"] = redis_job_id
    return initial_state


async def run_pipeline_a(
    user_id: str,
    github_url: str,
    portfolio_url: str,
    open_to_work: bool,
    redis_job_id: str | None = None,
) -> dict[str, Any]:
    graph = build_pipeline_a_graph()
    current_sync_context["github_url"] = github_url
    current_sync_context["portfolio_url"] = portfolio_url
    current_sync_context["user_id"] = user_id
    current_sync_context["open_to_work"] = open_to_work
    initial_state = build_pipeline_a_initial_state(
        user_id=user_id,
        github_url=github_url,
        portfolio_url=portfolio_url,
        open_to_work=open_to_work,
        redis_job_id=redis_job_id,
    )
    print(
        f"[pipeline_a] invoking graph with user_id={user_id!r} "
        f"github_url={github_url!r} portfolio_url={portfolio_url!r} open_to_work={open_to_work}"
    )
    return await graph.ainvoke(initial_state)
