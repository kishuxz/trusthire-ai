from __future__ import annotations

import os

from datasets import load_dataset
from trl import SFTTrainer, SFTConfig
from unsloth import FastLanguageModel


def format_example(example: dict) -> str:
    return (
        "### Instruction:\n"
        f"{example['instruction']}\n\n"
        "### Input:\n"
        f"{example['input']}\n\n"
        "### Response:\n"
        f"{example['output']}"
    )


def main() -> None:
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name="unsloth/Meta-Llama-3.1-8B-Instruct",
        max_seq_length=2048,
        dtype=None,
        load_in_4bit=True,
    )
    model = FastLanguageModel.get_peft_model(
        model,
        r=16,
        lora_alpha=16,
        lora_dropout=0.05,
        target_modules=[
            "q_proj",
            "k_proj",
            "v_proj",
            "o_proj",
            "gate_proj",
            "up_proj",
            "down_proj",
        ],
    )

    dataset = load_dataset("json", data_files="train.jsonl", split="train")
    dataset = dataset.map(lambda x: {"text": format_example(x)})

    trainer = SFTTrainer(
        model=model,
        tokenizer=tokenizer,
        train_dataset=dataset,
        args=SFTConfig(
            output_dir="outputs/trusthire-lora",
            num_train_epochs=3,
            per_device_train_batch_size=4,
            gradient_accumulation_steps=4,
            learning_rate=2e-4,
            max_seq_length=2048,
            logging_steps=10,
            save_steps=200,
            bf16=True,
            fp16=False,
        ),
        dataset_text_field="text",
    )
    trainer.train()
    trainer.save_model("outputs/trusthire-lora")
    tokenizer.save_pretrained("outputs/trusthire-lora")
    print("Training complete.")


if __name__ == "__main__":
    main()
