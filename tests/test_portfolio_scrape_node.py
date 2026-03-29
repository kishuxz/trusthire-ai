from __future__ import annotations

from unittest.mock import patch

from app.langgraph.nodes_ingestion import portfolio_scrape_node


@patch("app.langgraph.nodes_ingestion._simple_portfolio_scrape")
def test_portfolio_scrape_fallback(mock_simple):
    mock_simple.return_value = "portfolio markdown"
    state = {"portfolio_url": "https://example.com"}
    out = portfolio_scrape_node(state)  # type: ignore[arg-type]
    assert out["raw_portfolio"] == "portfolio markdown"
