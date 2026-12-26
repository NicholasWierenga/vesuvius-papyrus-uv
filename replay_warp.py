"""Reproduce the compact and full controls for one pin-matched nonlinear case."""
import argparse
import csv
import io
import json
import math
import shutil
from pathlib import Path

import reproduce as demo
from nonlinear.edit import edit_metric


ROOT = Path(__file__).resolve().parent


def rows(name):
    return list(csv.DictReader(io.StringIO((ROOT / "nonlinear" / name).read_text(encoding="utf-8-sig"))))


def match_source(source):
    pins = json.loads((ROOT / "sources.json").read_text(encoding="utf8"))
    if (source / "mask.tif").exists():
        raise ValueError("The seven fixed example directories have no mask sidecar")
    keys = ("x.tif", "y.tif", "z.tif", "meta.json")
    digests = {name: demo.app.digest(source / name) for name in keys}
    ids = [entry["scroll"] for entry in pins.values() if entry["sha256"] == digests]
    if len(ids) != 1:
        raise ValueError("No unique match to the recorded example. Check all four input files.")
    return ids[0], digests


def run(source, out, tools):
    source, out = source.resolve(strict=True), out.absolute()
    if out.resolve().is_relative_to(source):
        raise ValueError("Use a new directory outside the original tracing")
    case, pins = match_source(source)
    spec, = (r for r in rows("cases.csv") if r["scroll"] == case)
    rectangle = tuple(float(spec[k]) for k in ("a", "c", "b", "d"))
    out.mkdir()
    grid = out / "input.tifxyz"
    grid.mkdir()
    for name, value in pins.items():
        shutil.copyfile(source / name, grid / name)
        if demo.app.digest(grid / name) != value:
            raise ValueError("Input changed during copy")
    proxy = out / "proxy"
    _, prep_pin = demo.app.deliver(proxy, grid, step=8)
    full = out / "full.obj"
    tools = tools.resolve(strict=True)
    export = demo.native("vc_tifxyz2obj", [grid, full, "--keep=100"], tools, out, "export")
    for base, name in ((full, "full"), (proxy / "surface.obj", "compact")):
        m = demo.io.pruned(demo.io.read(base))
        uv = edit_metric(m.vt, rectangle)
        demo.io.write(out / (name + "-edited.obj"), m.points, uv, m.faces)
    edited = out / "compact-edited.obj"
    detail = out / "restored"
    _, restore_pin = demo.app.deliver(
        detail, grid, receipt=proxy / "receipt.json", pin=prep_pin,
        edited=edited, edited_sha256=demo.app.digest(edited))
    target = demo.imported(out / "full-edited.obj", tools, out, "reference")
    expected = {r["mode"]: r for r in rows("outcomes.csv")
                if r["scroll"] == case and r["editor"] == "compact"}
    checks = {}
    for mode, obj in (("direct", edited), ("transfer", detail / "surface.obj")):
        actual = demo.imported(obj, tools, out, mode)
        result = demo.compare(target, actual)
        recorded = expected[mode]
        matched = all(
            result[k][key] == int(recorded[k + "_" + key])
            for k in ("points", "quads") for key in ("lost", "added")
        )
        matched &= all(
            math.isclose(float(result[field]), float(recorded[ref]), rel_tol=1e-6, abs_tol=1e-6)
            for field, ref in (("max_xyz", "xyz_maximum"), ("rms_xyz", "xyz_rmse"))
        )
        matched &= all(result[k]["target"] == int(spec["reference_" + k]) for k in ("points", "quads"))
        checks[mode] = dict(matches_reference_metrics=matched, measurements=result)
    record = dict(scroll=case, native_export=export, receipt_sha256=restore_pin,
                  bounds=rectangle, compact_results=checks)
    with (out / "nonlinear.json").open("x", encoding="utf8") as f:
        json.dump(record, f, indent=2, sort_keys=True, allow_nan=False)
    return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("source", type=Path, help="One local TIFXYZ directory in sources.json")
    parser.add_argument("out", type=Path, help="New private comparison directory")
    parser.add_argument("--bin", type=Path, required=True, help="Trusted native Villa binary directory")
    a = parser.parse_args()
    info = run(a.source, a.out, a.bin)
    for method, item in info["compact_results"].items():
        m = item["measurements"]
        print(info["scroll"], method, "RMSE", m["rms_xyz"], "max", m["max_xyz"],
              "points lost", m["points"]["lost"], "added", m["points"]["added"])
    if not all(c["matches_reference_metrics"] for c in info["compact_results"].values()):
        raise SystemExit("Differences from published metrics. Inspect nonlinear.json.")
