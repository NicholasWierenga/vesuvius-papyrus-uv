"""Generate a fine target from the original input and run one isolated two-object test.
Use only trusted local files and the compatible source tree. Never execute in an
existing Blender session. This writes a diagnostic product, not a certified edit.
"""
from pathlib import Path
import argparse
import json
import sys

HERE = Path(__file__).resolve().parent
EDITOR = HERE.parent / "editor"
sys.path[:0] = [str(EDITOR), str(HERE.parent)]
from cross import isolated, measure, digest
import patchobj as io
import numpy as np


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("python", "input", "edited", "out"):
        p.add_argument("--" + name, required=True, type=Path)
    a = p.parse_args()
    for path in vars(a).values():
        text = str(path).replace(chr(92), "/")
        if text.startswith("//") or "://" in text:
            p.error("trusted local files only")
    out = a.out.resolve()
    exe = a.python.absolute()
    edited = a.edited.resolve(strict=True)
    xyz, live, scale, _ = io.load_surface(a.input)
    io.require(np.array_equal(scale, np.full(2, 0.05, np.float32)), "expected scale 0.05")
    uv, faces = io.full_grid(live)
    io.require(1 <= len(faces) <= 250000, "outside the tested mesh limit")
    out.mkdir()
    full = out / "full.obj"
    io.write(full, io.sample(xyz, uv), io.metric(uv, scale), faces)
    cmd = [exe, "-I", "-B", HERE / "transfer.py", "--editor", EDITOR,
           "--source", edited, "--target", full, "--output", out / "output.obj",
           "--receipt", out / "transfer.json"]
    before = [digest(edited), digest(full)]
    timing = measure(cmd, isolated(out / "profile"), out)
    (out / "timing.json").write_text(json.dumps(timing, indent=2), encoding="utf8")
    io.require(before == [digest(edited), digest(full)], "source changed")
    if timing["exit"] or not json.loads((out / "transfer.json").read_bytes())["ok"]:
        raise SystemExit("Transfer failure. Keep the private logs and stop.")
    print("Export complete. Compare output.obj before drawing conclusions.")


if __name__ == "__main__":
    main()
