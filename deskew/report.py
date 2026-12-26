"""Score the existing private run. Only compare matching native grids."""
from pathlib import Path
import argparse
import json
import sys

import numpy as np
import scoring
from bench import ORDER, check, load, save, digest, HERE


def frame(mesh):
    use = mesh.vt[np.unique(mesh.faces)].astype(np.float32)
    lo, hi = use.min(axis=0), use.max(axis=0)
    shape = app.raster_size(use)
    return dict(minimum=lo.tolist(), maximum=hi.tolist(),
                pitch=((hi - lo) / (shape - 1)).tolist(), shape_yx=shape[::-1].tolist())


def cost(folder, route, log):
    phases = dict(log["timing"])
    direct = route == "direct"
    if direct:
        del phases["restore"], phases["native"]
    else:
        phases.pop("direct", None)
    size = lambda path: (folder / path).stat().st_size if (folder / path).is_file() else 0
    editable = size("input.obj") + size("proxy/surface.obj")
    receipt = size("proxy/receipt.json")
    result = dict(stages=phases, elapsed=log["direct_s" if direct else "total_s"],
                  max_single_process=max(t["process_peak"] for t in phases.values()),
                  sampled_tree_rss=max(t["tree_sampled_rss"] for t in phases.values()),
                  editable=editable, receipt=receipt, edit_package=editable + receipt,
                  stock_raw=size("stock.obj"), edit_output=size("edited.obj"),
                  detail=0 if direct else size("detail/surface.obj"),
                  detail_receipt=0 if direct else size("detail/receipt.json"),
                  pin_record=size("digests.json"))
    if "blender" in phases:
        rec = load(folder / "editor.json")
        result.update(editor=rec["seconds"], changed_corners=rec["sheared_corners"],
                      corners=rec["before"][0]["corners"], audit_receipt=size("editor.json"))
    return result


def deskew(mesh):
    vt = mesh.vt.copy()
    vt[:, 0] -= vt[:, 1] / 16
    return vt


def analyse(data, run, route, reference, target, ref_frame):
    folder = run / ("adaptive" if route == "direct" else route)
    log = load(folder / "trial.json")
    if not log.get("done", route == "before"):
        return dict(completed=False, failed=[k for k,v in log["timing"].items() if v["exit"]])
    image = folder / ("direct.tifxyz" if route == "direct" else "native.tifxyz")
    obj = folder / ("stock.obj" if route == "before" else "detail/surface.obj" if route == "adaptive" else "edited.obj")
    test = io.pruned(io.read(obj))
    f = frame(test)
    _, live, mask, scale = scoring._read(image)
    check(list(live.shape) == f["shape_yx"], "unexpected native dimensions")
    row = dict(completed=True, vertices=len(test.points), faces=len(test.faces), shape_yx=list(live.shape),
               valid=int(live.sum()), complete=int(io.complete(live).sum()), mask_file=mask is not None,
               scale=scale, native_bytes=sum(p.stat().st_size for p in image.iterdir() if p.is_file()),
               pitch=f["pitch"], minimum_same=f["minimum"] == ref_frame["minimum"],
               maximum_same=f["maximum"] == ref_frame["maximum"], same_frame=f == ref_frame)
    if route == "before":
        row.update(stock_bytes=obj.stat().st_size, timing=log["timing"])
        return row
    row["cost"] = cost(folder, route, log)
    if route != "formula":
        input_obj = folder / ("proxy/surface.obj" if route in ("adaptive", "direct") else "input.obj")
        check(digest(input_obj) == log["input_pin"] and digest(folder / "edited.obj") == log["edit_pin"], "editor bytes changed")
        a, b = io.read(input_obj), io.read(folder / "edited.obj")
        app.verify_topology(b, a.points, a.faces)
        row["editor_exact"] = bool(np.array_equal(b.vt, deskew(a)))
        row["edit_vertices"], row["edit_faces"] = len(a.points), len(a.faces)
        row["max_edit_error"] = float(abs(b.raw_vt - deskew(a)).max())
    if route in ("adaptive", "full", "formula"):
        row["full_xyz_exact"] = bool(np.array_equal(test.points, reference.points))
        row["full_uv_exact"] = bool(np.array_equal(test.vt, reference.vt))
        row["oriented_faces_exact"] = bool(np.array_equal(app.canonical(test.faces),app.canonical(reference.faces)))
    if row["same_frame"]:
        row["score"] = scoring.compare(image, target)
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("release", "source", "run", "output"):
        p.add_argument("--" + key, type=Path, required=True)
    a = p.parse_args()
    global io, app
    sys.path.insert(0, str(a.release.resolve()))
    import patchobj as io
    import papyrus_uv as app
    for name, pin in load(HERE / "software.json").items():
        check(digest(a.release / name) == pin, "release drift")
    xyz, live, scale, pins = io.load_surface(a.source)
    check(pins == load(HERE / "source.json")["sha256"], "source drift")
    full = io.pruned(io.read(a.run / "full/edited.obj"))
    ref_grid = a.run / "full/native.tifxyz"
    before = io.pruned(io.read(a.run / "before/stock.obj"))
    dense = io.read(a.run / "full/input.obj")
    base = dict(original_shape_yx=list(live.shape), source_bytes=sum(f.stat().st_size for f in a.source.iterdir()),
                valid=int(live.sum()), incident=int(io.incident(io.complete(live)).sum()),
                complete=int(io.complete(live).sum()), raw_frame_equal=frame(before) == frame(dense),
                raw_vertices=len(before.points), raw_faces=len(before.faces),
                stock_vs_dense_uv=bool(np.array_equal(before.vt,dense.vt)),
                stock_vs_dense_xyz=bool(np.array_equal(before.points,dense.points)),
                stock_vs_dense_oriented=bool(np.array_equal(app.canonical(before.faces),app.canonical(dense.faces))))
    result = {k:analyse(xyz, a.run, k, full, ref_grid, frame(full)) for k in (*ORDER, "direct", "before")}
    ratio = result["full"]["cost"]["editable"] / result["adaptive"]["cost"]["edit_package"]
    r = result["adaptive"]
    acceptance = all(result[k]["editor_exact"] for k in ("full","adaptive")) and r["same_frame"]
    acceptance &= all(r[k] for k in ("full_xyz_exact", "full_uv_exact", "oriented_faces_exact"))
    acceptance &= all(result["formula"][k] for k in ("full_xyz_exact", "full_uv_exact", "oriented_faces_exact"))
    if r["same_frame"]:
        s = r["score"]
        acceptance &= all(s[k]["missing"] == s[k]["extra"] == 0 for k in ("points","cells"))
        acceptance &= s["xyz"]["max"] is not None and s["xyz"]["max"] <= .01
    save(a.output, dict(source=base, cases=result, size_ratio=ratio, passed=acceptance and ratio >= 2))
    for k,row in result.items():
        print(k, {i:row.get(i) for i in ("vertices","faces","shape_yx","valid","complete","same_frame","editor_exact","full_uv_exact")})
        if "score" in row:print(row["score"]["xyz"],row["score"]["points"],row["score"]["cells"])
    print("pre-edit",base,"ratio",ratio,"passed",acceptance and ratio>=2)


if __name__ == "__main__":
    main()
