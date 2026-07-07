#!/usr/bin/env python3
"""Evaluate the fine-tuned VLM on a chat-format SFT split (test.jsonl / test_style.jsonl).

For each example: send the sketch + its instruction to a served, OpenAI-compatible
VLM endpoint, take the predicted JSON, and compare it to the ground-truth JSON the
example was built from. Reports the exact-match rate and, when the output is not
exact, how far off it was in characters (Levenshtein edit distance between the
predicted and target JSON strings).

The distance is measured on the model's JSON re-serialized in the same compact form
as the training target, so incidental whitespace/code-fences don't count as
differences — only content does. If the model returns something unparseable, the
distance falls back to its raw text vs. the target.

    # 1. serve the fine-tuned model with an OpenAI-compatible endpoint, e.g.:
    #    swift deploy --adapters <checkpoint>        (or: vllm serve <checkpoint>)
    # 2. score a split:
    python3 tools/eval_vlm.py --data dataset/sft/test.jsonl       --vlm-model <served-name>
    python3 tools/eval_vlm.py --data dataset/sft/test_style.jsonl --vlm-model <served-name>
"""
import argparse
import base64
import json
import os
import statistics
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sketch_server import extract_json   # tolerant {...} extractor (fences/prose ok)


def levenshtein(a: str, b: str) -> int:
    """Character edit distance (insert / delete / substitute) between two strings."""
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def compact(spec) -> str:
    """Serialize a spec exactly as make_sft_data serializes the training target."""
    return json.dumps(spec, separators=(",", ":"), ensure_ascii=False)


def _instruction(user_content: str) -> str:
    # the SFT user turn is "<image>\n<prompt>"; the API carries the image separately
    return user_content.split("\n", 1)[1] if user_content.startswith("<image>") else user_content


def predict(vlm_url, model, image_path, instruction, max_new_tokens=1024, timeout=120):
    """One OpenAI-compatible chat completion: image first, instruction second (the
    training order), greedy (temperature 0). Returns the reply text."""
    with open(image_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    body = json.dumps({
        "model": model, "temperature": 0, "max_tokens": max_new_tokens,
        "messages": [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}},
            {"type": "text", "text": instruction},
        ]}],
    }).encode()
    req = urllib.request.Request(vlm_url.rstrip("/") + "/chat/completions", data=body,
                                headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)["choices"][0]["message"]["content"]


def score_reply(reply: str, target: str) -> dict:
    """Compare one model reply against the target JSON string."""
    pred, valid = None, False
    try:
        pred = compact(extract_json(reply))
        valid = True
    except Exception:
        pass
    if valid:
        dist = levenshtein(pred, target)
        exact = pred == target
    else:
        dist = levenshtein(reply.strip(), target)
        exact = False
    return {"json_valid": valid, "exact": exact, "char_dist": dist,
            "norm_dist": dist / max(len(target), 1), "target_len": len(target)}


def evaluate(data_path, vlm_url, model, max_new_tokens=1024, limit=None):
    with open(data_path) as f:
        records = [json.loads(ln) for ln in f if ln.strip()]
    if limit:
        records = records[:limit]
    rows = []
    for i, rec in enumerate(records):
        image = rec["images"][0]
        target = rec["messages"][1]["content"]
        instruction = _instruction(rec["messages"][0]["content"])
        try:
            reply = predict(vlm_url, model, image, instruction, max_new_tokens)
        except Exception as e:
            rows.append({"image": image, "json_valid": False, "exact": False,
                         "char_dist": len(target), "norm_dist": 1.0,
                         "target_len": len(target),
                         "error": "%s: %s" % (type(e).__name__, e)})
        else:
            rows.append({"image": image, **score_reply(reply, target)})
        print("\r  %d/%d" % (i + 1, len(records)), end="", flush=True)
    print()
    return rows


def aggregate(rows) -> dict:
    n = len(rows)
    dists = [r["char_dist"] for r in rows]
    d = max(n, 1)
    return {
        "n": n,
        "json_valid_rate": sum(r["json_valid"] for r in rows) / d,
        "exact_match_rate": sum(r["exact"] for r in rows) / d,
        "mean_char_dist": statistics.mean(dists) if dists else 0.0,
        "median_char_dist": statistics.median(dists) if dists else 0.0,
        "mean_norm_dist": statistics.mean(r["norm_dist"] for r in rows) if rows else 0.0,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="a chat SFT split (test.jsonl / test_style.jsonl)")
    ap.add_argument("--vlm-url", default="http://127.0.0.1:8000/v1")
    ap.add_argument("--vlm-model", required=True)
    ap.add_argument("--max-new-tokens", type=int, default=1024)
    ap.add_argument("--limit", type=int, default=None, help="evaluate only the first N examples")
    ap.add_argument("--out", default=None, help="results JSON (default: <data>_results.json)")
    args = ap.parse_args()

    rows = evaluate(args.data, args.vlm_url, args.vlm_model, args.max_new_tokens, args.limit)
    agg = aggregate(rows)
    print("\n%s" % os.path.basename(args.data))
    for k, v in agg.items():
        print("  %-22s %s" % (k, ("%.3f" % v if isinstance(v, float) else v)))

    out = args.out or (os.path.splitext(args.data)[0] + "_results.json")
    with open(out, "w") as f:
        json.dump({"aggregate": agg, "per_sample": rows}, f, indent=2)
    print("\nwrote", out)


if __name__ == "__main__":
    main()