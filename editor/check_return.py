"""Optional offline check of a private OBJ restore and two native TIFXYZ returns.

Use only with trusted private files. No geometry arrays are saved, rendered or
printed. No attempt is made to align, interpolate, repair or reindex either raster.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import tifffile


def same_file(a, b):
    if a.stat().st_size != b.stat().st_size:
        return False
    with a.open("rb") as left, b.open("rb") as right:
        for block in iter(lambda: left.read(1048576), b""):
            if block != right.read(len(block)):
                return False
        return not right.read(1)


def read_grid(folder):
    def plane(name):
        with tifffile.TiffFile(folder / name) as tif:
            page = tif.pages[0]
            if len(tif.pages) != 1 or page.ndim != 2 or page.tags.valueof("Orientation", 1) != 1:
                raise ValueError("expected a single, top-left TIFF grid")
            return page.asarray(maxworkers=1)

    xyz = [plane(k + ".tif") for k in "xyz"]
    if any(x.shape != xyz[0].shape or x.dtype != np.float32 for x in xyz):
        raise ValueError("inconsistent native XYZ grid")
    x, y, z = xyz
    validity = np.isfinite(x) & np.isfinite(y) & np.isfinite(z) & (x >= 0) & (y >= 0) & (z > 0)
    mask = plane("mask.tif") if (folder / "mask.tif").is_file() else None
    if mask is not None:
        if mask.shape != x.shape or mask.dtype != np.uint8:
            raise ValueError("unsupported native mask layout")
        validity &= mask != 0
    meta = json.loads((folder / "meta.json").read_bytes())
    return xyz, validity, mask, meta


def compare(actual, reference):
    a, x, mask_a, ma = read_grid(actual)
    b, y, mask_b, mb = read_grid(reference)
    if x.shape != y.shape:
        raise ValueError("different shapes. No remapping is permitted")
    different = [
        int(np.count_nonzero(p.view(np.uint32) != q.view(np.uint32))) for p, q in zip(a, b)
    ]
    masks_equal = None
    if mask_a is not None or mask_b is not None:
        masks_equal = mask_a is not None and mask_b is not None and np.array_equal(mask_a, mask_b)

    def cells(v):
        return v[:-1, :-1] & v[1:, :-1] & v[:-1, 1:] & v[1:, 1:]

    ca, cb = cells(x), cells(y)
    changed_fields = sorted(k for k in ma.keys() | mb.keys() if ma.get(k) != mb.get(k))
    return dict(
        shape_yx=list(x.shape),
        slots=int(x.size),
        xyz_different_float_words=different,
        explicit_mask_same=masks_equal,
        explicit_mask_files=[mask_a is not None, mask_b is not None],
        valid_points=[int(x.sum()), int(y.sum())],
        validity_disagreements=int(np.count_nonzero(x != y)),
        complete_quads=[int(ca.sum()), int(cb.sum())],
        quad_disagreements=int(np.count_nonzero(ca != cb)),
        scale_equal=ma["scale"] == mb["scale"],
        metadata_differences=changed_fields,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("restored", "direct", "returned", "stock"):
        p.add_argument("--" + name, type=Path, required=True)
    args = p.parse_args()
    same = same_file(args.restored, args.direct)
    result = compare(args.returned, args.stock)
    print(json.dumps({"identical_restored_obj": same, **result}, sort_keys=True))
    if not (
        same
        and result["scale_equal"]
        and not any(result["xyz_different_float_words"])
        and result["explicit_mask_same"] is not False
        and not result["validity_disagreements"]
        and not result["quad_disagreements"]
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
