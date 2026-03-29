from __future__ import annotations

import os

from transformers import AutoModelForCausalLM, AutoTokenizer, pipeline


SAMPLES = [
    "README: Built a FastAPI + PostgreSQL service with Docker and AWS deployment.",
    "README: React dashboard with TypeScript, auth, and analytics charts.",
    "JD: Need backend engineer with Python, SQL, AWS, and Docker experience.",
    "JD: Looking for frontend engineer with React, TypeScript, and testing.",
    "README: Trained a PyTorch model for document classification with 92% accuracy.",
]


def main() -> None:
    model_id = os.getenv("HF_MODEL_REPO", "outputs/trusthire-8b-merged")
    tokenizer = AutoTokenizer.from_pretrained(model_id)
    model = AutoModelForCausalLM.from_pretrained(model_id)
    gen = pipeline("text-generation", model=model, tokenizer=tokenizer, max_new_tokens=220)

    for i, text in enumerate(SAMPLES, start=1):
        prompt = (
            "Extract skills into strict JSON.\n\n"
            f"Input:\n{text}\n\n"
            "Output:"
        )
        out = gen(prompt)[0]["generated_text"]
        print(f"\n=== SAMPLE {i} ===")
        print(out)


if __name__ == "__main__":
    main()

