"""Compare an actual Blender Data Transfer export with the trusted direct result.
Output metrics to stdout. Non-equivalence exits with code 1. Trusted local files only.
"""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "editor"), str(ROOT)]
import patchobj as io
import edit_check
import papyrus_uv as pu
from check_return import read_grid


def frame(mesh):
    uv = mesh.vt[np.unique(mesh.faces)].astype(np.float32)
    lo, hi = uv.min(0), uv.max(0)
    dims = np.maximum(2, 1 + np.ceil(hi - lo).astype(np.int64) // 4)
    return lo.tolist(), hi.tolist(), dims[::-1].tolist()


def deviation(delta):
    n = np.linalg.norm(delta, axis=-1)
    if not n.size:
        return None
    return dict(count=int(n.size), rms=float(np.sqrt(np.mean(n * n))),
                median=float(np.median(n)), p95=float(np.percentile(n, 95)),
                maximum=float(n.max()), above_01=int(np.count_nonzero(n > 0.01)))


def uv_stats(actual, direct, original):
    d = actual - direct
    want = np.any(original != direct, axis=1)
    return dict(**deviation(d), changed=int(np.any(d != 0, axis=1).sum()),
                over_002_component=int(np.any(abs(d) > 0.002, axis=1).sum()),
                bias=d.mean(axis=0).tolist(), expected_changes=int(want.sum()),
                unchanged_where_expected=int((want & np.all(actual == original, axis=1)).sum()))


def geometry(full, transferred, direct):
    target, test, ref = [io.read(p) for p in (full, transferred, direct)]
    for mesh in (target, test):
        pu.verify_topology(mesh, ref.points, ref.faces)
    f = test.faces
    uv = test.vt[f]
    a, b, c = np.moveaxis(uv, 1, 0)
    u, v = b - a, c - a
    det = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
    failure = None
    try:
        edit_check.validate(test.vt, f)
        pu.raster_contract(test.vt, f)
    except (ValueError, ArithmeticError, RuntimeError) as e:
        failure = str(e)
    test_frame, ref_frame = frame(test), frame(ref)
    ids = f.ravel()
    return dict(strict_failure=failure, vertices=len(test.points), faces=len(f),
                face_order_equal=bool(np.array_equal(test.faces, ref.faces)),
                negative=int((det < 0).sum()), zero=int((det == 0).sum()),
                affected_faces=int(np.any(uv != ref.vt[f], axis=(1, 2)).sum()),
                affected_faces_over_002=int(np.any(abs(uv - ref.vt[f]) > 0.002, axis=(1, 2)).sum()),
                nodes=uv_stats(test.vt, ref.vt, target.vt),
                corners=uv_stats(test.vt[ids], ref.vt[ids], target.vt[ids]),
                same_frame=test_frame == ref_frame, expected_shape=test_frame[2])


def support(a, b):
    return dict(actual=int(a.sum()), reference=int(b.sum()), common=int((a & b).sum()),
                lost=int((~a & b).sum()), gained=int((a & ~b).sum()))


def grids(test, reference, geom):
    a, x, ma, sa = read_grid(test)
    b, y, mb, sb = read_grid(reference)
    result = dict(actual=int(x.sum()), reference=int(y.sum()),
                  shapes=[list(x.shape), list(y.shape)], scale_equal=sa["scale"] == sb["scale"],
                  metadata_changes=sorted(k for k in sa.keys() | sb.keys() if sa.get(k) != sb.get(k)),
                  mask_files=[ma is not None, mb is not None])
    if not geom["same_frame"] or x.shape != y.shape or list(x.shape) != geom["expected_shape"]:
        return result
    first, second = np.stack(a, axis=-1), np.stack(b, axis=-1)
    diff = first.view(np.uint32) != second.view(np.uint32)
    common = x & y
    result.update(points=support(x, y), quads=support(io.complete(x), io.complete(y)),
                  changed_words=int(diff.sum()), changed_sites=int(diff.any(axis=2).sum()),
                  changed_common_words=int(diff[common].sum()),
                  changed_common_sites=int(diff[common].any(axis=1).sum()),
                  changed_invalid_words=int(diff[~x & ~y].sum()),
                  masks_equal=np.array_equal(ma, mb) if ma is not None and mb is not None
                  else ma is None and mb is None,
                  common_xyz=deviation(first[common].astype(float) - second[common]))
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("full", "transferred", "direct", "returned", "reference"):
        p.add_argument("--" + key, type=Path, required=True)
    a = p.parse_args()
    geometry_report = geometry(a.full, a.transferred, a.direct)
    decoded = grids(a.returned, a.reference, geometry_report)
    print(json.dumps(dict(geometry=geometry_report, grid=decoded), allow_nan=False, indent=2))
    if (geometry_report["strict_failure"] or geometry_report["nodes"]["changed"]
            or not geometry_report["face_order_equal"] or decoded.get("changed_words") != 0
            or not decoded["masks_equal"] or not decoded["scale_equal"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
