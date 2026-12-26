"""Compare existing registered metric returns of the same edit. No native program is launched."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import patchobj as io


def read(obj, result):
    # Villa snaps metric VT to a lattice with four texture units per slot.
    uv = io.pruned(io.read(Path(obj))).vt / 4
    low, high = uv.min(0), uv.max(0)
    bounds = np.r_[low, high]
    io.require(np.isfinite(bounds).all() and np.all(bounds == np.rint(bounds)),
               "Need integral face-used VT bounds on the step-four lattice")
    u, v, right, bottom = map(int, bounds)
    folder = Path(result)
    io.require(not (folder / "mask.tif").exists(), "This diagnostic requires an unmasked return")
    xyz, live, _, _ = io.load_surface(folder, expected_native_yx=(bottom-v+1, right-u+1))
    return (u, v), xyz, live


def shared(grids, quads=False):
    masks = [io.complete(m) if quads else m for _, _, m in grids]
    x = max(p[0] for p, _, _ in grids)
    y = max(p[1] for p, _, _ in grids)
    w = max(0, min(p[0]+m.shape[1] for (p, _, _), m in zip(grids, masks))-x)
    h = max(0, min(p[1]+m.shape[0] for (p, _, _), m in zip(grids, masks))-y)
    cuts = [(slice(y-v, y-v+h), slice(x-u, x-u+w)) for (u, v), _, _ in grids]
    common = np.ones((h, w), bool)
    for m, cut in zip(masks, cuts):
        common &= m[cut]
    return cuts, common


def support(reference, candidate, quads):
    _, common = shared([reference, candidate], quads)
    def count(g):
        return int((io.complete(g[2]) if quads else g[2]).sum())
    n = int(common.sum())
    return dict(retained=n, lost=count(reference)-n, added=count(candidate)-n)


def errors(a, b, cuts, mask):
    if not mask.any():
        return dict(n=0, rmse=None, maximum=None)
    delta = a[1][cuts[0]][mask].astype(float) - b[1][cuts[1]][mask]
    e = np.linalg.norm(delta, axis=1)
    p50, p95, p99 = np.quantile(e, [.50, .95, .99])
    return dict(n=len(e), rmse=float(np.sqrt(np.mean(e * e))), maximum=float(e.max()),
                p50=float(p50), p95=float(p95), p99=float(p99),
                gt_0_01=int((e > .01).sum()), gt_1=int((e > 1).sum()), gt_5=int((e > 5).sum()))


def compare(reference, candidates):
    """Support uses the union. Error uses only corresponding valid positions."""
    io.require(candidates, "Supply a candidate")
    slices, common = shared([reference, *candidates.values()])
    result = {}
    for i, (name, grid) in enumerate(candidates.items(), 1):
        p, q = [support(reference, grid, quads) for quads in (False, True)]
        pair = errors(reference, grid, *shared([reference, grid]))
        matched = errors(reference, grid, (slices[0], slices[i]), common)
        passed = (p["lost"] + p["added"] + q["lost"] + q["added"] == 0
                  and pair["maximum"] is not None and pair["maximum"] <= .01)
        result[name] = dict(points=p, quads=q, pair=pair, common=matched, strict=passed)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--reference", nargs=2, metavar=("OBJ", "RETURN_DIR"), required=True)
    parser.add_argument("--candidate", action="append", nargs=3,
                        metavar=("LABEL", "OBJ", "RETURN_DIR"), required=True)
    args = parser.parse_args()
    if len({r[0] for r in args.candidate}) != len(args.candidate):
        parser.error("Choose distinct candidate labels")
    try:
        ref = read(*args.reference)
        results = compare(ref, {k: read(path, folder) for k, path, folder in args.candidate})
    except (ValueError, OSError, TypeError, KeyError) as exc:
        parser.error(str(exc))
    print(json.dumps(results, indent=2, allow_nan=False))
