"""Run the local controlled UV edit and optional native comparison on fresh paths.

Without --source, this generates a masked synthetic surface.
Without --bin, only the edit, export, restore and geometry checks run.
"""

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import time

for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ[name] = "1"
import numpy as np

import adaptive
import oracle
import papyrus_uv as app
import patchobj as io
from test_operator import fixture, shear


def native(command, args, tool_dir, root, log_name):
    program = tool_dir / (command + (".exe" if os.name == "nt" else ""))
    io.require(program.is_file(), "missing command " + command)
    environment = dict(
        os.environ, CUDA_VISIBLE_DEVICES="-1", OPENCV_FOR_THREADS_NUM="1", TBB_NUM_THREADS="1"
    )
    t = time.perf_counter()
    proc = subprocess.run(
        [str(program), *map(str, args)],
        cwd=root,
        capture_output=True,
        env=environment,
        stdin=subprocess.DEVNULL,
        timeout=300,
    )
    result = dict(
        sha256=app.digest(program), returncode=proc.returncode, seconds=time.perf_counter() - t
    )
    with (root / (log_name + ".log")).open("xb") as log:
        log.write(proc.stdout + b"\n" + proc.stderr)
    io.require(proc.returncode == 0, "native command failed, see " + log_name + ".log")
    return result


def imported(path, tool_dir, root, name):
    mesh = io.pruned(io.read(path))
    grid_min = mesh.vt.min(axis=0) / 4
    grid_max = mesh.vt.max(axis=0) / 4
    for bound in (grid_min, grid_max):
        io.require(
            np.array_equal(bound, np.rint(bound)), "benchmark needs an integral slot origin and extent"
        )
    expected = tuple(int(n) for n in (grid_max - grid_min + 1)[::-1])
    io.require(min(expected) >= 2 and expected[0] * expected[1] <= 4_000_000,
               "comparison needs a native grid of at most four million samples")
    dest = root / (name + ".tifxyz")
    io.require(not dest.exists(), "use new output")
    info = native(
        "vc_obj2tifxyz", [path, dest, "--uv-metric", "--uv-downsample=4"], tool_dir, root, name
    )
    xyz, live, scale, _ = io.load_surface(dest, expected_native_yx=expected)
    io.require(
        live.shape == expected,
        "unexpected metric return shape",
    )
    info.update(
        shape_yx=list(live.shape),
        slot_origin=grid_min.astype(int).tolist(),
        saved_scale=scale.tolist(),
        valid=int(live.sum()),
    )
    return info, xyz, live


def compare(reference, other):
    t, a, m = reference
    q, b, n = other
    p0, p1 = map(np.array, (t["slot_origin"], q["slot_origin"]))
    low = np.minimum(p0, p1)
    high = np.maximum(p0 + m.shape[::-1], p1 + n.shape[::-1])

    def place(mask, origin):
        u, v = origin - low
        yx = (slice(v, v + mask.shape[0]), slice(u, u + mask.shape[1]))
        dst = np.zeros((high - low)[::-1], bool)
        dst[yx] = mask
        return dst, yx

    mt, st = place(m, p0)
    mq, sq = place(n, p1)
    common = mt & mq
    diff = a[common[st]].astype(float) - b[common[sq]]

    def counts(target, actual):
        return dict(
            target=int(target.sum()),
            added=int((actual & ~target).sum()),
            lost=int((target & ~actual).sum()),
        )

    return dict(
        points=counts(mt, mq),
        quads=counts(io.complete(mt), io.complete(mq)),
        postmask_quads=counts(io.complete(mt), io.complete(common)),
        max_xyz=float(np.linalg.norm(diff, axis=1).max()) if len(diff) else None,
        rms_xyz=float(np.sqrt(np.sum(diff * diff) / len(diff))) if len(diff) else None,
        reference=q,
    )


def run(source, root, tools):
    root = root.absolute()
    io.require(
        source is None or not root.resolve().is_relative_to(source.resolve()), "output inside source"
    )
    root.mkdir()
    grid = root / "source.tifxyz"
    if source is None:
        fixture(grid, "mask")
    else:
        grid.mkdir()
        for name in ("x.tif", "y.tif", "z.tif", "meta.json", "mask.tif"):
            if (source / name).is_file():
                shutil.copyfile(source / name, grid / name)
    xyz, mask, scale, _ = io.load_surface(grid)
    io.require(np.all(scale == np.float32(0.05)), "controlled example expects both scales 0.05")
    cells = io.complete(mask)
    io.require(int(cells.sum()) <= 125000, "use a smaller supported grid")
    stage = root / "proxy"
    report, pin = app.deliver(stage, grid, step=8)
    draft = io.read(stage / "surface.obj")
    uv = draft.vt / 20
    io.require(np.array_equal(uv, uv.round()), "unexpected source coordinates")
    area = oracle.audit(cells, uv.astype(np.int64)[draft.faces])
    io.require(area["exact_in_domain_support"] and not area["overlap_cells"], "proxy support changed")
    edited = root / "edited.obj"
    io.write(edited, draft.points, shear(draft.vt), draft.faces)
    ready = root / "detail"
    receipt, _ = app.deliver(
        ready,
        grid,
        receipt=stage / "receipt.json",
        pin=pin,
        edited=edited,
        edited_sha256=app.digest(edited),
    )
    fine = io.read(ready / "surface.obj")
    coords, tri = adaptive.triangles(mask, 1)
    io.require(
        np.array_equal(fine.points, io.sample(xyz, coords)) and np.array_equal(fine.faces, tri),
        "detailed vertices or topology changed",
    )
    io.require(
        np.array_equal(fine.vt, shear(coords.astype(float) * 20)),
        "scripted shear correspondence changed",
    )
    result = dict(
        synthetic=source is None,
        source_cells=int(cells.sum()),
        proxy_faces=report["faces"],
        fine_faces=len(tri),
        proxy_bytes=(stage / "surface.obj").stat().st_size,
        receipt_bytes=(stage / "receipt.json").stat().st_size,
        expanded_bytes=(ready / "surface.obj").stat().st_size,
        proxy_domain=area,
        max_uv_delta=receipt["warp"]["max_rounded_error"],
    )
    if tools is not None:
        tools = tools.resolve(strict=True)
        for name, pct in (("full", "100"), ("stock", "1.5")):
            original = root / (name + ".obj")
            result[name + "_export"] = native(
                "vc_tifxyz2obj", [grid, original, "--keep=" + pct], tools, root, name + "-export"
            )
            if not original.is_file() or original.stat().st_size == 0:
                io.require(name != "full", "empty native reference")
                result["stock"] = {"empty": True}
                continue
            obj = io.pruned(io.read(original))
            lattice = obj.vt / 20
            io.require(np.array_equal(lattice, lattice.round()), "stock UVs off registered lattice")
            result[name + "_domain"] = oracle.audit(cells, lattice.astype(np.int64)[obj.faces])
            changed = root / (name + "-edit.obj")
            io.write(changed, obj.points, shear(obj.vt), obj.faces)
            data = imported(changed, tools, root, name + "-return")
            if name == "full":
                ref = data
                result["full"] = ref[0]
            else:
                result["stock"] = compare(ref, data)
        result["direct"] = compare(ref, imported(edited, tools, root, "direct"))
        result["lifted"] = compare(ref, imported(ready / "surface.obj", tools, root, "lifted"))
    with (root / "checks.json").open("x", encoding="utf8") as f:
        json.dump(result, f, sort_keys=True, indent=2, allow_nan=False)
    if tools is not None:
        out = result["lifted"]
        io.require(
            out["max_xyz"] is not None
            and out["max_xyz"] <= 0.01
            and all(out[metric][k] == 0 for metric in ("points", "quads") for k in ("added", "lost")),
            "unexpected native return, see checks.json",
        )
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    p.add_argument("out", type=Path)
    p.add_argument("--source", type=Path)
    p.add_argument("--bin", type=Path)
    args = p.parse_args()
    print(json.dumps(run(args.source, args.out, args.bin), indent=2, sort_keys=True, allow_nan=False))
