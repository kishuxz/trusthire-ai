from __future__ import annotations

import io
import json
import os
import re
import zipfile
from pathlib import Path
from typing import Any

import requests
from datasets import load_dataset

OUT_FILE = Path("train.jsonl")
WORK_DIR = Path(".data_tmp")
WORK_DIR.mkdir(parents=True, exist_ok=True)

ONET_PAGE = "https://www.onetcenter.org/database.html#all-files"
ONET_FALLBACK_ZIP = "https://www.onetcenter.org/dl_files/database/db_29_1_text.zip"


SKILL_LEXICON = {
    "python",
    "javascript",
    "typescript",
    "java",
    "go",
    "rust",
    "c++",
    "react",
    "next.js",
    "node",
    "fastapi",
    "django",
    "flask",
    "sql",
    "postgresql",
    "mysql",
    "mongodb",
    "redis",
    "docker",
    "kubernetes",
    "aws",
    "gcp",
    "azure",
    "terraform",
    "pytorch",
    "tensorflow",
    "scikit-learn",
    "pandas",
    "numpy",
    "langchain",
    "llm",
}


def _extract_skills_rule_based(text: str) -> list[str]:
    low = text.lower()
    found = [s for s in SKILL_LEXICON if s in low]
    return sorted(set(found))


def _alpaca_row(instruction: str, input_text: str, output_obj: dict[str, Any]) -> dict[str, str]:
    return {
        "instruction": instruction,
        "input": input_text[:12000],
        "output": json.dumps(output_obj, ensure_ascii=True),
    }


def _download_onet_zip() -> Path:
    # Try to discover the latest text zip from O*NET page; fallback to a known URL.
    page_html = requests.get(ONET_PAGE, timeout=45).text
    zip_links = re.findall(r'href="(https://www\.onetcenter\.org/dl_files/database/[^"]+?\.zip)"', page_html)
    preferred = [u for u in zip_links if "text" in u.lower()]
    zip_url = preferred[0] if preferred else ONET_FALLBACK_ZIP

    zip_path = WORK_DIR / "onet.zip"
    resp = requests.get(zip_url, timeout=120)
    resp.raise_for_status()
    zip_path.write_bytes(resp.content)
    return zip_path


def _read_onet_examples(limit: int = 1000) -> list[dict[str, str]]:
    zip_path = _download_onet_zip()
    examples: list[dict[str, str]] = []

    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()

        occ_name = None
        skills_name = None
        for n in names:
            nl = n.lower()
            if occ_name is None and ("occupation data" in nl or "occupation_data" in nl):
                occ_name = n
            if skills_name is None and "skills" in nl:
                skills_name = n

        if occ_name is None:
            occ_name = next((n for n in names if "occupation" in n.lower()), None)
        if skills_name is None:
            skills_name = next((n for n in names if "skills" in n.lower()), None)

        if not occ_name or not skills_name:
            return examples

        occ_raw = zf.read(occ_name).decode("utf-8", errors="ignore").splitlines()
        sk_raw = zf.read(skills_name).decode("utf-8", errors="ignore").splitlines()

    # Parse TSV cheaply without pandas.
    occ_rows = [r.split("\t") for r in occ_raw if r.strip()]
    sk_rows = [r.split("\t") for r in sk_raw if r.strip()]
    if len(occ_rows) < 2 or len(sk_rows) < 2:
        return examples

    occ_header = occ_rows[0]
    sk_header = sk_rows[0]
    occ_idx = {k: i for i, k in enumerate(occ_header)}
    sk_idx = {k: i for i, k in enumerate(sk_header)}

    code_key = next((k for k in occ_idx if "onet-soc" in k.lower()), None)
    title_key = next((k for k in occ_idx if k.lower() == "title"), None)
    desc_key = next((k for k in occ_idx if "description" in k.lower()), None)
    if not code_key or not title_key:
        return examples

    sk_code_key = next((k for k in sk_idx if "onet-soc" in k.lower()), None)
    sk_name_key = next((k for k in sk_idx if "element name" in k.lower()), None)
    if not sk_code_key or not sk_name_key:
        return examples

    skill_map: dict[str, list[str]] = {}
    for row in sk_rows[1:]:
        if len(row) <= max(sk_idx[sk_code_key], sk_idx[sk_name_key]):
            continue
        code = row[sk_idx[sk_code_key]].strip()
        sk = row[sk_idx[sk_name_key]].strip()
        if not code or not sk:
            continue
        skill_map.setdefault(code, []).append(sk)

    for row in occ_rows[1:]:
        if len(examples) >= limit:
            break
        if len(row) <= max(occ_idx[code_key], occ_idx[title_key]):
            continue
        code = row[occ_idx[code_key]].strip()
        title = row[occ_idx[title_key]].strip()
        desc = row[occ_idx[desc_key]].strip() if desc_key and occ_idx[desc_key] < len(row) else ""
        sks = sorted(set(skill_map.get(code, [])))
        if not sks:
            continue

        examples.append(
            _alpaca_row(
                "Extract required and preferred skills from this job description as JSON",
                f"{title}\n\n{desc}",
                {
                    "required_skills": sks[:8],
                    "preferred_skills": sks[8:14],
                    "ats_keywords": sks[:10],
                    "seniority_level": "mid",
                    "role_type": "other",
                    "years_experience": None,
                },
            )
        )

    return examples


def _read_hf_jd_examples(limit: int = 5000) -> list[dict[str, str]]:
    ds = load_dataset("jacob-hugging-face/job-descriptions", split=f"train[:{limit}]")
    out: list[dict[str, str]] = []
    for row in ds:
        jd_text = row.get("job_description") or row.get("description") or row.get("text") or ""
        if not jd_text:
            continue
        skills = _extract_skills_rule_based(jd_text)
        out.append(
            _alpaca_row(
                "Extract required and preferred skills from this job description as JSON",
                jd_text,
                {
                    "required_skills": skills[:6],
                    "preferred_skills": skills[6:12],
                    "ats_keywords": skills[:10],
                    "seniority_level": "mid",
                    "role_type": "other",
                    "years_experience": None,
                },
            )
        )
    return out


def _fetch_popular_repos(limit: int = 500) -> list[dict[str, Any]]:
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
        batch = res.json().get("items", [])
        if not batch:
            break
        repos.extend(batch)
        page += 1
    return repos[:limit]


def _readme_examples(limit: int = 500) -> list[dict[str, str]]:
    token = os.getenv("GITHUB_TOKEN", "")
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    out: list[dict[str, str]] = []
    for repo in _fetch_popular_repos(limit):
        full_name = repo.get("full_name", "")
        if not full_name:
            continue
        readme_api = requests.get(f"https://api.github.com/repos/{full_name}/readme", headers=headers, timeout=30)
        if not readme_api.ok:
            continue
        dl = readme_api.json().get("download_url")
        if not dl:
            continue
        raw = requests.get(dl, timeout=30)
        if not raw.ok:
            continue
        readme = raw.text
        skills = _extract_skills_rule_based(readme)
        if not skills:
            continue
        out.append(
            _alpaca_row(
                "Extract skills from this GitHub README as JSON",
                readme,
                {
                    "project_name": repo.get("name", ""),
                    "tech_stack": skills[:10],
                    "problem_solved": "See README summary",
                    "impact_metrics": None,
                    "skills_demonstrated": skills[:10],
                    "experience_level": "intermediate",
                    "project_type": "other",
                },
            )
        )
    return out


def main() -> None:
    all_rows: list[dict[str, str]] = []
    all_rows.extend(_read_onet_examples(1000))
    all_rows.extend(_read_hf_jd_examples(5000))
    all_rows.extend(_readme_examples(500))

    with OUT_FILE.open("w", encoding="utf-8") as f:
        for row in all_rows:
            f.write(json.dumps(row, ensure_ascii=True) + "\n")

    print(f"Wrote {len(all_rows)} rows to {OUT_FILE}")


if __name__ == "__main__":
    main()

