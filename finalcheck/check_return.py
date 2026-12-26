"""Read-only support check for B10 full-detail metric native returns."""

from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys
import numpy as np
import adaptive
import edit_check
import papyrus_uv as app
import patchobj as io

if __package__:
    from . import components, gap, native_grid
else:
    import components, gap, native_grid

MAX_ERROR = 0.01


def require(ok, message):
    if not ok:
        raise ValueError(message)


def _snapshot(path, pin, limit):
    with path.open("rb") as f:
        raw = f.read(limit + 1)
    require(len(raw) <= limit, "snapshot too large")
    require(
        isinstance(pin, str) and hashlib.sha256(raw).hexdigest() == pin.lower(),
        "receipt or OBJ digest mismatch",
    )
    return raw


def _snapped(vt, shape):
    # Normalize binary32 texture positions using the used face bounds.
    # The file identity and full, referenced topology are checked separately.
    p = vt.astype(np.float32)
    low = p.min(0)
    span = p.max(0) - low
    scaled = (p.astype(np.float64) - low) / span * (np.asarray(shape[::-1]) - 1) * 256.0
    lower = np.floor(scaled)
    return (lower + (scaled - lower >= 0.5)).astype(np.int64)


def _face_owners(uv, faces, source_valid):
    cells = io.complete(source_valid)
    source_labels = components.labels(cells)
    corners = uv[faces]
    origin = corners.min(1)
    require(np.all(corners.max(1) - origin == 1), "expected the original unit-cell tessellation")
    owners = source_labels[origin[:, 1], origin[:, 0]]
    require((owners > 0).all() and len(faces) == 2 * int(cells.sum()), "unexpected source ownership")
    return owners, int(source_labels.max())


def _counts(truth, seen):
    return dict(
        expected=int(truth.sum()),
        actual=int(seen.sum()),
        added=int((seen & ~truth).sum()),
        lost=int((truth & ~seen).sum()),
    )


def _compare(expected, actual, both):
    result = dict(common=int(both.sum()), over_limit=0, max_error=None, threshold=MAX_ERROR)
    if not result["common"]:
        return result
    maximum = 0.0
    rows = max(1, 65536 // both.shape[1])
    for begin in range(0, len(both), rows):
        s = slice(begin, begin + rows)
        m = both[s]
        if not m.any():
            continue
        d = actual[s][m].astype(np.float64) - expected[s][m]
        residual = np.linalg.norm(d, axis=1)
        result["over_limit"] += int((residual > MAX_ERROR).sum())
        maximum = max(maximum, float(residual.max()))
    result["max_error"] = maximum
    return result


def _topology(xyz, valid, owners, snapped, faces, source_count):
    complete = components.complete(valid)
    out_labels = components.labels(complete)
    joined = components.joins(owners, valid)
    crossing = gap.gaps(snapped, faces, complete)
    center = gap.uncovered_centers(snapped, faces, complete)
    unsafe = joined | crossing | center
    # Owners are known for every valid sample at this point.
    count = int(out_labels.max())
    ids = owners[:-1, :-1][complete].astype(np.int64)
    represented = np.unique(owners[valid])
    incident = io.incident(complete)
    in_cell = np.unique(owners[incident])
    pairs = np.unique(ids * (count + 1) + out_labels[complete])
    src = pairs // (count + 1)
    _, frequency = np.unique(src, return_counts=True)
    split = int(np.sum(frequency > 1)) if not joined.any() else None

    def changes(a, b):
        return int(((a > 0) & (b > 0) & (a != b)).sum())

    cross = changes(owners[:, :-1], owners[:, 1:]) + changes(owners[:-1], owners[1:])
    stats = dict(
        source_components=source_count,
        returned_components=count,
        components_without_samples=int(source_count - len(represented)),
        components_without_complete_cells=int(source_count - len(in_cell)),
        split_source_components=split,
        mixed_component_quads=int(joined.sum()),
        cross_component_edges=cross,
        boundary_crossing_quads=int(crossing.sum()),
        uncovered_center_quads=int(center.sum()),
        gap_quads=int((crossing | center).sum()),
        same_component_gap_quads=int(((crossing | center) & ~joined).sum()),
        flagged_quads=int(unsafe.sum()),
        maximum_jumps_voxels=components.jumps(xyz, valid, joined, owners),
    )
    return stats


def assess(source, restored, returned, pin, *, warn_jump=None):
    """Inspect immutable original, restore and actual output directories. No writes."""
    if warn_jump is not None:
        require(math.isfinite(warn_jump) and warn_jump > 0, "expected a positive finite jump threshold")
    source, restored, returned = map(Path, (source, restored, returned))
    doc = json.loads(_snapshot(restored / "receipt.json", pin, 1 << 20))
    require(
        doc["format"] == app.FORMAT and "fine" in doc and "raster" in doc, "need a B10 restore receipt"
    )
    original, source_valid, _, digests = io.load_surface(source)
    require(digests == doc["source"], "source files differ from the receipt")
    mesh = io.parse(_snapshot(restored / "surface.obj", doc["obj_sha256"], io.MAX_OBJ_BYTES))
    uv, faces = adaptive.triangles(source_valid, 1)
    require(
        len(faces)
        and np.array_equal(faces, mesh.faces)
        and np.array_equal(mesh.points, io.sample(original, uv)),
        "restored OBJ differs from registered source positions, ordering or faces",
    )
    require(np.array_equal(mesh.raw_vt, mesh.vt), "require exact binary32 texture serialization")
    require(
        doc["fine"]["vertices"] == len(uv) and doc["fine"]["faces"] == len(faces),
        "restore counts disagree",
    )
    edit_check.validate(mesh.vt, faces)
    contract = app.raster_contract(mesh.vt, faces)
    for name in ("shape_yx", "min_uv", "max_uv", "metric_step"):
        require(contract[name] == doc["raster"][name], "stored raster placement disagrees with geometry")
    shape = tuple(contract["shape_yx"])
    require(math.prod(shape) <= 4_000_000, "expected at most four million return samples")
    require(not (returned / "mask.tif").exists(), "unexpected native return mask")
    actual, valid, scale, output_hashes = io.load_surface(returned, expected_native_yx=shape)
    meta = json.loads(_snapshot(returned / "meta.json", output_hashes["meta.json"], 1 << 20))
    require(
        meta.get("format") == "tifxyz" and meta.get("type") == "seg",
        "expected a native segment directory",
    )
    require("mask.tif" not in output_hashes, "unexpected native return mask")
    require(
        np.all((actual == -1).all(axis=2) == ~valid),
        "expected a full (-1,-1,-1) sentinel at missing sites",
    )
    snapped = _snapped(mesh.vt, shape)
    edit_check.validate(snapped, faces)
    per_face, source_count = _face_owners(uv, faces, source_valid)
    expected, indices, frame = native_grid.raster(mesh.points, mesh.vt, faces, valid.shape)
    require(
        frame["ambiguous_samples"] == 0
        and frame["invalid_claims"] == 0
        and frame["degenerate_faces"] == 0
        and frame["flipped_faces"] == 0,
        "ambiguous native ownership",
    )
    modeled = indices >= 0
    mask_counts = _counts(modeled, valid)
    cells = _counts(components.complete(modeled), components.complete(valid))
    distances = _compare(expected, actual, modeled & valid)
    del expected
    result = dict(
        format="b10-return-check/1",
        status="INCONCLUSIVE",
        reasons=[],
        scope="Villa 54e1f07 metric UV, stretch 1, downsample 4, no cap or source flag",
        limitation="Grid consistency only. Does not certify editor intent, 3D fidelity or absence of folds.",
        receipt_sha256=pin.lower(),
        obj_sha256=doc["obj_sha256"],
        returned_hashes=output_hashes,
        raster=frame,
        saved_scale_xy=scale.astype(float).tolist(),
        points=mask_counts,
        complete_quads=cells,
        xyz_voxels=distances,
        topology=None,
        warn_jump=warn_jump,
    )
    if mask_counts["added"] or mask_counts["lost"]:
        result["reasons"].append(
            "Unexpected sample coverage. Added sites have no replay owner or expected sites are missing."
        )
    if distances["over_limit"] or not distances["common"]:
        result["reasons"].append("No common samples or native XYZ disagrees with the restored chart.")
    if not cells["actual"]:
        result["reasons"].append("No complete output quad.")
    if result["reasons"]:
        return result
    owners = np.zeros(shape, np.int32)
    owners[valid] = per_face[indices[valid]]
    del indices
    topo = _topology(actual, valid, owners, snapped, faces, source_count)
    result["topology"] = topo
    for key, why in (
        ("mixed_component_quads", "Complete returned quads join separate source components."),
        ("cross_component_edges", "Adjacent samples have different source owners."),
        ("gap_quads", "Complete returned quads span uncovered chart area."),
        ("components_without_complete_cells", "A source component has no surviving complete quad."),
        ("split_source_components", "A source component maps to several output components."),
    ):
        if topo[key]:
            result["reasons"].append(why)
    if warn_jump is not None and topo["maximum_jumps_voxels"]["max_adjacent_jump"] > warn_jump:
        result["reasons"].append("User-specified adjacent XYZ jump threshold exceeded.")
    result["status"] = "WARN" if result["reasons"] else "PASS"
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("source", type=Path)
    parser.add_argument("restored", type=Path)
    parser.add_argument("returned", type=Path)
    parser.add_argument(
        "--sha256", required=True, help="independently retained SHA-256 of the RESTORE receipt"
    )
    parser.add_argument(
        "--warn-jump", type=float, help="optional additional adjacent XYZ threshold in voxels"
    )
    args = parser.parse_args(argv)
    try:
        result = assess(args.source, args.restored, args.returned, args.sha256, warn_jump=args.warn_jump)
    except (
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OverflowError,
        RuntimeError,
        ArithmeticError,
    ) as error:
        result = dict(status="INCONCLUSIVE", reasons=[str(error)])
    except OSError:
        result = dict(status="INCONCLUSIVE", reasons=["Unavailable or unreadable input."])
    except (MemoryError, AttributeError):
        result = dict(
            status="INCONCLUSIVE", reasons=["Insufficient resources or unsupported data layout."]
        )
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    return {"PASS": 0, "WARN": 1, "INCONCLUSIVE": 2}[result["status"]]


if __name__ == "__main__":
    sys.exit(main())
