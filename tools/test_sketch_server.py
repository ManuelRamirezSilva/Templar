import base64
import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sketch_server import extract_json, repair_spec, next_name, call_vlm, sft_prompt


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


def test_exit_door_advances_playlist_when_no_target():
    from tscn_from_json import build_tscn
    tscn = build_tscn(json.loads(json.dumps(SPEC)))
    exit_block = tscn.split('[node name="ExitDoor"')[1]
    assert "next_door = true" in exit_block
    # explicit targets still win — no next_door emitted then
    spec2 = json.loads(json.dumps(SPEC))
    spec2["exit_door"]["target_scene"] = "res://scenes/level002.tscn"
    tscn2 = build_tscn(spec2)
    assert "next_door" not in tscn2.split('[node name="ExitDoor"')[1]
