import os, sys, json, tempfile, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gen_levels import generate_level
from build_dataset import build_dataset


def test_all_generated_specs_convert():
    root = tempfile.mkdtemp()
    levels = os.path.join(root, "levels")
    out = os.path.join(root, "tscn")
    os.makedirs(levels)
    rng = random.Random(7)
    for i in range(5):
        with open(os.path.join(levels, "level%03d.json" % i), "w") as f:
            json.dump(generate_level(rng, i), f)
    ok, failed = build_dataset(levels, out)
    assert ok == 5, (ok, failed)
    assert len([n for n in os.listdir(out) if n.endswith(".tscn")]) == 5


if __name__ == "__main__":
    test_all_generated_specs_convert()
    print("ALL PASS")
