# Sketch Input (Tablet → VLM → Playable Level) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A LAN web page where the user draws a level with a stylus; submitting it runs the fine-tuned Qwen2.5-VL and writes a playable `scenes/community_NNN.tscn` that a new "Community" menu chip launches.

**Architecture:** One new stdlib-only Python file, `tools/sketch_server.py` (HTTP server + embedded canvas page + VLM call + JSON repair), reusing `SFT_PROMPT` from `make_sft_data.py` and `build_tscn` from `tscn_from_json.py`. Small edits to `game.gd`/`menu.gd`/`select.gd` queue community levels as a playlist. `tscn_from_json.py` gets a one-line change so generated exit doors advance the playlist.

**Tech Stack:** Python 3 stdlib (`http.server`, `urllib`), pytest (existing convention: `sys.path.insert` + plain imports in `tools/`), Godot 4.7 GDScript, PIL (already used by `render_sketch.py`) in tests only.

**Verified facts the plan relies on:**
- `make_sft_data.SFT_PROMPT` fills `{W}`/`{H}` via `str.replace`; user turn = image first, then instruction.
- `tscn_from_json.build_tscn(spec)` is a pure function; it hard-indexes `spec["save_door"]`, `spec["exit_door"]`, `spec["player_spawn"]`, `spec["waterline_row"]` — repair must guarantee them.
- Training sketches are 1024×576 white-background PNGs (`render_sketch.DEFAULT_SIZE`) — the canvas exports exactly that.
- `door.gd` has `@export var next_door := false`; empty `target_scene` + `next_door` → `Game.next_level()`.
- `Game.start(levels: Array[String])` plays a playlist. `select.gd:_pick()` currently hardcodes `["res://scenes/level002.tscn"]`.
- Eval staging used a 34×19 grid (≈16:9) — server default.

---

### Task 1: `extract_json` + `repair_spec`

**Files:**
- Create: `tools/test_sketch_server.py`
- Create: `tools/sketch_server.py`

- [x] **Step 1: Write the failing tests**

Create `tools/test_sketch_server.py`:

```python
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sketch_server import extract_json, repair_spec


SPEC = {
    "name": "x", "biome": "GrassLand", "width_tiles": 34, "height_tiles": 19,
    "waterline_row": 17, "has_water": True,
    "player_spawn": {"col": 2, "row": 15},
    "terrain_shapes": [{"type": "ground", "row": 16, "col_start": 0, "col_end": 33}],
    "props": [], "items": [{"type": "coin", "col": 5, "row": 15}],
    "enemies": [{"col": 8, "row": 15}],
    "save_door": {"col": 3, "row": 15, "target_scene": ""},
    "exit_door": {"col": 30, "row": 15, "target_scene": ""},
}


def test_extract_json_plain():
    assert extract_json(json.dumps(SPEC))["biome"] == "GrassLand"


def test_extract_json_fenced_with_prose():
    text = "Here is the level:\n```json\n" + json.dumps(SPEC) + "\n```\nDone."
    assert extract_json(text)["width_tiles"] == 34


def test_extract_json_none_raises():
    try:
        extract_json("no json here")
        assert False, "should raise"
    except ValueError:
        pass


def test_repair_valid_spec_forces_identity():
    out = repair_spec(json.loads(json.dumps(SPEC)), "community_007", 34, 19)
    assert out["name"] == "community_007"
    assert out["biome"] == "GrassLand"
    assert (out["width_tiles"], out["height_tiles"]) == (34, 19)
    assert out["terrain_shapes"] == SPEC["terrain_shapes"]
    assert out["items"] == SPEC["items"]
    assert out["exit_door"]["target_scene"] == ""


def test_repair_fills_and_clamps():
    broken = {
        "terrain_shapes": [
            {"type": "ground", "row": 99, "col_start": 40, "col_end": -3},
            {"type": "lava", "row": 1, "col_start": 0, "col_end": 1},   # unknown type
            {"type": "platform", "row": 5},                              # missing cols
        ],
        "items": [{"type": "gem", "col": 1, "row": 1}, {"type": "coin", "col": 99, "row": 1}],
        "enemies": [{"col": 1}, {"col": 3, "row": 99}],
        "player_spawn": None,
    }
    out = repair_spec(broken, "community_000", 34, 19)
    # clamped into grid, cols reordered; bad entries dropped
    assert out["terrain_shapes"] == [
        {"type": "ground", "row": 18, "col_start": 0, "col_end": 33}]
    assert out["items"] == [{"type": "coin", "col": 33, "row": 1}]
    assert out["enemies"] == [{"col": 3, "row": 18}]
    # required keys defaulted so build_tscn can't KeyError
    for key in ("player_spawn", "save_door", "exit_door", "waterline_row",
                "has_water", "props"):
        assert key in out
    assert out["save_door"]["target_scene"] == ""
    assert 0 <= out["player_spawn"]["col"] < 34
```

- [x] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tools/test_sketch_server.py -q`
Expected: FAIL — `ModuleNotFoundError: No module named 'sketch_server'`

- [x] **Step 3: Create `tools/sketch_server.py` with the two functions**

```python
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
```

- [x] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tools/test_sketch_server.py -q`
Expected: 5 passed

- [x] **Step 5: Commit**

```bash
git add tools/sketch_server.py tools/test_sketch_server.py
git commit -m "feat: sketch server JSON extraction + spec repair"
```

---

### Task 2: `next_name` + `call_vlm`

**Files:**
- Modify: `tools/sketch_server.py` (append functions)
- Modify: `tools/test_sketch_server.py` (append tests)

- [x] **Step 1: Write the failing tests** (append to `tools/test_sketch_server.py`)

```python
import base64
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from sketch_server import next_name, call_vlm, sft_prompt


def test_next_name_first_free_slot():
    tmp = tempfile.mkdtemp()
    assert next_name(tmp) == "community_000"
    open(os.path.join(tmp, "community_000.png"), "wb").close()
    open(os.path.join(tmp, "community_001.png"), "wb").close()
    assert next_name(tmp) == "community_002"


def test_sft_prompt_substitutes_grid():
    p = sft_prompt(34, 19)
    assert "34 x 19" in p and "{W}" not in p and "{H}" not in p


class _FakeVLM(BaseHTTPRequestHandler):
    """Echoes a canned completion; records the request body on the class."""
    last_request = None

    def do_POST(self):
        _FakeVLM.last_request = json.loads(
            self.rfile.read(int(self.headers["Content-Length"])))
        reply = _FakeVLM.reply  # set per-test
        body = json.dumps(
            {"choices": [{"message": {"content": reply}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def _start_fake_vlm(reply):
    _FakeVLM.reply = reply
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _FakeVLM)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d/v1" % srv.server_address[1]


def test_call_vlm_sends_image_and_prompt():
    srv, url = _start_fake_vlm(json.dumps(SPEC))
    try:
        out = call_vlm(url, "m", b"\x89PNGfake", 34, 19)
        assert json.loads(out) == SPEC
        msg = _FakeVLM.last_request["messages"][0]
        assert msg["content"][0]["type"] == "image_url"
        assert msg["content"][0]["image_url"]["url"].startswith("data:image/png;base64,")
        assert base64.b64decode(
            msg["content"][0]["image_url"]["url"].split(",", 1)[1]) == b"\x89PNGfake"
        assert "34 x 19" in msg["content"][1]["text"]
        assert _FakeVLM.last_request["temperature"] == 0
    finally:
        srv.shutdown()
```

- [x] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tools/test_sketch_server.py -q`
Expected: FAIL — `ImportError: cannot import name 'next_name'`

- [x] **Step 3: Implement** (append to `tools/sketch_server.py`)

```python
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
```

- [x] **Step 4: Run tests to verify they pass**

Run: `python3 -m pytest tools/test_sketch_server.py -q`
Expected: 8 passed

- [x] **Step 5: Commit**

```bash
git add tools/sketch_server.py tools/test_sketch_server.py
git commit -m "feat: sketch server VLM client + community name allocation"
```

---

### Task 3: generated ExitDoors advance the playlist

**Files:**
- Modify: `tools/tscn_from_json.py` (door_nodes block, ~line 369)
- Modify: `tools/test_sketch_server.py` (append test — lives here to keep the new behavior's test with this feature's suite)

- [x] **Step 1: Write the failing test** (append to `tools/test_sketch_server.py`)

```python
from tscn_from_json import build_tscn


def test_exit_door_advances_playlist_when_no_target():
    tscn = build_tscn(json.loads(json.dumps(SPEC)))
    exit_block = tscn.split('[node name="ExitDoor"')[1]
    assert "next_door = true" in exit_block
    # explicit targets still win — no next_door emitted then
    spec2 = json.loads(json.dumps(SPEC))
    spec2["exit_door"]["target_scene"] = "res://scenes/level002.tscn"
    tscn2 = build_tscn(spec2)
    assert "next_door" not in tscn2.split('[node name="ExitDoor"')[1]
```

- [x] **Step 2: Run test to verify it fails**

Run: `python3 -m pytest tools/test_sketch_server.py::test_exit_door_advances_playlist_when_no_target -q`
Expected: FAIL — `assert "next_door = true" in exit_block`

- [x] **Step 3: Implement**

In `tools/tscn_from_json.py`, the `door_nodes` f-string currently ends with:

```python
[node name="ExitDoor" parent="." instance=ExtResource("door")]
position = Vector2({ex_}, {ey_})
door_texture = ExtResource("entry2")
target_scene = "{ed['target_scene']}"
"""
```

Change to (add one variable above the f-string, one placeholder inside):

```python
    # Doors without an explicit target advance Game's playlist (door.gd
    # next_door) — this is what lets community levels chain newest -> older.
    ed_next = "" if ed["target_scene"] else "\nnext_door = true"
    door_nodes = f"""
[node name="SaveDoor" parent="." instance=ExtResource("door")]
position = Vector2({sx}, {sy})
door_texture = ExtResource("entry1")
target_scene = "{sd['target_scene']}"

[node name="ExitDoor" parent="." instance=ExtResource("door")]
position = Vector2({ex_}, {ey_})
door_texture = ExtResource("entry2")
target_scene = "{ed['target_scene']}"{ed_next}
"""
```

- [x] **Step 4: Run the full tools suite to verify nothing else depended on the old output**

Run: `python3 -m pytest tools/ -q`
Expected: all pass (existing tests don't assert on door blocks — verified by grep)

- [x] **Step 5: Commit**

```bash
git add tools/tscn_from_json.py tools/test_sketch_server.py
git commit -m "feat: generated exit doors advance the playlist when untargeted"
```

---

### Task 4: HTTP handler + drawing page + main()

**Files:**
- Modify: `tools/sketch_server.py` (append `PAGE`, `SketchHandler`, `main`)
- Modify: `tools/test_sketch_server.py` (append end-to-end test)

- [x] **Step 1: Write the failing end-to-end test** (append to `tools/test_sketch_server.py`)

```python
import io
import urllib.request as _rq

from PIL import Image

import sketch_server
from sketch_server import SketchHandler


def _start_sketch_server(vlm_url, tmp):
    sketch_server.INBOX = os.path.join(tmp, "inbox")
    sketch_server.SCENES = os.path.join(tmp, "scenes")
    os.makedirs(sketch_server.SCENES)
    SketchHandler.cfg = argparse.Namespace(
        vlm_url=vlm_url, vlm_model="m", w=34, h=19)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), SketchHandler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % srv.server_address[1]


def _tiny_png():
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(buf, "PNG")
    return buf.getvalue()


def test_get_serves_drawing_page():
    vlm, vlm_url = _start_fake_vlm(json.dumps(SPEC))
    srv, url = _start_sketch_server(vlm_url, tempfile.mkdtemp())
    try:
        page = _rq.urlopen(url + "/").read().decode()
        for needle in ("<canvas", 'width="1024"', 'height="576"',
                       "pointerdown", "/sketch", "Build level"):
            assert needle in page
    finally:
        srv.shutdown(); vlm.shutdown()


def test_post_sketch_end_to_end():
    tmp = tempfile.mkdtemp()
    vlm, vlm_url = _start_fake_vlm(
        "```json\n" + json.dumps(SPEC) + "\n```")   # fenced, like real models
    srv, url = _start_sketch_server(vlm_url, tmp)
    try:
        png = _tiny_png()
        out = json.loads(_rq.urlopen(
            _rq.Request(url + "/sketch", data=png, method="POST")).read())
        assert out == {"ok": True, "name": "community_000"}
        assert open(os.path.join(tmp, "inbox", "community_000.png"), "rb").read() == png
        saved = json.load(open(os.path.join(tmp, "inbox", "community_000.json")))
        assert saved["name"] == "community_000"
        tscn = open(os.path.join(tmp, "scenes", "community_000.tscn")).read()
        assert tscn.startswith("[gd_scene") and "next_door = true" in tscn
    finally:
        srv.shutdown(); vlm.shutdown()


def test_post_sketch_vlm_garbage_reports_error_but_keeps_png():
    tmp = tempfile.mkdtemp()
    vlm, vlm_url = _start_fake_vlm("I cannot help with that.")
    srv, url = _start_sketch_server(vlm_url, tmp)
    try:
        out = json.loads(_rq.urlopen(
            _rq.Request(url + "/sketch", data=_tiny_png(), method="POST")).read())
        assert out["ok"] is False and "error" in out
        assert os.path.exists(os.path.join(tmp, "inbox", "community_000.png"))
        assert not os.path.exists(os.path.join(tmp, "scenes", "community_000.tscn"))
    finally:
        srv.shutdown(); vlm.shutdown()


def test_post_not_png_is_400():
    vlm, vlm_url = _start_fake_vlm(json.dumps(SPEC))
    srv, url = _start_sketch_server(vlm_url, tempfile.mkdtemp())
    try:
        try:
            _rq.urlopen(_rq.Request(url + "/sketch", data=b"hello", method="POST"))
            assert False, "should 400"
        except _rq.HTTPError as e:
            assert e.code == 400
    finally:
        srv.shutdown(); vlm.shutdown()
```

Also add `import argparse` to the test file's imports.

- [x] **Step 2: Run tests to verify they fail**

Run: `python3 -m pytest tools/test_sketch_server.py -q`
Expected: FAIL — `ImportError: cannot import name 'SketchHandler'`

- [x] **Step 3: Implement** (append to `tools/sketch_server.py`)

```python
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
  #bar button { min-height: 40px; font-size: 15px; }
  .swatch { width: 40px; height: 40px; border: 2px solid #333; border-radius: 6px; }
  .swatch.active { border-color: #fff; }
  #wrap { display: flex; justify-content: center; padding: 8px; }
  canvas { background: #fff; max-width: 100%; height: auto; border-radius: 4px;
           touch-action: none; }
  #status { color: #ddd; margin-left: auto; padding: 0 6px; }
</style></head>
<body>
<div id="bar">
  <button id="pen">Pen</button>
  <button id="eraser">Eraser</button>
  <input id="width" type="range" min="2" max="24" value="5">
  <button id="undo">Undo</button>
  <button id="clear">Clear</button>
  <button id="build">Build level</button>
  <span id="status"></span>
</div>
<div id="wrap"><canvas id="c" width="1024" height="576"></canvas></div>
<script>
// Colors carry semantics for the VLM (see render_sketch.py legend).
const LEGEND = { "terrain": "#111111", "start": "#1a9c26", "enemy": "#d21f1f",
  "coin": "#d4a017", "chest": "#7a4a12", "save door": "#0f8f8f",
  "exit door / water": "#1f4fd2" };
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
document.getElementById("clear").onclick = () => {
  undoStack.push(ctx.getImageData(0, 0, c.width, c.height));
  ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height);
};
document.getElementById("build").onclick = () => {
  status.textContent = "building…";
  c.toBlob(async blob => {
    try {
      const resp = await fetch("/sketch", { method: "POST", body: blob });
      const out = await resp.json();
      status.textContent = out.ok
        ? "ready: " + out.name + " — open the game's Community menu"
        : "failed: " + out.error;
    } catch (err) { status.textContent = "failed: " + err; }
  }, "image/png");
};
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
        self._send(200, PAGE, "text/html; charset=utf-8")

    def do_POST(self):
        if self.path != "/sketch":
            return self._send(404, '{"error": "not found"}')
        png = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if not png.startswith(b"\x89PNG"):
            return self._send(400, json.dumps({"ok": False, "error": "not a PNG"}))
        # ponytail: single-user LAN demo — no lock around next_name; add one if
        # two people ever draw at once.
        name = next_name()
        with open(os.path.join(INBOX, name + ".png"), "wb") as f:
            f.write(png)   # kept even if the VLM fails: free dataset growth
        try:
            reply = call_vlm(self.cfg.vlm_url, self.cfg.vlm_model, png,
                             self.cfg.w, self.cfg.h)
            spec = repair_spec(extract_json(reply), name, self.cfg.w, self.cfg.h)
            with open(os.path.join(INBOX, name + ".json"), "w") as f:
                json.dump(spec, f, indent=1)
            with open(os.path.join(SCENES, name + ".tscn"), "w") as f:
                f.write(build_tscn(spec))
        except Exception as e:  # surfaced to the tablet, server keeps running
            return self._send(200, json.dumps(
                {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}))
        self._send(200, json.dumps({"ok": True, "name": name}))


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--vlm-url", default="http://127.0.0.1:8000/v1")
    ap.add_argument("--vlm-model", required=True)
    ap.add_argument("--w", type=int, default=34)
    ap.add_argument("--h", type=int, default=19)
    SketchHandler.cfg = ap.parse_args()
    srv = ThreadingHTTPServer(("0.0.0.0", SketchHandler.cfg.port), SketchHandler)
    print("sketch server: open http://<this-machine-ip>:%d on the tablet"
          % SketchHandler.cfg.port)
    srv.serve_forever()


if __name__ == "__main__":
    main()
```

Note: `do_POST` reads module globals `INBOX`/`SCENES` at call time, which is
what lets the test redirect them.

- [x] **Step 4: Run the full suite**

Run: `python3 -m pytest tools/test_sketch_server.py -q`
Expected: 13 passed

- [x] **Step 5: Smoke-test the page by hand**

```bash
python3 tools/sketch_server.py --vlm-model dummy --port 8080 &
xdg-open http://127.0.0.1:8080   # draw with the mouse; Build will fail (no VLM) — that's expected
kill %1
```
Expected: page renders, drawing works, "Build level" shows `failed: URLError: ...` in the status line.

- [x] **Step 6: Commit**

```bash
git add tools/sketch_server.py tools/test_sketch_server.py
git commit -m "feat: sketch server HTTP handler + tablet drawing page"
```

---

### Task 5: Godot — Community playlist

**Files:**
- Modify: `scripts/game.gd` (add one var, after `level_index`)
- Modify: `scripts/menu.gd` (`_ready` chip list + two new funcs)
- Modify: `scripts/select.gd` (`_pick`)

- [x] **Step 1: `game.gd` — add the queue var**

After the `var level_index := 0` line:

```gdscript
# Community levels queued by the menu's Community chip; consumed (and cleared)
# by the select screen's _pick().
var queued_levels: Array[String] = []
```

- [x] **Step 2: `menu.gd` — Community chip**

Replace the chip-building loop in `_ready()`:

```gdscript
	for entry in [["Play", _on_play], ["Settings", _on_settings], ["Quit", _on_quit]]:
```

with:

```gdscript
	var entries := [["Play", _on_play]]
	if not _community_levels().is_empty():
		entries.append(["Community", _on_community])
	entries.append_array([["Settings", _on_settings], ["Quit", _on_quit]])
	for entry in entries:
```

and add at the bottom of the file:

```gdscript
func _community_levels() -> Array[String]:
	# community_NNN.tscn written by tools/sketch_server.py; NNN order == age,
	# so reverse-sorted = newest first.
	var found: Array[String] = []
	var dir := DirAccess.open("res://scenes")
	if dir == null:
		return found
	for f in dir.get_files():
		if f.begins_with("community_") and f.ends_with(".tscn"):
			found.append("res://scenes/" + f)
	found.sort()
	found.reverse()
	return found


func _on_community() -> void:
	Game.queued_levels = _community_levels()
	get_tree().change_scene_to_file("res://scenes/select.tscn")
```

- [x] **Step 3: `select.gd` — start the queue if present**

Replace `_pick`:

```gdscript
func _pick(id: String) -> void:
	Game.character = id
	Game.start(["res://scenes/level002.tscn"])
```

with:

```gdscript
func _pick(id: String) -> void:
	Game.character = id
	var levels: Array[String] = Game.queued_levels.duplicate()
	Game.queued_levels.clear()
	if levels.is_empty():
		levels = ["res://scenes/level002.tscn"]
	Game.start(levels)
```

- [x] **Step 4: Manual verification in Godot**

1. Copy any dataset level in as a fake community level:
   `cp scenes/level000.tscn scenes/community_000.tscn` (temporary).
2. `flatpak run org.godotengine.Godot --path "$(pwd)" res://scenes/menu.tscn`
3. Expected: "Community" chip appears between Play and Settings; pressing it →
   character select; picking a character loads community_000; its exit door
   returns to select (playlist exhausted). Without community files (delete the
   copy), the chip is absent and Play still works.
4. `rm scenes/community_000.tscn` afterwards (and the `.uid` Godot may create,
   if any).

- [x] **Step 5: Commit**

```bash
git add scripts/game.gd scripts/menu.gd scripts/select.gd
git commit -m "feat: Community menu chip queues sketch levels as a playlist"
```

---

### Task 6: docs

**Files:**
- Modify: `tools/README.md` (append section)

- [x] **Step 1: Append usage to `tools/README.md`**

```markdown
## Sketch server (draw on a tablet → playable level)

1. Serve the fine-tuned model with an OpenAI-compatible endpoint, e.g.
   `swift deploy --model <checkpoint>` or `vllm serve <checkpoint>` (default
   `http://127.0.0.1:8000/v1`).
2. `python3 tools/sketch_server.py --vlm-model <served-model-name>`
3. On the tablet (same Wi-Fi): open `http://<pc-ip>:8080`, draw using the
   legend colors (black terrain, green start, red enemy, gold coin, brown
   chest, teal save door, blue exit door/water), hit **Build level**.
4. In the game menu, press **Community** — newest sketch level first; exit
   doors chain to older ones.

Every submission is kept as `dataset/inbox/community_NNN.png` (+ the predicted
`.json`) — failed generations included — so real sketches accumulate as future
training data.
```

- [x] **Step 2: Run the whole tools suite one last time**

Run: `python3 -m pytest tools/ -q`
Expected: all pass

- [x] **Step 3: Commit**

```bash
git add tools/README.md
git commit -m "docs: sketch server usage"
```
