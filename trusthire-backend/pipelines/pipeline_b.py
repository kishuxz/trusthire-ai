from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from agents.jd_parser import jd_parser_node
from agents.ranker import ranker_node
from agents.scoring import scoring_node
from state import TrustHireState


def build_pipeline_b_graph():
    graph = StateGraph(TrustHireState)
    graph.add_node("jd_parser", jd_parser_node)
    graph.add_node("scoring", scoring_node)
    graph.add_node("ranker", ranker_node)

    graph.add_edge(START, "jd_parser")
    graph.add_edge("jd_parser", "scoring")
    graph.add_edge("scoring", "ranker")
    graph.add_edge("ranker", END)
    return graph.compile()

