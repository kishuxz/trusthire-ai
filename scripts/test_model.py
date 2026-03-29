from __future__ import annotations

import os

from transformers import AutoModelForCausalLM, AutoTokenizer, pipeline


SAMPLES = [
    "Built a FastAPI service with PostgreSQL and Redis caching for 20k DAU.",
    "Created a React + TypeScript dashboard with role-based access.",
    "JD: Looking for backend engineer with Python, AWS, Docker, and CI/CD.",
    "JD: Need senior frontend dev with Next.js and testing expertise.",
    "README: Trained a vision model with PyTorch, achieving 92% accuracy.",
]


def main() -> None:
    model_id = os.getenv("HF_MODEL_REPO", "your-username/trusthire-8b")
    tokenizer = AutoTokenizer.from_pretrained(model_id)
    model = AutoModelForCausalLM.from_pretrained(model_id)
    pipe = pipeline("text-generation", model=model, tokenizer=tokenizer, max_new_tokens=220)
    for i, text in enumerate(SAMPLES, start=1):
        prompt = (
            "Extract structured hiring skills as JSON.\n\n"
            f"Input:\n{text}\n\nOutput:"
        )
        out = pipe(prompt)[0]["generated_text"]
        print(f"\n=== SAMPLE {i} ===")
        print(out)


if __name__ == "__main__":
    main()
