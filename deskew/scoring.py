"""Same-lattice stock TIFXYZ comparisons after the fixed U-V/16 edit.

Caller checks the absolute metric UV frame before calling. No translation,
fitting, cropping or warping is performed. NumPy performs all scoring.
"""
import json
from pathlib import Path

import numpy as np
import tifffile


def _read(folder):
    def plane(name, dtype):
        with tifffile.TiffFile(folder / name) as tif:
            p = tif.pages[0]
            if (len(tif.pages) != 1 or p.ndim != 2 or p.dtype != dtype
                    or p.tags.valueof("Orientation", 1) != 1):
                raise ValueError(f"unsupported native plane {name}")
            return p.asarray(maxworkers=1)

    meta = json.loads((folder / "meta.json").read_bytes())
    scale = np.asarray(meta.get("scale"))
    if (scale.shape != (2,) or scale.dtype.kind not in "iuf" or not np.isfinite(scale).all()
            or not (scale > 0).all()):
        raise ValueError("expected two positive finite native scale entries")
    xyz = [plane(c + ".tif", np.float32) for c in "xyz"]
    x, y, z = xyz
    if x.shape != y.shape or y.shape != z.shape:
        raise ValueError("different XYZ plane dimensions")
    live = np.isfinite(x) & np.isfinite(y) & np.isfinite(z) & (x >= 0) & (y >= 0) & (z > 0)
    mask = plane("mask.tif", np.uint8) if (folder / "mask.tif").is_file() else None
    if mask is not None:
        if mask.shape != x.shape:
            raise ValueError("mask dimensions differ")
        live &= mask != 0
    return xyz, live, mask, scale.tolist()


def _support(a, b):
    x, y, both = map(int, (a.sum(), b.sum(), np.count_nonzero(a & b)))
    return dict(slots=int(a.size), actual=x, reference=y, common=both,
                missing=y-both, extra=x-both, coverage=both/y if y else None)


def _cells(m):
    return m[:-1, :-1] & m[:-1, 1:] & m[1:, :-1] & m[1:, 1:]


def compare(actual_folder: Path, reference_folder: Path):
    """Measure support and Euclidean voxel error over common valid XYZ only."""
    a, x, ma, sa = _read(Path(actual_folder))
    b, y, mb, sb = _read(Path(reference_folder))
    if x.shape != y.shape:
        raise ValueError("different native extents; no alignment permitted")
    points = _support(x, y)
    cells = _support(_cells(x), _cells(y))
    n = points["common"]
    err = np.empty(n, dtype=np.float64)
    words, shared, same_bits = [0]*3, [0]*3, 0
    pos = 0
    for row in range(0, x.shape[0], 128):
        sl = slice(row, row + 128)
        use = x[sl] & y[sl]
        size = int(use.sum())
        sq = np.zeros(size, dtype=np.float64)
        changed = np.zeros(size, dtype=bool)
        for i, (p, q) in enumerate(zip(a, b)):
            diff = p[sl].view(np.uint32) != q[sl].view(np.uint32)
            words[i] += int(diff.sum())
            hit = diff[use]
            shared[i] += int(hit.sum())
            changed |= hit
            d = p[sl][use].astype(np.float64) - q[sl][use]
            sq += d*d
        same_bits += size - int(changed.sum())
        np.sqrt(sq, out=err[pos:pos+size])
        pos += size
    xyz = dict(common=n, exact_values=int(np.count_nonzero(err == 0)), exact_bits=same_bits,
               different_words_all=words, different_words_common=shared,
               over_0_01=int(np.count_nonzero(err > 0.01)),
               rms=float(np.sqrt(np.sum(np.square(err)) / n)) if n else None,
               max=float(err.max()) if n else None,
               p95=float(np.percentile(err, 95, overwrite_input=True)) if n else None)
    return dict(shape_yx=list(x.shape), points=points, cells=cells, xyz=xyz,
                actual_scale=sa, reference_scale=sb, scale_equal=(sa == sb),
                masks_present=[ma is not None, mb is not None],
                mask_different=None if ma is None or mb is None else int(np.count_nonzero(ma != mb)))
