import argparse
import base64
import io
import json
import os
import sys
import tempfile
import threading
import urllib.request as _rq
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sketch_server import (extract_json, repair_spec, next_name, call_vlm,
                           sft_prompt, detect_model, harden_spec)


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


def test_repair_biome_passthrough_and_fallback():
    assert repair_spec(json.loads(json.dumps(SPEC)), "c", 34, 19,
                       "Desert")["biome"] == "Desert"
    assert repair_spec(json.loads(json.dumps(SPEC)), "c", 34, 19,
                       "Lava")["biome"] == "GrassLand"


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

    def do_GET(self):
        # /v1/models, as vLLM / swift deploy serve it
        body = json.dumps({"data": [{"id": "ckpt/qwen2_5-vl-7b"}]}).encode()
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


def test_detect_model_reads_first_served_id():
    srv, url = _start_fake_vlm("")
    try:
        assert detect_model(url) == "ckpt/qwen2_5-vl-7b"
    finally:
        srv.shutdown()


def test_camera_shows_base_platform():
    # Bottom limit = one full tile below the lowest walkable row (ground row 16
    # here), so the base platform is visible — not water_y - 50, which hid it.
    from tscn_from_json import build_tscn
    tscn = build_tscn(json.loads(json.dumps(SPEC)))
    assert "limit_bottom = %d" % ((16 + 2) * 48) in tscn
    # a platform higher up must not move the limit
    spec2 = json.loads(json.dumps(SPEC))
    spec2["terrain_shapes"].append(
        {"type": "platform", "row": 8, "col_start": 5, "col_end": 9})
    assert "limit_bottom = %d" % ((16 + 2) * 48) in build_tscn(spec2)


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


def _start_sketch_server(vlm_url, tmp):
    import sketch_server
    from sketch_server import SketchHandler
    sketch_server.INBOX = os.path.join(tmp, "inbox")
    sketch_server.SCENES = os.path.join(tmp, "scenes")
    sketch_server.RUNS = os.path.join(tmp, "runs")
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
                       "pointerdown", "/sketch", "Build level",
                       '"GrassLand"', '"Desert"', '"SnowLand"', '"Dungeon"'):
            assert needle in page
        assert "__BIOMES__" not in page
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


def test_post_sketch_biome_param_selects_art():
    tmp = tempfile.mkdtemp()
    vlm, vlm_url = _start_fake_vlm(json.dumps(SPEC))
    srv, url = _start_sketch_server(vlm_url, tmp)
    try:
        out = json.loads(_rq.urlopen(_rq.Request(
            url + "/sketch?biome=Dungeon", data=_tiny_png(), method="POST")).read())
        assert out["ok"] is True
        saved = json.load(open(os.path.join(tmp, "inbox", "community_000.json")))
        assert saved["biome"] == "Dungeon"
        tscn = open(os.path.join(tmp, "scenes", "community_000.tscn")).read()
        assert "Dungeon_Terrain_47Tiles.png" in tscn
        assert "background_dungeon.tscn" in tscn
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


# ── Create mode ───────────────────────────────────────────────────────────────

def test_next_name_prefix():
    tmp = tempfile.mkdtemp()
    assert next_name(tmp, prefix="create") == "create_000"
    open(os.path.join(tmp, "create_000.png"), "wb").close()
    open(os.path.join(tmp, "community_000.png"), "wb").close()   # other namespace
    assert next_name(tmp, prefix="create") == "create_001"
    assert next_name(tmp) == "community_001"                     # unaffected


def test_page_has_create_controls():
    vlm, vlm_url = _start_fake_vlm(json.dumps(SPEC))
    srv, url = _start_sketch_server(vlm_url, tempfile.mkdtemp())
    try:
        page = _rq.urlopen(url + "/").read().decode()
        for needle in ("Add to creation", "Save creation", 'id="gallery"',
                       "/create", "/order", "draggable"):
            assert needle in page, needle
    finally:
        srv.shutdown(); vlm.shutdown()


def test_create_endpoint_builds_namespaced_level_with_biome():
    tmp = tempfile.mkdtemp()
    vlm, vlm_url = _start_fake_vlm(json.dumps(SPEC))
    srv, url = _start_sketch_server(vlm_url, tmp)
    try:
        out = json.loads(_rq.urlopen(_rq.Request(
            url + "/create?biome=Desert", data=_tiny_png(), method="POST")).read())
        assert out == {"ok": True, "name": "create_000"}
        # written to the create_ namespace, not community_
        tscn = open(os.path.join(tmp, "scenes", "create_000.tscn")).read()
        assert tscn.startswith("[gd_scene")
        assert "Desert_Terrain_47Tiles.png" in tscn         # biome applied
        assert "next_door = true" in tscn                   # chains in a playlist
    finally:
        srv.shutdown(); vlm.shutdown()


# ── Inference mode ────────────────────────────────────────────────────────────

def test_infer_endpoint_builds_namespaced_level():
    tmp = tempfile.mkdtemp()
    vlm, vlm_url = _start_fake_vlm(json.dumps(SPEC))
    srv, url = _start_sketch_server(vlm_url, tmp)
    try:
        out = json.loads(_rq.urlopen(_rq.Request(
            url + "/infer?biome=Cave", data=_tiny_png(), method="POST")).read())
        assert out == {"ok": True, "name": "infer_000"}
        assert _FakeVLM.last_request["temperature"] == 0
        tscn = open(os.path.join(tmp, "scenes", "infer_000.tscn")).read()
        assert "Cave_Terrain_47Tiles.png" in tscn
    finally:
        srv.shutdown(); vlm.shutdown()


def test_followup_same_sketch_new_biome_nonzero_temperature():
    tmp = tempfile.mkdtemp()
    vlm, vlm_url = _start_fake_vlm(json.dumps(SPEC))
    srv, url = _start_sketch_server(vlm_url, tmp)
    try:
        png = _tiny_png()
        _rq.urlopen(_rq.Request(url + "/infer?biome=Desert", data=png,
                                method="POST"))
        out = json.loads(_rq.urlopen(_rq.Request(
            url + "/followup?name=infer_000", data=b"", method="POST")).read())
        assert out["ok"] is True and out["name"] == "infer_001"
        assert out["biome"] != "Desert"                      # always a new biome
        assert _FakeVLM.last_request["temperature"] == 0.8   # variation knob
        # same sketch copied to the new slot; spec + scene written under it
        assert open(os.path.join(tmp, "inbox", "infer_001.png"), "rb").read() == png
        saved = json.load(open(os.path.join(tmp, "inbox", "infer_001.json")))
        assert saved["biome"] == out["biome"]
        assert open(os.path.join(tmp, "scenes", "infer_001.tscn")).read() \
            .startswith("[gd_scene")
    finally:
        srv.shutdown(); vlm.shutdown()


def test_repair_snaps_doors_onto_terrain():
    # ground occupies row 16 (waterline 17); platform covers rows 10-11.
    # Doors on terrain end at surface_row - 1 (like the dataset convention),
    # whether predicted buried inside the mass or floating above it.
    def doors(save, exit_):
        spec = json.loads(json.dumps(SPEC))
        spec["terrain_shapes"].append(
            {"type": "platform", "row": 10, "col_start": 10, "col_end": 14})
        spec["save_door"] = {"col": save[0], "row": save[1], "target_scene": ""}
        spec["exit_door"] = {"col": exit_[0], "row": exit_[1], "target_scene": ""}
        out = repair_spec(spec, "infer_000", 34, 19)
        return out["save_door"]["row"], out["exit_door"]["row"]

    assert doors((5, 16), (12, 11)) == (15, 9)   # buried -> raised out
    assert doors((5, 14), (12, 7)) == (15, 9)    # floating -> dropped down
    assert doors((5, 15), (12, 9)) == (15, 9)    # already correct -> untouched
    # a door drawn above the ground under a platform lands on the ground
    assert doors((10, 13), (12, 9))[0] == 15
    # over a hole (no terrain anywhere in the column): predicted row kept
    spec = json.loads(json.dumps(SPEC))
    spec["terrain_shapes"] = [
        {"type": "ground", "row": 16, "col_start": 0, "col_end": 15}]
    spec["exit_door"] = {"col": 20, "row": 5, "target_scene": ""}
    assert repair_spec(spec, "infer_000", 34, 19)["exit_door"]["row"] == 5


def test_harden_adds_enemies_on_free_ground():
    import random as _random
    spec = repair_spec(json.loads(json.dumps(SPEC)), "infer_000", 34, 19)
    assert harden_spec(json.loads(json.dumps(spec)), 1)["enemies"] == spec["enemies"]
    out = harden_spec(json.loads(json.dumps(spec)), 5, rng=_random.Random(0))
    added = out["enemies"][len(spec["enemies"]):]
    assert len(added) == 4                                   # level N -> N-1 extras
    keep_off = {spec["player_spawn"]["col"],
                spec["save_door"]["col"], spec["exit_door"]["col"]}
    for e in added:
        assert e["row"] == 15                                # on the ground top
        assert all(abs(e["col"] - k) > 2 for k in keep_off)  # away from spawn/doors


def test_followup_biome_and_level_params():
    tmp = tempfile.mkdtemp()
    vlm, vlm_url = _start_fake_vlm(json.dumps(SPEC))
    srv, url = _start_sketch_server(vlm_url, tmp)
    try:
        _rq.urlopen(_rq.Request(url + "/infer?biome=Desert", data=_tiny_png(),
                                method="POST"))
        out = json.loads(_rq.urlopen(_rq.Request(
            url + "/followup?name=infer_000&biome=Dungeon&level=5",
            data=b"", method="POST")).read())
        assert out["ok"] is True and out["biome"] == "Dungeon"  # the game's pick wins
        saved = json.load(open(os.path.join(tmp, "inbox", "infer_001.json")))
        assert saved["biome"] == "Dungeon"
        assert len(saved["enemies"]) == len(SPEC["enemies"]) + 4  # difficulty ramp
    finally:
        srv.shutdown(); vlm.shutdown()


def test_inference_run_recorded_sketch_plus_specs():
    tmp = tempfile.mkdtemp()
    vlm, vlm_url = _start_fake_vlm(json.dumps(SPEC))
    srv, url = _start_sketch_server(vlm_url, tmp)
    try:
        png = _tiny_png()
        _rq.urlopen(_rq.Request(url + "/infer?biome=Desert", data=png,
                                method="POST"))
        for _ in range(2):
            _rq.urlopen(_rq.Request(url + "/followup?name=infer_000",
                                    data=b"", method="POST"))
        run = os.path.join(tmp, "runs", "infer_000")
        assert open(os.path.join(run, "sketch.png"), "rb").read() == png
        seq = sorted(os.listdir(run))
        assert seq == ["01_infer_000.json", "02_infer_001.json",
                       "03_infer_002.json", "sketch.png"]
        assert json.load(open(os.path.join(run, "01_infer_000.json")))["biome"] \
            == "Desert"
        # community/create submissions are not runs — nothing else recorded
        _rq.urlopen(_rq.Request(url + "/sketch", data=png, method="POST"))
        assert os.listdir(os.path.join(tmp, "runs")) == ["infer_000"]
    finally:
        srv.shutdown(); vlm.shutdown()


def test_shot_saved_next_to_its_spec():
    tmp = tempfile.mkdtemp()
    vlm, vlm_url = _start_fake_vlm(json.dumps(SPEC))
    srv, url = _start_sketch_server(vlm_url, tmp)
    try:
        _rq.urlopen(_rq.Request(url + "/infer", data=_tiny_png(), method="POST"))
        _rq.urlopen(_rq.Request(url + "/followup?name=infer_000",
                                data=b"", method="POST"))
        shot = _tiny_png()
        for name, prefix in (("infer_000", "01"), ("infer_001", "02")):
            out = json.loads(_rq.urlopen(_rq.Request(
                url + "/shot?name=" + name, data=shot, method="POST")).read())
            assert out["ok"] is True
            saved = os.path.join(tmp, "runs", "infer_000",
                                 "%s_%s.png" % (prefix, name))
            assert open(saved, "rb").read() == shot
        # unknown level / non-PNG body are rejected
        for bad in ("/shot?name=infer_999", "/shot?name=../evil"):
            try:
                _rq.urlopen(_rq.Request(url + bad, data=shot, method="POST"))
                assert False, "should 400"
            except _rq.HTTPError as e:
                assert e.code == 400
    finally:
        srv.shutdown(); vlm.shutdown()


def test_followup_rebuilds_run_record_after_restart():
    # run folder lost (server restarted / feature enabled mid-run): the next
    # follow-up recreates it, pulling the first level's spec from the inbox
    tmp = tempfile.mkdtemp()
    vlm, vlm_url = _start_fake_vlm(json.dumps(SPEC))
    srv, url = _start_sketch_server(vlm_url, tmp)
    try:
        _rq.urlopen(_rq.Request(url + "/infer", data=_tiny_png(), method="POST"))
        import shutil as _sh
        _sh.rmtree(os.path.join(tmp, "runs"))
        _rq.urlopen(_rq.Request(url + "/followup?name=infer_000",
                                data=b"", method="POST"))
        run = os.path.join(tmp, "runs", "infer_000")
        assert sorted(os.listdir(run)) == [
            "01_infer_000.json", "02_infer_001.json", "sketch.png"]
    finally:
        srv.shutdown(); vlm.shutdown()


def test_followup_unknown_name_is_400():
    vlm, vlm_url = _start_fake_vlm(json.dumps(SPEC))
    srv, url = _start_sketch_server(vlm_url, tempfile.mkdtemp())
    try:
        for bad in ("infer_999", "../evil"):
            try:
                _rq.urlopen(_rq.Request(url + "/followup?name=" + bad,
                                        data=b"", method="POST"))
                assert False, "should 400"
            except _rq.HTTPError as e:
                assert e.code == 400
    finally:
        srv.shutdown(); vlm.shutdown()


def test_order_endpoint_writes_ordered_manifest():
    tmp = tempfile.mkdtemp()
    vlm, vlm_url = _start_fake_vlm(json.dumps(SPEC))
    srv, url = _start_sketch_server(vlm_url, tmp)
    try:
        for _ in range(3):                                  # create_000..002
            _rq.urlopen(_rq.Request(url + "/create", data=_tiny_png(), method="POST"))
        # reorder + drop one; junk / wrong-namespace names are ignored
        body = json.dumps({"levels": ["create_002", "create_000",
                                      "create_009", "community_000", "../evil"]}).encode()
        out = json.loads(_rq.urlopen(_rq.Request(
            url + "/order", data=body, method="POST",
            headers={"Content-Type": "application/json"})).read())
        assert out == {"ok": True, "count": 2}
        manifest = json.load(open(os.path.join(tmp, "scenes", "creation.json")))
        assert manifest["playlist"] == [
            "res://scenes/create_002.tscn", "res://scenes/create_000.tscn"]
    finally:
        srv.shutdown(); vlm.shutdown()
