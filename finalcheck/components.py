"""Four-connected source cell IDs and post-import grid diagnostics, NumPy only."""

import numpy as np


def _mask(a):
    a = np.asarray(a)
    if a.ndim != 2 or a.dtype != bool:
        raise ValueError("expected a 2-D Boolean mask")
    return a


def labels(cells):
    """Consecutive positive int32 component IDs ordered by first row-major cell.

    Horizontal and vertical edge contacts connect cells. Diagonals do not.
    """
    c = _mask(cells)
    if c.size > np.iinfo(np.int32).max:
        raise ValueError("cell raster exceeds int32 indexing")
    starts = c.copy()
    starts[:, 1:] &= ~c[:, :-1]
    # Each run of adjacent true cells starts with a unique provisional ID.
    run = starts.cumsum(dtype=np.int32).reshape(c.shape)
    count = int(run.flat[-1]) if run.size else 0
    run[~c] = 0
    if count < 2:
        return run
    # Each vertical overlap starts exactly where one of the two runs starts.
    pairs = c[:-1] & c[1:] & (starts[:-1] | starts[1:])
    a, b = run[:-1][pairs], run[1:][pairs]
    del pairs, starts
    if not len(a):
        return run
    parent = np.arange(count + 1, dtype=np.int32)
    while len(a):
        # Link larger roots to smaller roots and flatten the resulting forest.
        np.minimum.at(parent, np.maximum(a, b), np.minimum(a, b))
        while True:
            compressed = parent[parent]
            if np.array_equal(compressed, parent):
                break
            parent = compressed
        a, b = parent[a], parent[b]
        different = a != b
        a, b = a[different], b[different]
    ids = (parent == np.arange(count + 1, dtype=np.int32)).cumsum(dtype=np.int32) - 1
    return ids[parent][run]


def _inputs(owners, valid):
    v = _mask(valid)
    a = np.asarray(owners)
    if a.shape != v.shape or a.dtype.kind not in "iu":
        raise ValueError("expected aligned integer owners and Boolean validity")
    return a, v


def _corners(a):
    return a[:-1, :-1], a[:-1, 1:], a[1:, :-1], a[1:, 1:]


def complete(valid):
    """Quads with four valid returned samples."""
    a, b, c, d = _corners(_mask(valid))
    return a & b & c & d


def joins(owners, valid):
    """Complete returned quads containing two or more distinct positive IDs."""
    a, v = _inputs(owners, valid)
    p, q, r, s = _corners(a)
    hi = np.maximum(np.maximum(p, q), np.maximum(r, s))
    mixed = np.zeros(hi.shape, bool)
    for corner in (p, q, r, s):
        mixed |= (corner > 0) & (corner != hi)
    return mixed & complete(v)


def unknown(owners, valid):
    """Complete quads with at least one unresolved owner. May overlap joins."""
    a, v = _inputs(owners, valid)
    p, q, r, s = _corners(a)
    return complete(v) & ((p <= 0) | (q <= 0) | (r <= 0) | (s <= 0))


def jumps(xyz, valid, mixed, owners=None):
    """Longest Euclidean native XYZ jumps along valid grid edges, or None.

    Mixed edges include all four sides of flagged complete cells. If owners
    are given, cross-owner jumps use valid edges whose endpoints have different
    known positive owners, including edges outside any complete cell.
    """
    v, m = _mask(valid), _mask(mixed)
    p = np.asarray(xyz)
    if p.shape != v.shape + (3,) or p.dtype.kind not in "iuf" or m.shape != v[1:, 1:].shape:
        raise ValueError("expected aligned XYZ, validity and mixed-cell mask")
    if np.any(m & ~complete(v)):
        raise ValueError("mixed cells must be complete")
    if owners is not None:
        owners, _ = _inputs(owners, v)
    peaks = {"horizontal": None, "vertical": None, "mixed_edge": None}
    if owners is not None:
        peaks["cross_owner"] = None

    def update(key, values):
        if values.size:
            high = float(values.max())
            if not np.isfinite(high):
                raise ValueError("nonfinite jump on a valid edge")
            if peaks[key] is None or high > peaks[key]:
                peaks[key] = high

    # Transpose to process both edge directions with identical indexing.
    for transpose, name in ((False, "horizontal"), (True, "vertical")):
        a, b, c = (p.swapaxes(0, 1), v.T, m.T) if transpose else (p, v, m)
        own = owners.T if transpose and owners is not None else owners
        h, w = b.shape
        block = max(1, 65536 // max(1, w))
        for first in range(0, h, block):
            stop = min(h, first + block)
            ok = b[first:stop, :-1] & b[first:stop, 1:]
            if not ok.any():
                continue
            side = np.zeros_like(ok)
            end = min(stop, h - 1)
            if first < end:
                side[: end - first] |= c[first:end]
            begin = max(first, 1)
            if begin < stop:
                side[begin - first :] |= c[begin - 1 : stop - 1]
            d = a[first:stop, 1:][ok].astype(np.float64) - a[first:stop, :-1][ok]
            distance = np.linalg.norm(d, axis=1)
            update(name, distance)
            update("mixed_edge", distance[side[ok]])
            if own is not None:
                left, right = own[first:stop, :-1][ok], own[first:stop, 1:][ok]
                update("cross_owner", distance[(left > 0) & (right > 0) & (left != right)])
    peaks["adjacent"] = max(
        (peaks[n] for n in ("horizontal", "vertical") if peaks[n] is not None), default=None
    )
    return {"max_" + key + "_jump": value for key, value in peaks.items()}
