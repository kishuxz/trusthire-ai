from __future__ import annotations

from langgraph.constants import Send
from langgraph.graph import END, START, StateGraph

from app.langgraph.nodes_embed_store import embed_store_node
from app.langgraph.nodes_ingestion import github_fetch_node, portfolio_scrape_node, trigger_node
from app.langgraph.nodes_jd_search import aggregation_node, embed_search_node, jd_parser_node
from app.langgraph.nodes_parse import llm_parse_node
from app.langgraph.nodes_ranker import ranker_node
from app.langgraph.nodes_scoring_bias import (
    bias_detection_node,
    explainability_node,
    scoring_node,
)
from app.langgraph.types import TrustHireState


def _parallel_fetches(_: TrustHireState) -> list[Send]:
    return [
        Send("github_fetch", {}),
        Send("portfolio_scrape", {}),
    ]


def build_ingestion_graph():
    graph = StateGraph(TrustHireState)
    graph.add_node("trigger", trigger_node)
    graph.add_node("github_fetch", github_fetch_node)
    graph.add_node("portfolio_scrape", portfolio_scrape_node)
    graph.add_node("llm_parse", llm_parse_node)
    graph.add_node("embed_store", embed_store_node)

    graph.add_edge(START, "trigger")
    graph.add_conditional_edges("trigger", _parallel_fetches, ["github_fetch", "portfolio_scrape"])
    graph.add_edge("github_fetch", "llm_parse")
    graph.add_edge("portfolio_scrape", "llm_parse")
    graph.add_edge("llm_parse", "embed_store")
    graph.add_edge("embed_store", END)
    return graph.compile()


def build_matching_graph():
    graph = StateGraph(TrustHireState)
    graph.add_node("jd_parser", jd_parser_node)
    graph.add_node("embed_search", embed_search_node)
    graph.add_node("aggregation", aggregation_node)
    graph.add_node("scoring", scoring_node)
    graph.add_node("explainability", explainability_node)
    graph.add_node("bias_detection", bias_detection_node)
    graph.add_node("ranker", ranker_node)

    graph.add_edge(START, "jd_parser")
    graph.add_edge("jd_parser", "embed_search")
    graph.add_edge("embed_search", "aggregation")
    graph.add_edge("aggregation", "scoring")
    graph.add_edge("scoring", "explainability")
    graph.add_edge("explainability", "bias_detection")
    graph.add_edge("bias_detection", "ranker")
    graph.add_edge("ranker", END)
    return graph.compile()
