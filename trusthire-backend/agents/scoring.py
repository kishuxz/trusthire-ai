from __future__ import annotations

import asyncio
import json
import os
import re
from typing import Any

from state import TrustHireState
from utils.groq_client import groq_chat_json

SCORING_SYSTEM_PROMPT = """You are an expert technical recruiter. Score candidate fit for a job based on their real work evidence.
Be specific and evidence-based. Never make up evidence. If you don't see it, mark it as a gap.
Return ONLY valid JSON.
Score candidates on a 0-100 scale using this rubric:
- Each required skill found as 'strong': +12 points
- Each required skill found as 'medium': +7 points
- Each required skill found as 'gap': +0 points
- Bonus up to 10 points for exceptional evidence (impact metrics, scale, production use)
- A candidate with 6 strong skills and 2 gaps should score around 72-80.
- A candidate with 3 strong skills and 5 gaps should score around 36-45.
Education scoring:
- Required: PhD, candidate has PhD: +8 points
- Required: Masters, candidate has Masters or PhD: +6 points
- Required: Bachelors, candidate has any degree: +4 points
- Required: any, candidate has bootcamp/self-taught: +2 points
- Mismatched education (e.g. required masters, has bachelors): -5 points

Experience scoring:
- Candidate years >= required years: +0 (expected)
- Candidate years >= required + 3: +5 (bonus for senior)
- Candidate years < required by 1-2 years: -5
- Candidate years < required by 3+: -10
Never return a score below 5 or above 98.

SKILL EQUIVALENCE RULES — apply these when scoring, never mark equivalent
technologies as a gap:

Cloud platforms (treat all as equivalent, note which one candidate has):
- AWS = GCP = Azure = DigitalOcean = Linode
- If job requires GCP and candidate has AWS: rate 'medium',
  evidence = 'AWS experience — highly transferable to GCP'

Frontend frameworks (treat as equivalent):
- React = Vue = Angular = Svelte
- If job requires React and candidate has Vue: rate 'medium',
  evidence = 'Vue experience — transferable to React'

Relational databases (treat as equivalent):
- PostgreSQL = MySQL = MariaDB = SQLite
- If job requires PostgreSQL and candidate has MySQL: rate 'medium'

Container tools (treat as equivalent):
- Docker = Podman = containerd

Container orchestration (treat as equivalent):
- Kubernetes = AWS ECS = Google GKE = Nomad = Docker Swarm
- If candidate has ECS experience: counts for Kubernetes requirement at 'medium'

ML frameworks (treat as equivalent):
- PyTorch = TensorFlow = JAX = MXNet
- If job requires PyTorch and candidate has TensorFlow: rate 'medium'

API frameworks (treat as equivalent within same language):
- FastAPI = Flask = Django REST = Starlette (Python)
- Express = Fastify = NestJS (Node.js)

Message queues (treat as equivalent):
- Kafka = RabbitMQ = AWS SQS = Redis Streams = Pulsar

IMPORTANT: When you use an equivalence rule, always mention it explicitly
in the evidence field like: 'AWS experience — transferable to GCP requirement'
This transparency helps recruiters make informed decisions."""

SCORING_USER_TEMPLATE = """Job requires these skills: {required_skills}
Job description summary: {jd_summary}

Candidate's work evidence:
{candidate_chunks_formatted}

Candidate profile context:
{candidate_profile_context}

Score this candidate and return this exact JSON:
{{
  "overall_score": 0,
  "skill_evidence": [
    {{
      "skill": "skill name",
      "rating": "strong|medium|gap",
      "evidence": "specific evidence from their work or 'Not found in profile'",
      "confidence": "high|medium|low"
    }}
  ],
  "education_match": "strong|medium|gap",
  "education_note": "one line",
  "experience_match": "strong|medium|gap",
  "experience_note": "one line",
  "gaps": ["list of required skills not found"],
  "strengths": ["top 3 strongest points"],
  "hire_recommendation": "strong|moderate|weak",
  "recommendation_reason": "one sentence"
}}"""

EXPLAINABILITY_PROMPT = """Based on these skill scores, generate recruiter-friendly evidence cards.
Format each skill like a human recruiter would describe it.

Skill evidence: {skill_evidence_json}
Candidate GitHub chunks: {chunks}

Return JSON array:
[
  {{
    "skill": "React",
    "display_text": "Strong — 3 repos including 'e-commerce-dashboard' (200+ stars)",
    "rating": "strong|medium|gap",
    "github_link": null
  }}
]"""

BIAS_PROMPT_TEMPLATE = """Analyze this job description for bias signals that could unfairly exclude qualified candidates.

Job description: {jd_text}

Check for:
1. Gendered language (rockstar, ninja, aggressive, dominant, nurturing)
2. Age bias (recent graduate, young, digital native, years of experience > 5 without justification)
3. Elite institution preference (top university, Ivy League, FAANG only)
4. Cultural exclusion signals
5. Unnecessary credential inflation

Return this JSON:
{{
  "bias_flags": [
    {{
      "type": "gendered|age|credential|cultural",
      "phrase": "exact phrase from JD",
      "explanation": "why this is a bias signal",
      "severity": "low|medium|high"
    }}
  ],
  "bias_risk": "low|medium|high",
  "bias_penalty": 0,
  "cleaned_suggestion": "optional rewrite suggestion for the worst flag"
}}"""

BRIEF_SYSTEM_PROMPT = (
    "You are generating one-page interview briefs for a hiring platform. "
    "Be specific, concise, and evidence-based. Return ONLY valid JSON."
)

BRIEF_USER_TEMPLATE = """Generate two one-page briefs for this candidate match.

Job title: {job_title}
Required skills: {required_skills}

Candidate's top projects (ranked by relevance to this job):
{candidate_chunks_formatted}

Skill evidence:
{skill_evidence_formatted}

Return this exact JSON:
{{
  "recruiter_brief": {{
    "headline": "one line summary of why this candidate is a fit",
    "top_projects": [
      {{
        "project_name": "name",
        "why_relevant": "one sentence — why this project matters for THIS job",
        "skills_shown": ["skill1", "skill2"],
        "impact": "metric or null"
      }}
    ],
    "skill_summary": [
      {{
        "skill": "skill name",
        "verdict": "strong|medium|gap",
        "one_liner": "one line evidence or gap note"
      }}
    ],
    "things_to_probe": ["skill or area that needs verification in interview"]
  }},
  "candidate_brief": {{
    "headline": "You were shortlisted because of your experience in X, Y, Z",
    "shortlisted_projects": [
      {{
        "project_name": "name",
        "what_matched": "what specifically matched the job requirements",
        "skills_it_shows": ["skill1", "skill2"]
      }}
    ],
    "your_strengths_for_this_role": ["strength1", "strength2", "strength3"],
    "brush_up_on": ["gap skill 1", "gap skill 2"],
    "one_tip": "one specific preparation tip based on their profile and this job"
  }}
}}

Keep top_projects and shortlisted_projects to maximum 4 items.
Keep everything on one page — be concise."""

USE_GROQ_SCORING = False


def extract_first_json(text: str) -> dict[str, Any]:
    text = re.sub(r"```json|```", "", text).strip()
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        return json.loads(match.group())
    raise ValueError(f"No valid JSON found in response: {text[:200]}")


def safe_json_parse(text: str) -> dict[str, Any]:
    text = re.sub(r"```json|```", "", text).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"No JSON object found in: {text[:200]}")
    return json.loads(text[start : end + 1])


def _band(score: int) -> str:
    if score >= 85:
        return "top"
    if score >= 70:
        return "strong"
    if score >= 50:
        return "moderate"
    return "low"


def calculate_score_from_evidence(skill_evidence: list[dict]) -> int:
    score = 0
    for item in skill_evidence:
        rating = item.get("rating", "gap")
        if rating == "strong":
            score += 12
        elif rating == "medium":
            score += 7
    return min(score, 98)


equivalence_map: dict[str, set[str]] = {}
_equivalence_groups = [
    {"aws", "gcp", "azure", "digitalocean", "linode"},
    {"react", "vue", "angular", "svelte"},
    {"postgresql", "mysql", "mariadb", "sqlite"},
    {"docker", "podman", "containerd"},
    {"kubernetes", "aws ecs", "gke", "google gke", "nomad", "docker swarm"},
    {"pytorch", "tensorflow", "jax", "mxnet"},
    {"fastapi", "flask", "django rest", "starlette"},
    {"express", "fastify", "nestjs"},
    {"kafka", "rabbitmq", "aws sqs", "redis streams", "pulsar"},
    {"machine learning", "ml", "ai"},
]
for _group in _equivalence_groups:
    for _item in _group:
        equivalence_map[_item] = set(_group)


def _normalize_candidate_chunks(chunks: list[Any]) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for raw in chunks:
        if not isinstance(raw, dict):
            continue
        # Prefer the explicit nested "chunk" payload shape from Qdrant results.
        if isinstance(raw.get("chunk"), dict):
            normalized.append(raw["chunk"])
        else:
            normalized.append(raw)
    return normalized


def _matches_alias(value: str, aliases: set[str]) -> str | None:
    v = str(value).strip().lower()
    if not v:
        return None
    for alias in aliases:
        a = alias.strip().lower()
        if not a:
            continue
        if v == a or a in v or v in a:
            return alias
    return None


def _fallback_score_from_chunks(required_skills: list[str], chunks: list[dict[str, Any]]) -> tuple[int, list[dict[str, Any]], list[str], list[str]]:
    normalized_required = [str(s).strip().lower() for s in required_skills if str(s).strip()]
    chunks = _normalize_candidate_chunks(chunks)
    skill_evidence: list[dict[str, Any]] = []
    matched_skills = 0

    for raw_skill in normalized_required:
        aliases = equivalence_map.get(raw_skill, {raw_skill})
        found_chunk: dict[str, Any] | None = None
        found_in = "gap"
        matched_alias = raw_skill

        for chunk in chunks:
            tech = [str(x).strip().lower() for x in (chunk.get("tech_stack") or []) if str(x).strip()]
            for entry in tech:
                matched = _matches_alias(entry, aliases)
                if matched:
                    found_chunk = chunk
                    found_in = "tech_stack"
                    matched_alias = matched
                    break
            if found_in == "tech_stack":
                break

        if found_in == "gap":
            for chunk in chunks:
                skills = [str(x).strip().lower() for x in (chunk.get("skills_demonstrated") or []) if str(x).strip()]
                for entry in skills:
                    matched = _matches_alias(entry, aliases)
                    if matched:
                        found_chunk = chunk
                        found_in = "skills_demonstrated"
                        matched_alias = matched
                        break
                if found_in == "skills_demonstrated":
                    break

        if found_in == "gap":
            for chunk in chunks:
                project_name = str(chunk.get("project_name", "")).lower()
                matched = _matches_alias(project_name, aliases)
                if matched:
                    found_chunk = chunk
                    found_in = "project_name"
                    matched_alias = matched
                    break

        display_skill = raw_skill
        if found_in == "tech_stack":
            matched_skills += 1
            project = str((found_chunk or {}).get("project_name", "project"))
            evidence = f"Found in {project} — tech stack includes {matched_alias}"
            skill_evidence.append(
                {
                    "skill": display_skill,
                    "rating": "strong",
                    "evidence": evidence,
                    "confidence": "high",
                }
            )
        elif found_in in {"skills_demonstrated", "project_name"}:
            matched_skills += 1
            project = str((found_chunk or {}).get("project_name", "project"))
            evidence = f"Demonstrated in {project}"
            skill_evidence.append(
                {
                    "skill": display_skill,
                    "rating": "medium",
                    "evidence": evidence,
                    "confidence": "medium",
                }
            )
        else:
            skill_evidence.append(
                {
                    "skill": display_skill,
                    "rating": "gap",
                    "evidence": "Not found in profile",
                    "confidence": "low",
                }
            )

    total_required = max(1, len(normalized_required))
    overall_score = int(round((matched_skills / total_required) * 100))
    overall_score = max(0, min(100, overall_score))
    gaps = [row["skill"] for row in skill_evidence if str(row.get("rating")) == "gap"]
    strengths = [row["skill"] for row in skill_evidence if str(row.get("rating")) in {"strong", "medium"}][:3]
    return overall_score, skill_evidence, gaps, strengths


def _tier2_fallback_score(required_skills: list[str], chunks: list[dict[str, Any]]) -> tuple[int, list[dict[str, Any]], list[str], list[str]]:
    return _fallback_demo_score(required_skills, [], chunks)[:4]


def _fallback_demo_score(
    required_skills: list[str],
    preferred_skills: list[str],
    chunks: list[dict[str, Any]],
) -> tuple[int, list[dict[str, Any]], list[str], list[str], int, int]:
    chunks = _normalize_candidate_chunks(chunks)
    required = [str(s).strip() for s in required_skills if str(s).strip()]
    preferred = [str(s).strip() for s in preferred_skills if str(s).strip()]
    total_required = max(1, len(required))

    eq_map: dict[str, set[str]] = {
        "python": {"python", "py", "python3", "django", "flask", "fastapi"},
        "postgresql": {"postgresql", "postgres", "psql", "pg", "sql", "database", "supabase", "mongodb", "mysql"},
        "docker": {"docker", "containerization", "containers", "dockerfile", "kubernetes", "k8s"},
        "rest apis": {"rest apis", "rest", "api", "fastapi", "flask", "express", "node", "apis", "http", "backend"},
        "microservices": {"microservices", "microservice", "distributed", "distributed systems", "aws lambda", "serverless"},
        "aws": {"aws", "cloud", "gcp", "azure", "lambda", "ec2", "s3", "dynamodb", "cloudwatch"},
        "machine learning": {"machine learning", "ml", "ai", "deep learning", "neural", "tensorflow", "pytorch", "keras", "scikit"},
        "javascript": {"javascript", "js", "typescript", "ts", "node.js", "nodejs", "react", "vue", "angular"},
        "java": {"java", "spring", "springboot", "maven", "gradle"},
        "devops": {"devops", "ci/cd", "github actions", "jenkins", "terraform", "ansible"},
    }

    def aliases_for(skill: str) -> set[str]:
        s = skill.lower().strip()
        return eq_map.get(s, {s})

    def find_skill(required_skill: str) -> tuple[bool, dict[str, Any] | None]:
        aliases = aliases_for(required_skill)
        for chunk in chunks:
            tech = [str(x).strip().lower() for x in (chunk.get("tech_stack") or []) if str(x).strip()]
            demonstrated = [str(x).strip().lower() for x in (chunk.get("skills_demonstrated") or []) if str(x).strip()]
            solved = str(chunk.get("problem_solved", "")).strip().lower()
            project = str(chunk.get("project_name", "")).strip().lower()
            all_text = " ".join(tech + demonstrated + [solved, project])
            for alias in aliases:
                a = alias.lower().strip()
                if not a:
                    continue
                if a in all_text:
                    return True, chunk
        return False, None

    matched_count = 0
    skill_evidence: list[dict[str, Any]] = []
    for req in required:
        found, found_chunk = find_skill(req)
        if found:
            matched_count += 1
            project_name = str((found_chunk or {}).get("project_name", "project"))
            skill_evidence.append(
                {
                    "skill": req,
                    "rating": "strong",
                    "evidence": f"Found in {project_name} — {req} in tech stack",
                    "confidence": "high",
                }
            )
        else:
            skill_evidence.append(
                {
                    "skill": req,
                    "rating": "gap",
                    "evidence": "Not found in profile",
                    "confidence": "low",
                }
            )

    score = int(round((matched_count / total_required) * 100))
    if len(chunks) >= 5:
        score += 15
    elif len(chunks) >= 3:
        score += 10

    preferred_matched = 0
    for pref in preferred:
        found, _ = find_skill(pref)
        if found:
            preferred_matched += 1
    score += min(20, preferred_matched * 5)

    if chunks:
        score = max(score, 20)
    score = min(score, 95)

    gaps = [row["skill"] for row in skill_evidence if row["rating"] == "gap"]
    strengths = [row["skill"] for row in skill_evidence if row["rating"] == "strong"][:3]
    return score, skill_evidence, gaps, strengths, matched_count, len(required)


async def generate_match_briefs(
    candidate: dict,
    job_title: str,
    required_skills: list,
    jd_text: str,
) -> dict | None:
    candidate_chunks = candidate.get("chunks", []) if isinstance(candidate, dict) else []
    skill_evidence = candidate.get("skill_evidence", []) if isinstance(candidate, dict) else []
    model = os.getenv("GROQ_MODEL_70B", "llama-3.3-70b-versatile")
    brief_any = await groq_chat_json(
        system=BRIEF_SYSTEM_PROMPT,
        user=BRIEF_USER_TEMPLATE.format(
            job_title=job_title,
            required_skills=required_skills,
            candidate_chunks_formatted=json.dumps(candidate_chunks)[:12000],
            skill_evidence_formatted=json.dumps(skill_evidence)[:12000],
        ),
        model=model,
        temperature=0.2,
    )
    if isinstance(brief_any, str):
        brief_any = safe_json_parse(brief_any)
    if not isinstance(brief_any, dict):
        raise ValueError("Brief response is not a JSON object")
    return {
        "recruiter_brief": brief_any.get("recruiter_brief", {}),
        "candidate_brief": brief_any.get("candidate_brief", {}),
    }


async def scoring_node(state: TrustHireState) -> TrustHireState:
    out: TrustHireState = {"match_status": "scoring"}
    required_skills = state.get("required_skills", []) or []
    preferred_skills = state.get("preferred_skills", []) or []
    jd_text = (state.get("jd_text") or "").strip()
    aggregated_candidates = state.get("aggregated_candidates", []) or []
    print(f"[scoring] aggregated_candidates received: {len(aggregated_candidates)}")
    model = os.getenv("GROQ_MODEL_70B", "llama-3.3-70b-versatile")

    try:
        bias_any = await groq_chat_json(
            system="Return ONLY valid JSON.",
            user=BIAS_PROMPT_TEMPLATE.format(jd_text=jd_text[:6000]),
            model=model,
            temperature=0.1,
        )
        if isinstance(bias_any, str):
            try:
                bias_any = extract_first_json(bias_any)
            except Exception:
                bias_any = {}
        bias_report = bias_any if isinstance(bias_any, dict) else {}
    except Exception:
        bias_report = {"bias_flags": [], "bias_risk": "low", "bias_penalty": 0, "cleaned_suggestion": ""}

    bias_penalty = int(bias_report.get("bias_penalty", 0) or 0)
    bias_penalty = max(0, min(15, bias_penalty))
    jd_summary = jd_text[:500]

    scored_candidates: list[dict[str, Any]] = []
    explainability_cards: list[dict[str, Any]] = []

    for idx, candidate in enumerate(aggregated_candidates[:20]):
        user_id = candidate.get("user_id")
        chunks = candidate.get("chunks", [])
        profile = candidate.get("profile", {}) if isinstance(candidate.get("profile"), dict) else {}
        candidate_profile_context = {
            "education_level": profile.get("education_level"),
            "education_field": profile.get("education_field"),
            "years_of_experience": profile.get("years_of_experience"),
            "certifications": profile.get("certifications", []),
        }

        use_groq_for_candidate = USE_GROQ_SCORING and idx < 5

        if use_groq_for_candidate:
            print(f"[scoring] tier1 groq: user_id={user_id} idx={idx}")
            if idx > 0:
                await asyncio.sleep(3)
            prompt = SCORING_USER_TEMPLATE.format(
                required_skills=required_skills,
                jd_summary=jd_summary,
                candidate_chunks_formatted=json.dumps(chunks)[:12000],
                candidate_profile_context=json.dumps(candidate_profile_context),
            )
            scoring_failed = False
            try:
                try:
                    payload_any = await groq_chat_json(
                        system=SCORING_SYSTEM_PROMPT,
                        user=prompt,
                        model=model,
                        temperature=0.1,
                    )
                except Exception as groq_exc:
                    err_text = str(groq_exc).lower()
                    if "429" in err_text or "too many requests" in err_text:
                        print("[scoring] rate limited, waiting 20s before retry")
                        await asyncio.sleep(20)
                        payload_any = await groq_chat_json(
                            system=SCORING_SYSTEM_PROMPT,
                            user=prompt,
                            model=model,
                            temperature=0.1,
                        )
                    else:
                        raise
                if isinstance(payload_any, str):
                    try:
                        payload_any = extract_first_json(payload_any)
                    except Exception as parse_exc:
                        print(
                            f"[scoring] groq parse failed user_id={user_id} idx={idx} "
                            f"error={parse_exc} raw_preview={str(payload_any)[:300]!r}"
                        )
                        payload_any = {}
                        scoring_failed = True
                payload = payload_any if isinstance(payload_any, dict) else {}
                if not payload:
                    print(f"[scoring] groq returned empty/invalid payload user_id={user_id} idx={idx}")
                    scoring_failed = True
            except Exception as exc:
                print(f"[scoring] groq scoring failed user_id={user_id} idx={idx} error={exc}")
                payload = {}
                scoring_failed = True

            if scoring_failed:
                overall_score, skill_evidence, gaps, strengths, matched_count, total_required = _fallback_demo_score(
                    required_skills, preferred_skills, chunks
                )
                print(
                    f"[scoring] fallback: user_id={user_id} score={overall_score} matched={matched_count}/{total_required} skills"
                )
                hire_recommendation = "strong" if overall_score >= 75 else ("moderate" if overall_score >= 55 else "weak")
                recommendation_reason = "Fallback scoring from extracted skill evidence."
                education_match = "medium"
                education_note = "Fallback: education context not reliably scored."
                experience_match = "medium"
                experience_note = "Fallback: experience context not reliably scored."
            else:
                overall_score = int(payload.get("overall_score", 0) or 0)
                skill_evidence = payload.get("skill_evidence", [])
                gaps = payload.get("gaps", [])
                strengths = payload.get("strengths", [])
                hire_recommendation = str(payload.get("hire_recommendation", "moderate"))
                recommendation_reason = str(payload.get("recommendation_reason", "Fallback scoring."))
                education_match = str(payload.get("education_match", "medium"))
                education_note = str(payload.get("education_note", ""))
                experience_match = str(payload.get("experience_match", "medium"))
                experience_note = str(payload.get("experience_note", ""))
        else:
            overall_score, skill_evidence, gaps, strengths, matched_count, total_required = _fallback_demo_score(
                required_skills, preferred_skills, chunks
            )
            print(f"[scoring] fallback: user_id={user_id} score={overall_score} matched={matched_count}/{total_required} skills")
            hire_recommendation = "strong" if overall_score >= 75 else ("moderate" if overall_score >= 55 else "weak")
            recommendation_reason = "Chunk-based fallback scoring for demo throughput."
            education_match = "medium"
            education_note = "Vector fallback scoring."
            experience_match = "medium"
            experience_note = "Vector fallback scoring."

        if not isinstance(skill_evidence, list):
            skill_evidence = []
        strong_count = sum(
            1 for row in skill_evidence if isinstance(row, dict) and str(row.get("rating", "")).lower() == "strong"
        )
        if overall_score < 20 and strong_count >= 3:
            corrected_score = calculate_score_from_evidence(skill_evidence)
            overall_score = corrected_score
            print(f"[scoring] score override: corrected to {corrected_score}")

        final_score = max(0, overall_score - bias_penalty)
        scored = {
            "user_id": user_id,
            "overall_score": overall_score,
            "final_score": final_score,
            "band": _band(final_score),
            "skill_evidence": skill_evidence if isinstance(skill_evidence, list) else [],
            "education_match": education_match,
            "education_note": education_note,
            "experience_match": experience_match,
            "experience_note": experience_note,
            "gaps": gaps if isinstance(gaps, list) else [],
            "strengths": strengths if isinstance(strengths, list) else [],
            "hire_recommendation": hire_recommendation,
            "recommendation_reason": recommendation_reason,
        }
        scored_candidates.append(scored)

        cards: list[dict[str, Any]]
        if use_groq_for_candidate:
            try:
                cards_any = await groq_chat_json(
                    system="Return ONLY valid JSON.",
                    user=EXPLAINABILITY_PROMPT.format(
                        skill_evidence_json=json.dumps(scored["skill_evidence"])[:8000],
                        chunks=json.dumps(chunks)[:8000],
                    ),
                    model=model,
                    temperature=0.1,
                )
                if isinstance(cards_any, str):
                    cards_text = re.sub(r"```json|```", "", cards_any).strip()
                    start = cards_text.find("[")
                    end = cards_text.rfind("]")
                    if start != -1 and end != -1 and end > start:
                        try:
                            cards_any = json.loads(cards_text[start : end + 1])
                        except Exception:
                            cards_any = []
                    else:
                        cards_any = []
                cards = cards_any if isinstance(cards_any, list) else []
            except Exception:
                cards = []
        else:
            cards = []
        if not cards:
            cards = [
                {
                    "skill": row.get("skill", ""),
                    "display_text": row.get("evidence", "No evidence found"),
                    "rating": row.get("rating", "gap"),
                    "github_link": None,
                }
                for row in scored["skill_evidence"][:8]
            ]
        education_rating = str(scored.get("education_match", "medium")).lower()
        if education_rating not in {"strong", "medium", "gap"}:
            education_rating = "medium"
        experience_rating = str(scored.get("experience_match", "medium")).lower()
        if experience_rating not in {"strong", "medium", "gap"}:
            experience_rating = "medium"
        education_text = str(scored.get("education_note", "")).strip() or "Education requirement assessment available."
        experience_text = str(scored.get("experience_note", "")).strip() or "Experience requirement assessment available."
        education_card = {
            "skill": "Education",
            "rating": education_rating,
            "display_text": education_text,
            "github_link": None,
        }
        experience_card = {
            "skill": "Experience",
            "rating": experience_rating,
            "display_text": experience_text,
            "github_link": None,
        }
        cards = [education_card, experience_card] + cards
        for card in cards:
            if isinstance(card, dict):
                explainability_cards.append({"user_id": user_id, **card})

        if use_groq_for_candidate:
            await asyncio.sleep(3)

    print(
        f"[scoring] completed scoring. scored_candidates={len(scored_candidates)} "
        f"explainability_cards={len(explainability_cards)}"
    )
    out["scored_candidates"] = scored_candidates
    out["explainability_cards"] = explainability_cards
    out["bias_report"] = bias_report
    return {**state, **out}
