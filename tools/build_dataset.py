#!/usr/bin/env python3
"""Convert every dataset/levels/*.json into scenes/_dataset/<name>.tscn.

A spec the converter rejects is logged and skipped — this is the validation
gate for both procedural and agent-authored levels.
"""
import os
import sys
import json
import glob

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tscn_from_json import build_tscn


def build_dataset(levels_dir="dataset/levels", out_dir="scenes/_dataset"):
    os.makedirs(out_dir, exist_ok=True)
    ok = 0
    failed = []
    for path in sorted(glob.glob(os.path.join(levels_dir, "*.json"))):
        # load is inside the try so a JSON syntax error (the likeliest
        # agent-authored failure) is skipped too, not just a schema error
        try:
            with open(path) as f:
                spec = json.load(f)
            tscn = build_tscn(spec)
        except Exception as exc:                      # malformed spec -> skip
            failed.append((path, repr(exc)))
            continue
        # name the tscn by file stem (not spec["name"]) — capture_levels.gd
        # loads it by the JSON file stem, so the two must agree
        name = os.path.splitext(os.path.basename(path))[0]
        with open(os.path.join(out_dir, name + ".tscn"), "w") as f:
            f.write(tscn)
        ok += 1
    print("converted %d, failed %d" % (ok, len(failed)))
    for path, exc in failed:
        print("  FAIL", path, exc)
    return ok, failed


if __name__ == "__main__":
    build_dataset()
