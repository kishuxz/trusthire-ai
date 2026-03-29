from __future__ import annotations

from unittest.mock import patch

from pipeline_a_nodes import github_fetch_node, portfolio_scrape_node


@patch("pipeline_a_nodes._fetch_pinned_repo_names", return_value={"repo1"})
@patch("pipeline_a_nodes._fetch_readme", return_value="README content")
@patch("pipeline_a_nodes._request_with_retries")
def test_github_fetch_node(mock_request, _mock_readme, _mock_pinned) -> None:
    class Resp:
        def __init__(self, payload):
            self._payload = payload

        def json(self):
            return self._payload

    repos_page = [
        {
            "name": "repo1",
            "description": "desc1",
            "languages_url": "https://api.github.com/lang/repo1",
            "stargazers_count": 10,
            "pushed_at": "2026-01-01",
            "topics": ["ml"],
            "html_url": "https://github.com/u/repo1",
            "default_branch": "main",
            "fork": False,
            "archived": False,
        },
        {
            "name": "repo2",
            "description": "desc2",
            "languages_url": "https://api.github.com/lang/repo2",
            "stargazers_count": 99,
            "pushed_at": "2026-01-02",
            "topics": ["web"],
            "html_url": "https://github.com/u/repo2",
            "default_branch": "main",
            "fork": False,
            "archived": False,
        },
    ]
    mock_request.side_effect = [
        Resp(repos_page),
        Resp([]),
        Resp({"Python": 1}),
        Resp({"TypeScript": 1}),
    ]

    state = {"user_id": "u1", "github_url": "https://github.com/u1"}
    out = github_fetch_node(state)  # type: ignore[arg-type]
    assert out["sync_status"] == "fetching_github"
    assert len(out["raw_repos"]) == 2
    assert out["raw_repos"][0]["name"] == "repo1"


@patch("pipeline_a_nodes._firecrawl_crawl", side_effect=Exception("firecrawl down"))
@patch("pipeline_a_nodes._fallback_static_scrape", return_value="portfolio markdown")
def test_portfolio_scrape_node_fallback(_mock_fallback, _mock_firecrawl) -> None:
    state = {"user_id": "u1", "portfolio_url": "https://example.com"}
    out = portfolio_scrape_node(state)  # type: ignore[arg-type]
    assert out["sync_status"] == "scraping_portfolio"
    assert out["raw_portfolio"] == "portfolio markdown"
