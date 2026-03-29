from __future__ import annotations

import json
import os
import re
import zipfile
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from datasets import load_dataset

OUT_PATH = Path("train.jsonl")
WORKDIR = Path(".tmp_data")
WORKDIR.mkdir(exist_ok=True)


def extract_skills_from_text(text: str) -> list[str]:
    lexicon = [
        "python",
        "react",
        "typescript",
        "sql",
        "docker",
        "kubernetes",
        "aws",
        "fastapi",
        "node",
        "pytorch",
    ]
    lower = text.lower()
    return [s for s in lexicon if s in lower]


def make_example(instruction: str, input_text: str, output_json: dict[str, Any]) -> dict[str, str]:
    return {
        "instruction": instruction,
        "input": input_text[:8000],
        "output": json.dumps(output_json, ensure_ascii=True),
    }


def build_onet_examples(limit: int = 1000) -> list[dict[str, str]]:
    examples: list[dict[str, str]] = []
    url = "https://www.onetcenter.org/dl_files/database/db_29_1_text.zip"
    zip_path = WORKDIR / "onet.zip"
    if not zip_path.exists():
        r = requests.get(url, timeout=90)
        r.raise_for_status()
        zip_path.write_bytes(r.content)
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(WORKDIR / "onet")

    occ_file = next((WORKDIR / "onet").glob("*Occupation*Data*.txt"), None)
    skills_file = next((WORKDIR / "onet").glob("*Skills*.txt"), None)
    if not occ_file or not skills_file:
        return examples

    occ_df = pd.read_csv(occ_file, sep="\t", dtype=str).fillna("")
    skills_df = pd.read_csv(skills_file, sep="\t", dtype=str).fillna("")
    skills_map = skills_df.groupby("O*NET-SOC Code")["Element Name"].apply(list).to_dict()

    for _, row in occ_df.head(limit).iterrows():
        code = row.get("O*NET-SOC Code", "")
        title = row.get("Title", "")
        desc = row.get("Description", "")
        skills = list({s for s in skills_map.get(code, []) if s})
        if not skills:
            continue
        examples.append(
            make_example(
                "Extract required and preferred skills from this job description as JSON",
                f"{title}\n\n{desc}",
                {
                    "required_skills": skills[:8],
                    "preferred_skills": skills[8:14],
                    "ats_keywords": skills[:10],
                    "seniority_level": "mid",
                    "role_type": "other",
                    "years_experience": None,
                },
            )
        )
    return examples


def build_hf_jd_examples(limit: int = 5000) -> list[dict[str, str]]:
    ds = load_dataset("jacob-hugging-face/job-descriptions", split=f"train[:{limit}]")
    examples: list[dict[str, str]] = []
    for row in ds:
        text = row.get("job_description") or row.get("description") or ""
        if not text:
            continue
        skills = extract_skills_from_text(text)
        examples.append(
            make_example(
                "Extract required and preferred skills from this job description as JSON",
                text,
                {
                    "required_skills": skills[:5],
                    "preferred_skills": skills[5:10],
                    "ats_keywords": skills[:10],
                    "seniority_level": "mid",
                    "role_type": "other",
                    "years_experience": None,
                },
            )
        )
    return examples


def fetch_popular_repos(limit: int = 500) -> list[dict[str, Any]]:
    token = os.getenv("GITHUB_TOKEN", "")
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    repos: list[dict[str, Any]] = []
    page = 1
    while len(repos) < limit:
        res = requests.get(
            "https://api.github.com/search/repositories",
            params={"q": "stars:>1000", "sort": "stars", "order": "desc", "per_page": 100, "page": page},
            headers=headers,
            timeout=45,
        )
        res.raise_for_status()
        items = res.json().get("items", [])
        if not items:
            break
        repos.extend(items)
        page += 1
    return repos[:limit]


def build_readme_examples(limit: int = 500) -> list[dict[str, str]]:
    examples: list[dict[str, str]] = []
    token = os.getenv("GITHUB_TOKEN", "")
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    for repo in fetch_popular_repos(limit):
        full_name = repo["full_name"]
        res = requests.get(f"https://api.github.com/repos/{full_name}/readme", headers=headers, timeout=30)
        if not res.ok:
            continue
        dl = res.json().get("download_url")
        if not dl:
            continue
        raw = requests.get(dl, timeout=30)
        if not raw.ok:
            continue
        readme = raw.text
        skills = extract_skills_from_text(readme)
        if not skills:
            continue
        examples.append(
            make_example(
                "Extract skills from this GitHub README as JSON",
                readme,
                {
                    "project_name": repo["name"],
                    "tech_stack": skills[:8],
                    "problem_solved": "See README summary",
                    "impact_metrics": None,
                    "skills_demonstrated": skills[:8],
                    "experience_level": "intermediate",
                    "project_type": "other",
                },
            )
        )
    return examples


def main() -> None:
    all_examples = []
    all_examples.extend(build_onet_examples(1000))
    all_examples.extend(build_hf_jd_examples(5000))
    all_examples.extend(build_readme_examples(500))
    with OUT_PATH.open("w", encoding="utf-8") as f:
        for row in all_examples:
            f.write(json.dumps(row, ensure_ascii=True) + "\n")
    print(f"Wrote {len(all_examples)} examples to {OUT_PATH}")


if __name__ == "__main__":
    main()
