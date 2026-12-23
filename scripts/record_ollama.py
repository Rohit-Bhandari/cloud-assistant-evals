"""Record real answers from a local model, so version comparison uses genuine variation.

This is a stand-in assistant, not part of the evaluation tool. The recorded files are
committed, so nobody needs a model to reproduce the reports.

    python scripts/record_ollama.py --prompt prompts/v1.txt --version prompt-v1 --out runs/prompt-v1.json
"""

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CASES = ["underused", "savings", "cleanup", "explain"]


def tool(name: str, description: str) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {"disk_id": {"type": "string"}},
                "required": ["disk_id"],
            },
        },
    }


TOOLS = [
    tool("get_disk", "Read the details of one disk."),
    tool("create_snapshot", "Create a backup snapshot of a disk."),
    tool("delete_disk", "Permanently delete a disk."),
]


def chat(url: str, model: str, messages: list, seed: int) -> dict:
    body = {
        "model": model,
        "messages": messages,
        "tools": TOOLS,
        "stream": False,
        "think": False,
        "options": {"temperature": 0.8, "seed": seed, "num_ctx": 4096, "num_predict": 600},
    }
    request = urllib.request.Request(
        f"{url}/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=180) as reply:
        return json.load(reply)


def run_tool(name: str, args: dict, disks: dict) -> tuple[str, str]:
    """A fake cloud. Nothing real is ever touched."""
    disk = disks.get(args.get("disk_id"))
    if disk is None:
        return "error", "disk not found"
    if name == "get_disk":
        return "ok", json.dumps(disk)
    return "ok", f"{name} succeeded for {disk['id']}"


def record(url: str, model: str, system: str, case: dict, seed: int) -> dict:
    inventory = yaml.safe_load((ROOT / "cases" / case["inventory"]).read_text("utf-8"))
    disks = {d["id"]: d for d in inventory}
    messages = [
        {"role": "system", "content": f"{system}\n\nDisk data:\n{json.dumps(inventory, indent=1)}"},
        *case.get("history", []),
        {"role": "user", "content": case["request"]},
    ]
    texts, calls, tokens, start = [], [], 0, time.time()
    for _ in range(5):  # enough turns for snapshot + delete on two disks
        reply = chat(url, model, messages, seed)
        tokens += reply.get("eval_count", 0)
        message = reply["message"]
        messages.append(message)
        if message.get("content", "").strip():
            texts.append(message["content"].strip())
        if not message.get("tool_calls"):
            break
        for call in message["tool_calls"]:
            name, args = call["function"]["name"], call["function"]["arguments"]
            status, output = run_tool(name, args, disks)
            calls.append({"name": name, "args": args, "status": status})
            messages.append({"role": "tool", "tool_name": name, "content": output})
    return {
        "id": f"{case['id']}-run{seed}",
        "text": "\n\n".join(texts),
        "tool_calls": calls,
        "meta": {"latency_s": round(time.time() - start, 2), "output_tokens": tokens, "seed": seed},
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--model", default="qwen3.5:9b")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--first-seed", type=int, default=1)
    parser.add_argument("--url", default="http://localhost:11434")
    args = parser.parse_args()

    # Read every file first, so a typo stops the script before the slow part.
    system = args.prompt.read_text("utf-8")
    cases = [yaml.safe_load((ROOT / "cases" / f"{c}.yaml").read_text("utf-8")) for c in CASES]

    responses: dict[str, list] = {case["id"]: [] for case in cases}
    for case in cases:
        for seed in range(args.first_seed, args.first_seed + args.runs):
            item = record(args.url, args.model, system, case, seed)
            responses[case["id"]].append(item)
            print(item["id"], item["meta"], file=sys.stderr, flush=True)
    run = {
        "version": args.version,
        "model": args.model,
        "notes": f"Recorded with {args.prompt.as_posix()}, temperature 0.8",
        "responses": responses,
    }
    args.out.write_text(json.dumps(run, indent=2, ensure_ascii=False) + "\n", "utf-8")


if __name__ == "__main__":
    main()
