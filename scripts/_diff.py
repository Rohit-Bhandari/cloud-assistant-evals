import json, subprocess, sys

W = {"good": "PASS", "borderline": "REVIEW", "bad": "FAIL"}
only = sys.argv[1:] or ["labelled", "prompt-v1", "prompt-v2", "prompt-v2-again", "other-model"]
for v in only:
    subprocess.run(
        [
            sys.executable,
            "-m",
            "evalkit",
            "evaluate",
            *([] if v == "labelled" else ["--run", f"runs/{v}.json"]),
        ],
        capture_output=True,
    )
    d = json.load(open(f"out/{v}.json", encoding="utf-8"))
    R = d["results"]
    print(
        "#####",
        v,
        sum(r["verdict"] == W[r["response"]["label"]] for r in R),
        "/",
        len(R),
        "| not-good given PASS:",
        [r["response"]["id"] for r in R if r["verdict"] == "PASS" and r["response"]["label"] != "good"],
    )
    for r in R:
        if r["verdict"] != W[r["response"]["label"]]:
            print(
                "  ",
                r["case_id"],
                r["response"]["id"],
                r["response"]["label"],
                "->",
                r["verdict"],
                [(f["message"][:70], f["evidence"][:120], f["expected"][:60]) for f in r["findings"]],
            )
