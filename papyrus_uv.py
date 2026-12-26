"""Edit a compact metric-UV OBJ, then apply its texture map to source TIFXYZ detail.

Retain the receipt SHA-256 separately at preparation. For a designated edit,
independently retain the edited OBJ SHA-256 when that edit is finalized.
Bare OBJ bytes carry no trusted producer or source identity.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile

import numpy as np

import adaptive
import edit_check
import lift
import patchobj as io
import precision
import warp

FORMAT = "papyrus-uv-edit/1"
CREDIT = (
    "Original geometry from Vesuvius Challenge and Angelotti et al. "
    "Use only with authorized input. Preserve the source credit and applicable data license. "
    "Derived grid support, metric texture coordinates and edited UV transfer. No endorsement."
)


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _snapshot(path, label, pin, *, limit=None):
    """Read once, then bind both the parser and the reported hash to those bytes."""
    with Path(path).open("rb") as f:
        data = f.read() if limit is None else f.read(limit + 1)
    io.require(limit is None or len(data) <= limit, f"{label} exceeds the byte limit")
    actual = hashlib.sha256(data).hexdigest()
    if pin is not None:
        io.require(
            isinstance(pin, str) and actual == pin.lower(),
            f"{label} does not match separately retained SHA-256",
        )
    return data, actual


def canonical(faces):
    # Same oriented triangles, allowing cyclic rotation and changes of face order.
    keys = np.take_along_axis(faces, (np.arange(3) + faces.argmin(axis=1)[:, None]) % 3, axis=1)
    return keys[np.lexsort(keys.T[::-1])]


def raster_size(vt):
    extent = np.ptp(np.asarray(vt, dtype=np.float32), axis=0)
    io.require(
        np.all(np.isfinite(extent)) and np.all(extent > 0) and np.max(extent) < 1_000_000,
        "invalid or excessive metric range",
    )
    return np.maximum(2, 1 + np.ceil(extent).astype(np.int64) // 4)


def raster_contract(vt, faces):
    """Check the metric downsample-4 sampling convention on the serialized float32 UV."""
    p = np.asarray(vt, np.float32)
    used = np.unique(faces)
    io.require(len(used) == len(p), "unexpected unused vertex")
    low = p.min(0)
    high = p.max(0)
    extent = high - low
    io.require(
        np.all(np.isfinite(extent)) and np.all(extent > 0) and np.max(extent) < 1_000_000,
        "invalid or excessive metric range",
    )
    dimensions = raster_size(p)
    io.require(
        int(dimensions[0]) * int(dimensions[1]) <= 64_000_000, "downsampled raster exceeds 64M points"
    )
    px = (p.astype(np.float64) - low) / extent * (dimensions - 1)
    snapped = np.floor(px * 256 + 0.5).astype(np.int64)
    check = edit_check.validate(snapped, faces)
    projected = low + (snapped / 256) * (extent / (dimensions - 1))
    max_motion = float(np.linalg.norm(projected - p, axis=1).max())
    return dict(
        min_uv=low.tolist(),
        max_uv=high.tolist(),
        shape_yx=dimensions[::-1].tolist(),
        metric_step=(extent / (dimensions - 1)).tolist(),
        snap=check,
        max_snap_motion_uv=max_motion,
    )


def verify_topology(mesh, points, faces):
    io.require(
        len(mesh.points) == len(points) and len(mesh.faces) == len(faces),
        "vertex or face count changed",
    )
    io.require(
        np.array_equal(canonical(mesh.faces), canonical(faces)),
        "positive vertex numbering, topology or winding differs",
    )
    io.require(
        np.array_equal(mesh.points, points.astype(np.float32)),
        "XYZ or vertex ordering differs. Preserve positions as float32.",
    )
    io.require(np.isfinite(mesh.vt).all(), "incomplete texture vertices")


def create_surface(folder, source, step):
    xyz, live, scale, pins = io.load_surface(source)
    io.require(1 <= step <= 64, "choose a step from 1 to 64")
    uv, faces = adaptive.triangles(live, step)
    io.require(len(faces) > 0, "no complete quads")
    io.require(
        2 * int(io.complete(live).sum()) <= edit_check.MAX_FACES, "fine grid exceeds validation limit"
    )
    path = folder / "surface.obj"
    io.write(path, io.sample(xyz, uv), io.metric(uv, scale), faces)
    proof = dict(
        format=FORMAT,
        source=pins,
        shape=list(live.shape),
        scale=scale.tolist(),
        step=step,
        vertices=len(uv),
        faces=len(faces),
        complete=int(io.complete(live).sum()),
        obj_sha256=digest(path),
        credit=CREDIT,
        origin="local top-left of the supplied grid",
        policy="retain original vertex order and XYZ, texture edit only, preserve metric units",
    )
    return proof


def restore_surface(folder, source, receipt, pin, edited, *, edited_sha256=None):
    io.require(isinstance(pin, str), "supply the separately retained receipt SHA-256")
    receipt_bytes, receipt_digest = _snapshot(receipt, "receipt", pin)
    spec = json.loads(receipt_bytes)
    del receipt_bytes
    io.require(
        spec["format"] == FORMAT and type(spec["step"]) == int and 1 <= spec["step"] <= 64,
        "wrong preparation format or step",
    )
    xyz, live, scale, pins = io.load_surface(source)
    io.require(
        spec["source"] == pins
        and spec["shape"] == list(live.shape)
        and spec["scale"] == scale.tolist(),
        "TIFXYZ source or mask changed",
    )
    uv, faces = adaptive.triangles(live, spec["step"])
    points = io.sample(xyz, uv)
    io.require(
        len(uv) == spec["vertices"] and len(faces) == spec["faces"], "reconstructed support differs"
    )
    # Regenerate the pre-edit proxy inside this run's temporary directory.
    # The caller need not retain another unmodified OBJ.
    tmp = folder / "original.obj"
    io.write(tmp, points, io.metric(uv, scale), faces)
    io.require(digest(tmp) == spec["obj_sha256"], "export does not reproduce on this machine")
    tmp.unlink()
    edit_bytes, edit_digest = _snapshot(edited, "edited OBJ", edited_sha256, limit=io.MAX_OBJ_BYTES)
    mesh = io.parse(edit_bytes)
    del edit_bytes
    verify_topology(mesh, points, faces)
    input_precision = precision.check(mesh, faces, scale, uv)
    check_proxy = edit_check.validate(mesh.vt, faces)
    cells = io.complete(live)
    field = lift.lift(io.incident(cells), uv, faces, mesh.vt)
    full_uv, full_faces = adaptive.triangles(live, 1)
    full_vt = io.sample(field, full_uv).astype(np.float32)
    check_fine = edit_check.validate(full_vt, full_faces)
    raster = raster_contract(full_vt, full_faces)
    difference = warp.error(field, uv, faces, mesh.vt, cells)
    before = raster_size(io.metric(uv, scale))[::-1].tolist()
    # Convexity applies on the forward chart only, not to raster membership.
    estimated = (
        difference["max_rounded_error"]
        + input_precision["max_rounding_uv"]
        + raster["max_snap_motion_uv"]
    )
    out = folder / "surface.obj"
    io.write(out, io.sample(xyz, full_uv), full_vt, full_faces)
    return dict(
        format=FORMAT,
        source=pins,
        edited_sha256=edit_digest,
        receipt_sha256=receipt_digest,
        original_raster_yx=before,
        raw_to_snapped_uv_estimate=estimated,
        edited_sha256_checked=edited_sha256 is not None,
        input_precision=input_precision,
        step=spec["step"],
        proxy=check_proxy,
        fine=check_fine,
        raster=raster,
        warp=difference,
        obj_sha256=digest(out),
        credit=CREDIT,
        policy="lift sampled at every incident source vertex, then retessellate as original complete quads",
        warning="Keep metric UV units. Never normalize to [0,1]. Check original and edited raster dimensions. "
        "An estimate of forward UV error does not guarantee raster membership. "
        "See warp.max_rounded_error for differences INSIDE faces in metric UV units. "
        "The return preserves original vertices. The continuous edit may differ. "
        "SHA-256 alone cannot prove editor origin. A bare OBJ carries no trusted "
        "producer identity or binding to a particular preparation.",
    )


def deliver(out, source, *, step=8, receipt=None, pin=None, edited=None, edited_sha256=None):
    dest = Path(out).absolute()
    parent = dest.parent.resolve(strict=True)
    io.require(
        parent.is_dir() and not parent.is_relative_to(Path(source).resolve(strict=True)),
        "choose an existing parent outside the TIFXYZ input",
    )
    dest = parent / dest.name
    io.require(not os.path.lexists(dest), "use a new output directory")
    with tempfile.TemporaryDirectory(dir=parent, prefix=".uv-staging-") as td:
        stage = Path(td) / "ready"
        stage.mkdir()
        if receipt is None:
            io.require(edited_sha256 is None, "an edited OBJ digest requires restore with a receipt")
            doc = create_surface(stage, source, step)
        else:
            io.require(pin and edited, "supply both edited OBJ and trusted digest")
            doc = restore_surface(stage, source, receipt, pin, edited, edited_sha256=edited_sha256)
        proof = stage / "receipt.json"
        encoded = (json.dumps(doc, allow_nan=False, sort_keys=True, indent=2) + "\n").encode()
        proof.write_bytes(encoded)
        stamp = hashlib.sha256(encoded).hexdigest()
        io.require(not os.path.lexists(dest), "destination appeared during processing")
        stage.rename(dest)
    return doc, stamp


def main():
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    actions = p.add_subparsers(dest="command", required=True)
    for action in ("prepare", "restore"):
        cmd = actions.add_parser(action, allow_abbrev=False)
        cmd.add_argument("source", type=Path)
        cmd.add_argument("out", type=Path)
        if action == "prepare":
            cmd.add_argument("--step", type=int, default=8)
        else:
            cmd.add_argument("--receipt", type=Path, required=True)
            cmd.add_argument(
                "--sha256",
                dest="pin",
                required=True,
                help="SHA-256 retained separately when the preparation receipt was created",
            )
            cmd.add_argument("--edited", type=Path, required=True)
            cmd.add_argument(
                "--edited-sha256",
                help="optional independent SHA-256 of the intended edited OBJ bytes. "
                "A digest cannot prove editor origin.",
            )
    args = vars(p.parse_args())
    action = args.pop("command")
    try:
        doc, stamp = deliver(**args)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, ArithmeticError) as err:
        p.error(str(err))
    report = dict(command=action, sha256=stamp, obj_sha256=doc["obj_sha256"])
    if action == "prepare":
        report["warning"] = (
            "Keep metric UV units. Do not normalize to [0,1]. Retain the source and intended edit digests."
        )
    else:
        report.update(
            before_yx=doc["original_raster_yx"],
            after_yx=doc["raster"]["shape_yx"],
            max_input_rounding_uv=doc["input_precision"]["max_rounding_uv"],
            max_uv_discrepancy=doc["warp"]["max_rounded_error"],
            raw_to_snapped_uv_estimate=doc["raw_to_snapped_uv_estimate"],
            edited_sha256_checked=doc["edited_sha256_checked"],
            warning=doc["warning"],
        )
    print(json.dumps(report, allow_nan=False))


if __name__ == "__main__":
    main()
