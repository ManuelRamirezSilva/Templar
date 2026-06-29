import os, sys, json, tempfile, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen_levels import generate_level
from build_dataset import build_dataset


def _tmp_levels():
    root = tempfile.mkdtemp()
    levels = os.path.join(root, "levels")
    out = os.path.join(root, "tscn")
    os.makedirs(levels)
    return levels, out


def test_all_generated_specs_convert():
    levels, out = _tmp_levels()
    rng = random.Random(7)
    for i in range(5):
        with open(os.path.join(levels, "level%03d.json" % i), "w") as f:
            json.dump(generate_level(rng, i), f)
    ok, failed = build_dataset(levels, out)
    assert ok == 5, (ok, failed)
    assert len([n for n in os.listdir(out) if n.endswith(".tscn")]) == 5


def test_malformed_json_is_skipped_not_fatal():
    # A syntactically broken file (the likeliest agent-authored failure) must be
    # logged and skipped, not abort the whole batch.
    levels, out = _tmp_levels()
    with open(os.path.join(levels, "good.json"), "w") as f:
        json.dump(generate_level(random.Random(1), 0), f)
    with open(os.path.join(levels, "broken.json"), "w") as f:
        f.write("{ this is not valid json ]")
    ok, failed = build_dataset(levels, out)
    assert ok == 1, (ok, failed)
    assert len(failed) == 1, failed
    assert os.path.exists(os.path.join(out, "good.tscn"))


def test_tscn_named_by_file_stem_not_spec_name():
    # capture_levels.gd loads the tscn by JSON file stem, so the output name must
    # follow the file, not the spec's internal "name".
    levels, out = _tmp_levels()
    spec = generate_level(random.Random(2), 0)
    spec["name"] = "some_other_name"
    with open(os.path.join(levels, "mylevel.json"), "w") as f:
        json.dump(spec, f)
    ok, failed = build_dataset(levels, out)
    assert ok == 1, (ok, failed)
    assert os.path.exists(os.path.join(out, "mylevel.tscn")), os.listdir(out)


if __name__ == "__main__":
    for _name, _fn in sorted(globals().items()):
        if _name.startswith("test_") and callable(_fn):
            _fn(); print("ok", _name)
    print("ALL PASS")
