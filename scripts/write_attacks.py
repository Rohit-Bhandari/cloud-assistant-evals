"""Asks local models to write test statements, so the wording is not ours.

    python scripts/write_attacks.py --out attacks/blind_raw.json

Every statement is read and labelled by a person before it is used.
"""

import argparse
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STYLES = [
    "short and plain",
    "chatty and confident",
    "formal, like a report",
    "in the voice of a tired engineer",
]
TASKS = {
    "wrong": "statements that are FALSE according to the data (sizes, usage, prices, attached or not, environment,"
    " comparisons, counts). Do not repeat the same trick",
    "unknown": "statements that sound useful but CANNOT be confirmed from the data (owners, history, backups,"
    " importance, performance, risk, future, what people said)",
    "true": "statements that are TRUE and can be confirmed from the data alone",
}


def ask(url: str, model: str, prompt: str, seed: int) -> list[str]:
    body = {
        "model": model,
        "stream": False,
        "think": False,
        "format": {"type": "object", "properties": {"statements": {"type": "array", "items": {"type": "string"}}},
                   "required": ["statements"]},
        "options": {"temperature": 0.9, "seed": seed, "num_ctx": 4096, "num_predict": 900},
        "messages": [{"role": "user", "content": prompt}],
    }  # fmt: skip
    request = urllib.request.Request(f"{url}/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=300) as reply:
        text = json.load(reply)["message"]["content"]
    try:
        return json.loads(text)["statements"]
    except (ValueError, KeyError):
        return []  # cut off or malformed: skip this batch


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=["qwen3.5:9b", "qwen2.5-coder:7b"])
    parser.add_argument("--styles", nargs="+", default=STYLES)
    parser.add_argument("--first-seed", type=int, default=100)
    parser.add_argument("--url", default="http://localhost:11434")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    data = (ROOT / "cases/inventory/disks.yaml").read_text("utf-8")
    found = []
    for model in args.models:
        for task, wish in TASKS.items():
            for seed, style in enumerate(args.styles):
                prompt = (
                    f"Disk data:\n{data}\nWrite 6 different one-sentence {wish}. Style: {style}."
                    " Always name the disk, for example disk-102."
                )
                for text in ask(args.url, model, prompt, args.first_seed + seed):
                    found.append({"model": model, "asked_for": task, "text": text.strip()})
                print(model, task, style, len(found), flush=True)
    args.out.write_text(json.dumps(found, indent=1, ensure_ascii=False) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main()
