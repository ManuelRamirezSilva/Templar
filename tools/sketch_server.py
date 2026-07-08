#!/usr/bin/env python3
"""LAN sketch → level server.

Serves a stylus-friendly drawing page. Each submitted sketch is saved to
dataset/inbox/, converted to a level JSON by the fine-tuned VLM (any
OpenAI-compatible /chat/completions endpoint — `swift deploy` or vLLM), repaired,
and written as a playable .tscn the game's menu picks up. Two flows:

  Community (POST /sketch): one drawing -> scenes/community_NNN.tscn, a single
      drop-in level the "Community" chip plays newest-first.
  Create   (POST /create + POST /order): the user draws several levels, picks a
      biome per level, and drag-drop orders them. Each level is a
      scenes/create_NNN.tscn; /order writes scenes/creation.json (the ordered
      playlist) that the game's "Create" chip plays in that order.

The biome is chosen on the page and applied after the VLM, so one model serves
every biome; the user never has to draw the biome into the sketch.

Usage:
    python3 tools/sketch_server.py \
        [--vlm-model <served-name>]  # default: auto-detected from /v1/models
        [--vlm-url http://127.0.0.1:8000/v1] [--port 8080] [--w 34 --h 19]

Then open http://<this-machine-ip>:<port> on the tablet (same Wi-Fi).
"""
import argparse
import base64
import glob
import json
import os
import random
import re
import shutil
import sys
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from make_sft_data import SFT_PROMPT
from tscn_from_json import build_tscn, BIOMES, PLATFORM_THICKNESS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INBOX = os.path.join(ROOT, "dataset", "inbox")
SCENES = os.path.join(ROOT, "scenes")
# One folder per inference run: the original sketch once + every inference's
# spec in play order (01_infer_005.json, 02_infer_006.json, ...).
RUNS = os.path.join(ROOT, "dataset", "runs")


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


def _solid_cells(spec):
    """Occupied tile set, mirroring tscn_from_json._expand_shapes' fill rules
    (ground fills down to the waterline, platforms PLATFORM_THICKNESS rows)."""
    bottom = spec["waterline_row"] - 1
    solid = set()
    for s in spec["terrain_shapes"]:
        r1 = bottom if s["type"] == "ground" else \
            min(s["row"] + PLATFORM_THICKNESS - 1, bottom)
        for c in range(s["col_start"], s["col_end"] + 1):
            for r in range(s["row"], r1 + 1):
                solid.add((c, r))
    return solid


def repair_spec(spec, name, w, h, biome="GrassLand"):
    """Force the invariants build_tscn and the game rely on; clamp everything
    into the w x h grid; drop malformed entries rather than failing. `biome` is
    the user's pick from the drawing page (the VLM's prediction is ignored)."""
    spec["name"] = name
    spec["biome"] = biome if biome in BIOMES else "GrassLand"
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

    # doors must stand ON the terrain, neither inside it nor floating above:
    # raise a buried door out of the mass, then drop it until it rests on the
    # surface below (VLM door rows are often off by one on hand-drawn
    # sketches). A door over a hole — no terrain anywhere below in its
    # column — keeps its predicted row.
    solid = _solid_cells(spec)
    bottom = spec["waterline_row"] - 1
    for key in ("save_door", "exit_door"):
        d = spec[key]
        while (d["col"], d["row"]) in solid and d["row"] > 0:
            d["row"] -= 1
        row = d["row"]
        while row < bottom and (d["col"], row + 1) not in solid:
            row += 1
        if (d["col"], row + 1) in solid:
            d["row"] = row
    return spec


def harden_spec(spec, level, rng=random):
    """Endless-mode difficulty ramp: level N gains N-1 extra enemies (capped)
    dropped on random free walkable tops, away from the spawn and both doors."""
    extra = min(max(level - 1, 0), 10)  # ponytail: flat cap; scale hp too if 10 feels easy
    if not extra:
        return spec
    solid = _solid_cells(spec)
    keep_off = {spec["player_spawn"]["col"],
                spec["save_door"]["col"], spec["exit_door"]["col"]}
    spots = sorted({(c, s["row"] - 1) for s in spec["terrain_shapes"]
                    for c in range(s["col_start"], s["col_end"] + 1)
                    if s["row"] > 0 and (c, s["row"] - 1) not in solid
                    and all(abs(c - k) > 2 for k in keep_off)})
    for c, r in rng.sample(spots, min(extra, len(spots))):
        spec["enemies"].append({"col": c, "row": r})
    return spec


def next_name(inbox=None, prefix="community"):
    """First free <prefix>_NNN slot, judged by inbox PNGs. Community (single-drop)
    levels use the default prefix; Create-mode levels use prefix='create'."""
    inbox = inbox or INBOX
    os.makedirs(inbox, exist_ok=True)
    taken = {f[:-4] for f in os.listdir(inbox) if f.endswith(".png")}
    n = 0
    while "%s_%03d" % (prefix, n) in taken:
        n += 1
    return "%s_%03d" % (prefix, n)


def _run_dir_for(name):
    """The run folder whose level sequence contains `name`, else None.
    Stateless on purpose: survives server restarts by scanning the files."""
    for d in glob.glob(os.path.join(RUNS, "*")):
        if glob.glob(os.path.join(d, "[0-9][0-9]_%s.json" % name)):
            return d
    return None


def save_run_level(first_of, level_name, png, spec):
    """Record `level_name` in the run that starts at (or contains) `first_of`:
    dataset/runs/<first-level>/ gets sketch.png once and NN_<level>.json per
    inference, numbered in play order."""
    d = _run_dir_for(first_of)
    if d is None:
        d = os.path.join(RUNS, first_of)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "sketch.png"), "wb") as f:
            f.write(png)
        # a follow-up for a run started before the server (re)started: pull the
        # first level's spec from the inbox so the sequence stays complete
        src = os.path.join(INBOX, first_of + ".json")
        if first_of != level_name and os.path.exists(src):
            shutil.copy(src, os.path.join(d, "01_%s.json" % first_of))
    if level_name != first_of or not glob.glob(
            os.path.join(d, "[0-9][0-9]_%s.json" % level_name)):
        seq = len(glob.glob(os.path.join(d, "[0-9][0-9]_*.json"))) + 1
        with open(os.path.join(d, "%02d_%s.json" % (seq, level_name)), "w") as f:
            json.dump(spec, f, indent=1)


def sft_prompt(w, h):
    # Same substitution make_sft_data uses at train time — keep in lockstep.
    return SFT_PROMPT.replace("{W}", str(w)).replace("{H}", str(h))


# Follow-up levels re-run the VLM on the same sketch; temperature > 0 is what
# makes the layout come out different. Tune if follow-ups look too samey/wild.
FOLLOWUP_TEMPERATURE = 0.8


def detect_model(vlm_url):
    """First served model id from <vlm_url>/models — saves guessing the name
    vLLM/swift picked (often the full checkpoint path)."""
    with urllib.request.urlopen(vlm_url.rstrip("/") + "/models", timeout=10) as r:
        return json.load(r)["data"][0]["id"]


def call_vlm(vlm_url, model, png_bytes, w, h, timeout=120, temperature=0):
    """OpenAI-compatible chat completion with the sketch attached (image turn
    first, instruction second — the SFT training order). Returns reply text."""
    body = json.dumps({
        "model": model,
        "temperature": temperature,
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


# The drawing page. Canvas is fixed at 1024x576 — render_sketch.DEFAULT_SIZE —
# so submissions match the training distribution; CSS scales it to the screen.
PAGE = r"""<!doctype html>
<html><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<title>Templar sketch</title>
<style>
  html, body { margin: 0; height: 100%; background: #222; font-family: sans-serif;
               touch-action: none; overscroll-behavior: none; }
  #bar { display: flex; flex-wrap: wrap; gap: 6px; align-items: center;
         padding: 8px; background: #333; }
  #bar button, #bar select { min-height: 40px; font-size: 15px; }
  .swatch { width: 40px; height: 40px; border: 2px solid #333; border-radius: 6px; }
  .swatch.active { border-color: #fff; }
  #wrap { display: flex; justify-content: center; padding: 8px; }
  canvas { background: #fff; max-width: 100%; height: auto; border-radius: 4px;
           touch-action: none; }
  #status { color: #ddd; margin-left: auto; padding: 0 6px; }
  #gallery { display: flex; gap: 8px; overflow-x: auto; padding: 8px;
             min-height: 8px; background: #2a2a2a; }
  .card { flex: 0 0 auto; width: 168px; background: #3a3a3a; border-radius: 6px;
          padding: 4px; cursor: grab; }
  .card.dragging { opacity: 0.4; }
  .card img { width: 100%; height: auto; border-radius: 4px; background: #fff;
              pointer-events: none; display: block; }
  .card .cap { color: #ddd; font-size: 12px; text-align: center; padding: 2px 0; }
  .card .ctrls { display: flex; gap: 4px; }
  .card .ctrls button { flex: 1; min-height: 32px; }
</style></head>
<body>
<div id="bar">
  <button id="pen">Pen</button>
  <button id="eraser">Eraser</button>
  <input id="width" type="range" min="2" max="24" value="5">
  <button id="undo">Undo</button>
  <button id="clear">Clear</button>
  <select id="biome"></select>
  <button id="build">Build level</button>
  <button id="add">Add to creation</button>
  <button id="save">Save creation</button>
  <span id="status"></span>
</div>
<div id="wrap"><canvas id="c" width="1024" height="576"></canvas></div>
<!-- Create mode: each added level appears here as a card; drag (or use the arrows)
     to reorder, then Save creation. The play order is this order. -->
<div id="gallery"></div>
<script>
// Colors carry semantics for the VLM (see render_sketch.py legend).
const LEGEND = { "terrain": "#111111", "start": "#1a9c26", "enemy": "#d21f1f",
  "coin": "#d4a017", "chest": "#7a4a12", "save door": "#0f8f8f",
  "exit door / water": "#1f4fd2" };
const bsel = document.getElementById("biome");
for (const b of __BIOMES__) bsel.add(new Option(b, b));
const c = document.getElementById("c"), ctx = c.getContext("2d");
ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height);
ctx.lineCap = ctx.lineJoin = "round";
let color = "#111111", erasing = false, drawing = false, sawPen = false;
const undoStack = [];
const bar = document.getElementById("bar");
const status = document.getElementById("status");
for (const [name, col] of Object.entries(LEGEND)) {
  const b = document.createElement("button");
  b.className = "swatch"; b.style.background = col; b.title = name;
  b.onclick = () => { color = col; erasing = false; mark(b); };
  bar.insertBefore(b, document.getElementById("undo"));
}
function mark(active) {
  for (const s of bar.querySelectorAll(".swatch"))
    s.classList.toggle("active", s === active);
}
mark(bar.querySelector(".swatch"));
function pos(e) {
  const r = c.getBoundingClientRect();
  return [(e.clientX - r.left) * c.width / r.width,
          (e.clientY - r.top) * c.height / r.height];
}
c.addEventListener("pointerdown", e => {
  if (e.pointerType === "pen") sawPen = true;
  if (e.pointerType === "touch" && sawPen) return;   // palm rejection
  undoStack.push(ctx.getImageData(0, 0, c.width, c.height));
  if (undoStack.length > 20) undoStack.shift();
  drawing = true;
  ctx.strokeStyle = erasing ? "#fff" : color;
  ctx.lineWidth = document.getElementById("width").value * (erasing ? 4 : 1);
  ctx.beginPath();
  ctx.moveTo(...pos(e));
  e.preventDefault();
});
c.addEventListener("pointermove", e => {
  if (!drawing) return;
  ctx.lineTo(...pos(e));
  ctx.stroke();
  e.preventDefault();
});
window.addEventListener("pointerup", () => drawing = false);
document.getElementById("pen").onclick = () => erasing = false;
document.getElementById("eraser").onclick = () => erasing = true;
document.getElementById("undo").onclick = () => {
  const img = undoStack.pop();
  if (img) ctx.putImageData(img, 0, 0);
};
function clearCanvas() { ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height); }
document.getElementById("clear").onclick = () => {
  undoStack.push(ctx.getImageData(0, 0, c.width, c.height));
  clearCanvas();
};
document.getElementById("build").onclick = () => {
  status.textContent = "building…";
  c.toBlob(async blob => {
    try {
      const resp = await fetch("/sketch?biome=" + encodeURIComponent(bsel.value),
                               { method: "POST", body: blob });
      const out = await resp.json();
      status.textContent = out.ok
        ? "ready: " + out.name + " — open the game's Community menu"
        : "failed: " + out.error;
    } catch (err) { status.textContent = "failed: " + err; }
  }, "image/png");
};

// --- Create mode: build several levels, order them, save the playlist ---
const gallery = document.getElementById("gallery");

function galleryNames() {
  return [...gallery.querySelectorAll(".card")].map(c => c.dataset.name);
}

function addCard(name, biome, thumb) {
  const card = document.createElement("div");
  card.className = "card"; card.draggable = true; card.dataset.name = name;
  const img = document.createElement("img"); img.src = thumb; card.appendChild(img);
  const cap = document.createElement("div"); cap.className = "cap";
  cap.textContent = biome + " · " + name; card.appendChild(cap);
  const ctrls = document.createElement("div"); ctrls.className = "ctrls";
  const mk = (t, fn) => { const b = document.createElement("button");
                          b.textContent = t; b.onclick = fn; return b; };
  ctrls.appendChild(mk("◀", () => { const p = card.previousElementSibling;
    if (p) gallery.insertBefore(card, p); }));
  ctrls.appendChild(mk("✕", () => card.remove()));
  ctrls.appendChild(mk("▶", () => { const nx = card.nextElementSibling;
    if (nx) gallery.insertBefore(nx, card); }));
  card.appendChild(ctrls);
  gallery.appendChild(card);
}

document.getElementById("add").onclick = () => {
  status.textContent = "adding…";
  const thumb = c.toDataURL("image/png");   // keep a snapshot for the card
  const biome = bsel.value;
  c.toBlob(async blob => {
    try {
      const resp = await fetch("/create?biome=" + encodeURIComponent(biome),
                               { method: "POST", body: blob });
      const out = await resp.json();
      if (!out.ok) { status.textContent = "failed: " + out.error; return; }
      addCard(out.name, biome, thumb);
      clearCanvas();
      status.textContent = "added " + out.name + " (" + galleryNames().length + " level(s))";
    } catch (err) { status.textContent = "failed: " + err; }
  }, "image/png");
};

document.getElementById("save").onclick = async () => {
  const levels = galleryNames();
  if (levels.length === 0) { status.textContent = "add at least one level first"; return; }
  status.textContent = "saving…";
  try {
    const resp = await fetch("/order", { method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ levels }) });
    const out = await resp.json();
    status.textContent = out.ok
      ? "saved creation (" + out.count + " levels) — open the game's Create menu"
      : "failed: " + out.error;
  } catch (err) { status.textContent = "failed: " + err; }
};

// drag-and-drop reordering (mouse / stylus); the arrows are the touch fallback
let dragEl = null;
gallery.addEventListener("dragstart", e => {
  dragEl = e.target.closest(".card");
  if (dragEl) dragEl.classList.add("dragging");
});
gallery.addEventListener("dragend", () => {
  if (dragEl) { dragEl.classList.remove("dragging"); dragEl = null; }
});
gallery.addEventListener("dragover", e => {
  e.preventDefault();
  if (!dragEl) return;
  const after = [...gallery.querySelectorAll(".card:not(.dragging)")].find(cd => {
    const r = cd.getBoundingClientRect();
    return e.clientX < r.left + r.width / 2;
  });
  if (after) gallery.insertBefore(dragEl, after); else gallery.appendChild(dragEl);
});
</script>
</body></html>"""


class SketchHandler(BaseHTTPRequestHandler):
    cfg = None  # argparse.Namespace(vlm_url, vlm_model, w, h) — set by main()

    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path != "/":
            return self._send(404, '{"error": "not found"}')
        self._send(200, PAGE.replace("__BIOMES__", json.dumps(list(BIOMES))),
                   "text/html; charset=utf-8")

    def do_POST(self):
        path, _, query = self.path.partition("?")
        if path == "/sketch":                # single Community drop
            return self._do_build(query, "community")
        if path == "/create":                # one level of a Create-mode set
            return self._do_build(query, "create")
        if path == "/order":                 # persist the Create-mode play order
            return self._do_order()
        if path == "/infer":                 # in-game Inference mode sketch
            return self._do_build(query, "infer")
        if path == "/followup":              # next level, generated during play
            return self._do_followup(query)
        if path == "/shot":                  # level render for the run record
            return self._do_shot(query)
        return self._send(404, '{"error": "not found"}')

    def _do_build(self, query, prefix):
        """Draw -> VLM -> repair -> write scenes/<prefix>_NNN.tscn. Shared by the
        Community and Create flows; only the name prefix differs."""
        biome = parse_qs(query).get("biome", ["GrassLand"])[0]
        png = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if not png.startswith(b"\x89PNG"):
            return self._send(400, json.dumps({"ok": False, "error": "not a PNG"}))
        # ponytail: single-user LAN demo — no lock around next_name; add one if
        # two people ever draw at once.
        name = next_name(prefix=prefix)
        os.makedirs(INBOX, exist_ok=True)
        with open(os.path.join(INBOX, name + ".png"), "wb") as f:
            f.write(png)   # kept even if the VLM fails: free dataset growth
        try:
            reply = call_vlm(self.cfg.vlm_url, self.cfg.vlm_model, png,
                             self.cfg.w, self.cfg.h)
            spec = repair_spec(extract_json(reply), name, self.cfg.w, self.cfg.h,
                               biome)
            with open(os.path.join(INBOX, name + ".json"), "w") as f:
                json.dump(spec, f, indent=1)
            with open(os.path.join(SCENES, name + ".tscn"), "w") as f:
                f.write(build_tscn(spec))
            if prefix == "infer":  # inference runs get a per-run record
                save_run_level(name, name, png, spec)
        except Exception as e:  # surfaced to the tablet, server keeps running
            return self._send(200, json.dumps(
                {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}))
        self._send(200, json.dumps({"ok": True, "name": name}))

    def _do_followup(self, query):
        """POST /followup?name=infer_NNN[&biome=X][&level=N] — the game calls
        this in the background while the player plays level `name`: re-run the
        VLM on the same sketch at FOLLOWUP_TEMPERATURE (so the layout varies)
        and rebuild in `biome` (the game cycles through unplayed biomes; if
        absent, a random different one). `level` is the run's level counter —
        higher levels get extra enemies (harden_spec)."""
        qs = parse_qs(query)
        name = qs.get("name", [""])[0]
        png_path = os.path.join(INBOX, name + ".png")
        if not re.fullmatch(r"[a-z]+_\d+", name) or not os.path.exists(png_path):
            return self._send(400, json.dumps(
                {"ok": False, "error": "unknown level %r" % name}))
        with open(png_path, "rb") as f:
            png = f.read()
        try:
            with open(os.path.join(INBOX, name + ".json")) as f:
                prev_biome = json.load(f).get("biome", "GrassLand")
        except (OSError, ValueError):
            prev_biome = "GrassLand"
        biome = qs.get("biome", [""])[0]
        if biome not in BIOMES:
            biome = random.choice([b for b in BIOMES if b != prev_biome])
        try:
            level = int(qs.get("level", ["0"])[0])
        except ValueError:
            level = 0
        new_name = next_name(prefix="infer")
        with open(os.path.join(INBOX, new_name + ".png"), "wb") as f:
            f.write(png)   # copy claims the NNN slot and keeps sketch<->level pairing
        try:
            reply = call_vlm(self.cfg.vlm_url, self.cfg.vlm_model, png,
                             self.cfg.w, self.cfg.h,
                             temperature=FOLLOWUP_TEMPERATURE)
            spec = harden_spec(repair_spec(extract_json(reply), new_name,
                                           self.cfg.w, self.cfg.h, biome), level)
            with open(os.path.join(INBOX, new_name + ".json"), "w") as f:
                json.dump(spec, f, indent=1)
            with open(os.path.join(SCENES, new_name + ".tscn"), "w") as f:
                f.write(build_tscn(spec))
            save_run_level(name, new_name, png, spec)  # chain into `name`'s run
        except Exception as e:
            return self._send(200, json.dumps(
                {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}))
        self._send(200, json.dumps({"ok": True, "name": new_name, "biome": biome}))

    def _do_shot(self, query):
        """POST /shot?name=infer_NNN, body = whole-level PNG the game rendered
        when the level started. Stored in the level's run folder with the same
        NN_ prefix as its spec, so sketch -> spec -> render line up per level."""
        name = parse_qs(query).get("name", [""])[0]
        png = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if not re.fullmatch(r"[a-z]+_\d+", name) or not png.startswith(b"\x89PNG"):
            return self._send(400, json.dumps({"ok": False, "error": "bad shot"}))
        d = _run_dir_for(name)
        if d is None:
            return self._send(400, json.dumps(
                {"ok": False, "error": "no run for %r" % name}))
        spec = glob.glob(os.path.join(d, "[0-9][0-9]_%s.json" % name))[0]
        with open(spec[:-len(".json")] + ".png", "wb") as f:
            f.write(png)
        self._send(200, json.dumps({"ok": True}))

    def _do_order(self):
        """Body = {"levels": ["create_002", "create_000", ...]} in the order the
        user arranged them. Writes scenes/creation.json, the ordered playlist the
        game's Create chip plays. Only existing create_NNN levels are kept, so a
        stale or malformed name can't break the game."""
        length = int(self.headers.get("Content-Length", 0))
        try:
            names = json.loads(self.rfile.read(length) or b"{}").get("levels", [])
        except (ValueError, AttributeError):
            return self._send(400, json.dumps({"ok": False, "error": "bad JSON"}))
        playlist = ["res://scenes/%s.tscn" % nm for nm in names
                    if isinstance(nm, str) and re.fullmatch(r"create_\d+", nm)
                    and os.path.exists(os.path.join(SCENES, nm + ".tscn"))]
        os.makedirs(SCENES, exist_ok=True)
        with open(os.path.join(SCENES, "creation.json"), "w") as f:
            json.dump({"playlist": playlist}, f, indent=1)
        self._send(200, json.dumps({"ok": True, "count": len(playlist)}))


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--vlm-url", default="http://127.0.0.1:8000/v1")
    ap.add_argument("--vlm-model", default=None,
                    help="served model name; default: first id in <vlm-url>/models")
    ap.add_argument("--w", type=int, default=34)
    ap.add_argument("--h", type=int, default=19)
    cfg = ap.parse_args()
    if not cfg.vlm_model:
        try:
            cfg.vlm_model = detect_model(cfg.vlm_url)
        except Exception as e:
            sys.exit("cannot reach the VLM at %s (%s)\nstart it first "
                     "(vllm serve / swift deploy), or pass --vlm-model"
                     % (cfg.vlm_url, e))
    print("VLM: %s @ %s" % (cfg.vlm_model, cfg.vlm_url))
    SketchHandler.cfg = cfg
    srv = ThreadingHTTPServer(("0.0.0.0", cfg.port), SketchHandler)
    print("sketch server: open http://<this-machine-ip>:%d on the tablet"
          % SketchHandler.cfg.port)
    srv.serve_forever()


if __name__ == "__main__":
    main()
