#!/usr/bin/env python3
"""LAN sketch → level server.

Serves a stylus-friendly drawing page; each submitted sketch is saved to
dataset/inbox/, converted to a level JSON by the fine-tuned VLM (any
OpenAI-compatible /chat/completions endpoint — `swift deploy` or vLLM), repaired,
and written as a playable scenes/community_NNN.tscn that the game's
"Community" menu chip picks up.

Usage:
    python3 tools/sketch_server.py --vlm-model <served-model-name> \
        [--vlm-url http://127.0.0.1:8000/v1] [--port 8080] [--w 34 --h 19]

Then open http://<this-machine-ip>:<port> on the tablet (same Wi-Fi).
"""
import argparse
import base64
import json
import os
import re
import sys
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_sft_data import SFT_PROMPT
from tscn_from_json import build_tscn

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INBOX = os.path.join(ROOT, "dataset", "inbox")
SCENES = os.path.join(ROOT, "scenes")


def extract_json(text):
    """Model reply -> dict. Tolerates code fences / prose around the object."""
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if not m:
        raise ValueError("no JSON object in model reply")
    return json.loads(m.group(0))


def _clamp(v, lo, hi):
    return max(lo, min(hi, int(v)))


def _cell(d, w, h):
    """{'col','row'} clamped into the grid, or None if malformed."""
    try:
        return {"col": _clamp(d["col"], 0, w - 1), "row": _clamp(d["row"], 0, h - 1)}
    except (KeyError, TypeError, ValueError):
        return None


def repair_spec(spec, name, w, h):
    """Force the invariants build_tscn and the game rely on; clamp everything
    into the w x h grid; drop malformed entries rather than failing."""
    spec["name"] = name
    spec["biome"] = "GrassLand"
    spec["width_tiles"] = w
    spec["height_tiles"] = h
    spec["props"] = []
    spec["has_water"] = bool(spec.get("has_water", True))
    try:
        spec["waterline_row"] = _clamp(spec.get("waterline_row", h), 1, h)
    except (TypeError, ValueError):
        spec["waterline_row"] = h

    shapes = []
    for s in spec.get("terrain_shapes") or []:
        try:
            if s["type"] in ("ground", "platform"):
                a, b = sorted((_clamp(s["col_start"], 0, w - 1),
                               _clamp(s["col_end"], 0, w - 1)))
                shapes.append({"type": s["type"], "row": _clamp(s["row"], 0, h - 1),
                               "col_start": a, "col_end": b})
        except (KeyError, TypeError, ValueError):
            pass
    spec["terrain_shapes"] = shapes

    spawn = _cell(spec.get("player_spawn") or {}, w, h)
    spec["player_spawn"] = spawn or {"col": 1, "row": spec["waterline_row"] - 2}

    items = []
    for it in spec.get("items") or []:
        if isinstance(it, dict) and it.get("type") in ("coin", "chest"):
            c = _cell(it, w, h)
            if c:
                items.append({"type": it["type"], **c})
    spec["items"] = items

    enemies = []
    for e in spec.get("enemies") or []:
        c = _cell(e if isinstance(e, dict) else {}, w, h)
        if c:
            enemies.append(c)
    spec["enemies"] = enemies

    # build_tscn hard-requires both doors; default them near start / far end.
    for key, default_col in (("save_door", 2), ("exit_door", w - 2)):
        c = _cell(spec.get(key) or {}, w, h)
        c = c or {"col": default_col, "row": spec["player_spawn"]["row"]}
        spec[key] = {**c, "target_scene": ""}
    return spec


def next_name(inbox=None):
    """First free community_NNN slot, judged by inbox PNGs."""
    inbox = inbox or INBOX
    os.makedirs(inbox, exist_ok=True)
    taken = {f[:-4] for f in os.listdir(inbox) if f.endswith(".png")}
    n = 0
    while "community_%03d" % n in taken:
        n += 1
    return "community_%03d" % n


def sft_prompt(w, h):
    # Same substitution make_sft_data uses at train time — keep in lockstep.
    return SFT_PROMPT.replace("{W}", str(w)).replace("{H}", str(h))


def call_vlm(vlm_url, model, png_bytes, w, h, timeout=120):
    """OpenAI-compatible chat completion with the sketch attached (image turn
    first, instruction second — the SFT training order). Returns reply text."""
    body = json.dumps({
        "model": model,
        "temperature": 0,
        "messages": [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url":
                "data:image/png;base64," + base64.b64encode(png_bytes).decode()}},
            {"type": "text", "text": sft_prompt(w, h)},
        ]}],
    }).encode()
    req = urllib.request.Request(
        vlm_url.rstrip("/") + "/chat/completions", data=body,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        reply = json.load(resp)
    return reply["choices"][0]["message"]["content"]
