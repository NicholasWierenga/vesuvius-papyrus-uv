"""Lift a continuous, orientation-preserving texture edit onto a vertex mask.

The mask and integer UVs use the same local frame. This samples only the
requested lattice vertices. Triangle containment uses exact integer arithmetic.
Continuous support between vertices and global injectivity are separate checks.
"""

import numpy as np


_FACES = 8192
_BATCH = 65536
_EPS = np.finfo(np.float64).eps


def _cross(a, b):
    return a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]


def _chunks(lengths):
    """Expand variable-length runs in bounded batches of (run,offset)."""
    ends = lengths.cumsum(dtype=np.int64)
    if not len(ends):
        return
    total = int(ends[-1])
    for start in range(0, total, _BATCH):
        flat = np.arange(start, min(start + _BATCH, total), dtype=np.int64)
        i = np.searchsorted(ends, flat, side="right")
        yield i, flat - (ends[i] - lengths[i])


def _visits(p):
    """Yield triangle indices and all contained integer (u,v), edges included."""
    u, v = p[:, :, 0], p[:, :, 1]
    swap = np.ptp(u, axis=1) < np.ptp(v, axis=1)
    x = np.where(swap[:, None], v, u)
    y = np.where(swap[:, None], u, v)
    order = np.argsort(y, axis=1, kind="stable")
    x = np.take_along_axis(x, order, axis=1)
    y = np.take_along_axis(y, order, axis=1)
    for i, offset in _chunks(y[:, 2] - y[:, 0] + 1):
        x0, x1, x2 = x[i].T
        y0, y1, y2 = y[i].T
        row = y0 + offset
        # Intersect the scanline with the full-height edge and one other
        # edge. At a flat cap choose two nonhorizontal edges, including both
        # cap endpoints. All denominators are strictly positive.
        first = (row < y1) | (y1 == y2)
        xa, xb = np.where(first, x0, x1), np.where(first, x1, x2)
        ya, yb = np.where(first, y0, y1), np.where(first, y1, y2)
        d, e = y2 - y0, yb - ya
        a = x0 * (y2 - row) + x2 * (row - y0)
        b = xa * (yb - row) + xb * (row - ya)
        left = np.minimum((a + d - 1) // d, (b + e - 1) // e)
        right = np.maximum(a // d, b // e)
        for j, dx in _chunks(right - left + 1):
            face = i[j]
            col = left[j] + dx
            line = row[j]
            yield (
                face,
                np.column_stack((np.where(swap[face], line, col), np.where(swap[face], col, line))),
            )


def _check_edit(t):
    a, b = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    scale = np.maximum(np.abs(a).max(axis=1), np.abs(b).max(axis=1))
    if not np.isfinite(scale).all() or (scale <= 0).any():
        raise ValueError("invalid edited triangle scale")
    det = _cross(a / scale[:, None], b / scale[:, None])
    if not (det > 64 * _EPS).all():
        raise ValueError("folded, degenerate or ill-conditioned edited triangle")


def _accumulate(need, width, p, t, low, high):
    edge1, edge2 = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
    det = _cross(edge1, edge2)
    if (det <= 0).any():
        raise ValueError("original triangles must have positive UV determinant")
    _check_edit(t)
    for i, q in _visits(p):
        site = q[:, 1] * width + q[:, 0]
        live = need[site]
        if not live.all():
            i, q, site = i[live], q[live], site[live]
        delta = q - p[i, 0]
        w1, w2 = _cross(delta, edge2[i]), _cross(edge1[i], delta)
        w0 = det[i] - w1 - w2
        if ((w0 < 0) | (w1 < 0) | (w2 < 0)).any():
            raise ArithmeticError("scanline left the closed triangle")
        # Form unnormalized numerators first so integral affine edits can
        # reproduce exact integers, including points on clipped tile edges.
        xy = (w0[:, None] * t[i, 0] + w1[:, None] * t[i, 1] + w2[:, None] * t[i, 2]) / det[i, None]
        if not np.isfinite(xy).all():
            raise ValueError("unrepresentable interpolated texture coordinates")
        np.minimum.at(low, site, xy)
        np.maximum.at(high, site, xy)


def lift(needed, uv, faces, vt):
    """Return float64 H×W×2, NaN outside a boolean vertex mask.

    Supply integer (column,row) UVs, positive zero-based triangles, and
    one finite edited metric pair per UV. Every needed point must be
    covered. All incident values must agree in each component within
    1e-9 metric units plus 32 eps times the larger absolute endpoint.
    Edits must retain positive UV orientation. Reject triangles whose
    edited determinant divided by their squared edge-coordinate scale
    is at most 64 eps. Unused UV rows cannot repair missing coverage.
    """
    if any(np.ma.isMaskedArray(a) for a in (needed, uv, faces, vt)):
        raise ValueError("use explicit arrays and a boolean needed mask")
    mask, uv, f, t = map(np.asarray, (needed, uv, faces, vt))
    if mask.dtype != bool or mask.ndim != 2:
        raise ValueError("expected boolean [height,width] needed")
    if uv.ndim != 2 or uv.shape[1] != 2 or uv.dtype.kind not in "iu":
        raise ValueError("expected integer UV[N,2]")
    if f.ndim != 2 or f.shape[1] != 3 or f.dtype.kind not in "iu":
        raise ValueError("expected integer faces[M,3]")
    if t.shape != uv.shape or t.dtype.kind not in "fiu" or t.itemsize > 8:
        raise ValueError("expected numeric edited pairs matching UV")
    h, w = mask.shape
    if (
        (uv < 0).any()
        or (uv[:, 0] >= w).any()
        or (uv[:, 1] >= h).any()
        or (f < 0).any()
        or (f >= len(uv)).any()
    ):
        raise ValueError("triangle index or UV outside the lattice")
    uv, f, t = (
        uv.astype(np.int64, copy=False),
        f.astype(np.int64, copy=False),
        t.astype(np.float64, copy=False),
    )
    if not np.isfinite(t).all() or not mask[uv[:, 1], uv[:, 0]].all():
        raise ValueError("mesh vertices need finite edits at requested sites")
    need = mask.ravel()
    low = np.full((need.size, 2), np.inf)
    high = np.full_like(low, -np.inf)
    with np.errstate(under="ignore", over="ignore", invalid="ignore"):
        for i in range(0, len(f), _FACES):
            faces_i = f[i : i + _FACES]
            _accumulate(need, w, uv[faces_i], t[faces_i], low, high)
        # Check all supplied pairs, including unused duplicate pinches.
        # Establish face coverage first so orphan vertices cannot fill gaps.
        for i in range(0, len(uv), _BATCH):
            q = uv[i : i + _BATCH]
            sites = q[:, 1] * w + q[:, 0]
            if not np.isfinite(low[sites]).all():
                raise ValueError("uncovered required lattice vertex")
            np.minimum.at(low, sites, t[i : i + _BATCH])
            np.maximum.at(high, sites, t[i : i + _BATCH])
        for i in range(0, need.size, _BATCH):
            a, b = low[i : i + _BATCH], high[i : i + _BATCH]
            live = need[i : i + _BATCH]
            if not np.isfinite(a[live]).all():
                raise ValueError("uncovered required lattice vertex")
            lo, hi = a[live], b[live]
            delta = hi - lo
            if (delta > 1e-9 + 32 * _EPS * np.maximum(np.abs(lo), np.abs(hi))).any():
                raise ValueError("inconsistent incident texture edits")
            a[live] = lo + 0.5 * delta
            a[~live] = np.nan
    return low.reshape(h, w, 2)
