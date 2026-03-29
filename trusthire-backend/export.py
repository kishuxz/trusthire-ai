from __future__ import annotations

import argparse
import os

from unsloth import FastLanguageModel

BASE_MODEL = "unsloth/Meta-Llama-3.1-8B-Instruct"
ADAPTER_DIR = "outputs/trusthire-lora"
MERGED_DIR = "outputs/trusthire-8b-merged"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--push-to-hub", default=None, help="HF repo id, e.g. your-hf-username/trusthire-8b")
    args = parser.parse_args()

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=BASE_MODEL,
        max_seq_length=2048,
        load_in_4bit=True,
    )
    model.load_adapter(ADAPTER_DIR)

    # Merge LoRA into base weights.
    model.save_pretrained_merged(MERGED_DIR, tokenizer, save_method="merged_16bit")
    tokenizer.save_pretrained(MERGED_DIR)
    print(f"Merged model saved to {MERGED_DIR}")

    if args.push_to_hub:
        hf_token = os.getenv("HF_TOKEN")
        model.push_to_hub_merged(args.push_to_hub, tokenizer=tokenizer, token=hf_token)
        tokenizer.push_to_hub(args.push_to_hub, token=hf_token)
        print(f"Pushed merged model to {args.push_to_hub}")


if __name__ == "__main__":
    main()

