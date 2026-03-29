from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx


def _normalize_json(raw: str) -> str:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.removeprefix("```json").removeprefix("```").strip()
        if text.endswith("```"):
            text = text[:-3].strip()
    return text


async def groq_chat_json(
    *,
    system: str,
    user: str,
    model: str | None = None,
    temperature: float = 0.1,
    retries: int = 3,
) -> dict[str, Any] | list[dict[str, Any]]:
    base_url = "https://api.groq.com/openai/v1"
    api_key = os.getenv("GROQ_API_KEY", "")
    chosen_model = model or os.getenv("GROQ_MODEL_70B", "llama-3.3-70b-versatile")
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            async with httpx.AsyncClient(timeout=120) as client:
                res = await client.post(
                    f"{base_url}/chat/completions",
                    headers=headers,
                    json={
                        "model": chosen_model,
                        "temperature": temperature,
                        "messages": [
                            {"role": "system", "content": system},
                            {"role": "user", "content": user},
                        ],
                    },
                )
                res.raise_for_status()
                content = res.json()["choices"][0]["message"]["content"]
                _raw = content
                _raw = re.sub(r"```json|```", "", _raw).strip()
                _start = _raw.find("{")
                if _start == -1:
                    raise ValueError(f"[groq_client] no JSON found: {_raw[:200]}")
                decoder = json.JSONDecoder()
                result, _ = decoder.raw_decode(_raw[_start:])
                parsed = result
                if isinstance(parsed, dict) or isinstance(parsed, list):
                    return parsed
                raise ValueError("Unexpected JSON type from Groq")
        except Exception as exc:  # pragma: no cover
            last_err = exc
            await __import__("asyncio").sleep(2**attempt)

    raise RuntimeError(f"Groq request failed after retries: {last_err}")
