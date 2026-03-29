from __future__ import annotations

import argparse
import os

from unsloth import FastLanguageModel


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--push-to-hub", default=None)
    args = parser.parse_args()

    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name="unsloth/Meta-Llama-3.1-8B-Instruct",
        max_seq_length=2048,
        load_in_4bit=True,
    )
    model = FastLanguageModel.get_peft_model(model)
    model.load_adapter("outputs/trusthire-lora")

    save_dir = "outputs/trusthire-8b-merged"
    model.save_pretrained_merged(save_dir, tokenizer, save_method="merged_16bit")
    tokenizer.save_pretrained(save_dir)
    print(f"Merged model saved to {save_dir}")

    if args.push_to_hub:
        token = os.getenv("HF_TOKEN")
        model.push_to_hub_merged(args.push_to_hub, tokenizer=tokenizer, token=token)
        tokenizer.push_to_hub(args.push_to_hub, token=token)
        print(f"Pushed to hub: {args.push_to_hub}")


if __name__ == "__main__":
    main()
