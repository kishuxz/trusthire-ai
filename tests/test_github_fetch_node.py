from __future__ import annotations

from unittest.mock import patch

from app.langgraph.nodes_ingestion import github_fetch_node


@patch("app.langgraph.nodes_ingestion.requests.get")
@patch("app.langgraph.nodes_ingestion._safe_get")
def test_github_fetch_node(mock_safe_get, mock_get):
    mock_safe_get.side_effect = [
        [
            {
                "name": "repo1",
                "description": "desc",
                "languages_url": "http://lang",
                "stargazers_count": 10,
                "pushed_at": "2025-01-01",
                "topics": [],
                "html_url": "http://repo1",
                "fork": False,
                "archived": False,
                "default_branch": "main",
            }
        ],
        [{"name": "repo1"}],
        {"download_url": "http://raw"},
        {"Python": 1000},
    ]
    mock_get.return_value.ok = True
    mock_get.return_value.text = "README content"
    state = {"github_url": "https://github.com/octocat"}
    out = github_fetch_node(state)  # type: ignore[arg-type]
    assert len(out["raw_repos"]) == 1
    assert out["raw_repos"][0]["name"] == "repo1"
