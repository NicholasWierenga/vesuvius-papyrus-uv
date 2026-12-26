"""Detect open raster cells cut by the boundary of a checked snapped UV chart.

Inputs must already have passed the no-positive-area-overlap test. This
checks boundary intersections, not sample ownership or global topology.
"""

import numpy as np

_UNIT = 256
_BATCH = 65536
_MAX_SPANS = 64_000_000


def _indexed(p, f):
    # Cancel indexed interior edges before comparing chart coordinates.
    n = len(p)
    edges = np.empty((3, len(f)), np.int64)
    for j in range(3):
        a, b = f[:, j], f[:, (j + 1) % 3]
        edges[j] = np.minimum(a, b) * n + np.maximum(a, b)
    _, ix, count = np.unique(edges.ravel(), return_index=True, return_counts=True)
    if (count > 2).any():
        raise ValueError("more than two triangles incident to an edge")
    side, tri = np.divmod(ix[count == 1], len(f))
    return p[f[tri, side]], p[f[tri, (side + 1) % 3]]


def _boundary(p, f):
    a, b = _indexed(p, f)
    # Segments on a pixel grid line never visit an open unit square.
    keep = ~((a == b) & (a % _UNIT == 0)).any(axis=1)
    a, b = a[keep], b[keep]
    # Distinct index edges can abut even over only part of a segment.
    # A primitive direction and exact intercept identify their common
    # line. Sorted endpoint pairs give odd incidence on that line.
    d = b - a
    d //= np.gcd(d[:, 0], d[:, 1])[:, None]
    d[(d[:, 0] < 0) | ((d[:, 0] == 0) & (d[:, 1] < 0))] *= -1
    intercept = a[:, 0] * d[:, 1] - a[:, 1] * d[:, 0]
    points = np.concatenate((a, b))
    order = np.lexsort(
        (points[:, 1], points[:, 0], np.tile(intercept, 2), np.tile(d[:, 1], 2), np.tile(d[:, 0], 2))
    )
    a, b = points[order[::2]], points[order[1::2]]
    keep = (a != b).any(axis=1)
    return a[keep], b[keep]


def _mark(out, a, b, budget):
    """Scan each segment on its longer axis. At most two rows per column."""
    if not len(a):
        return budget
    h, w = out.shape
    flip = a[:, 0] > b[:, 0]
    a[flip], b[flip] = b[flip], a[flip]
    first = np.maximum(0, a[:, 0] // _UNIT)
    stop = np.minimum(w, (b[:, 0] - 1) // _UNIT + 1)
    lengths = np.maximum(stop - first, 0)
    end = lengths.cumsum(dtype=np.int64)
    total = int(end[-1])
    if total > budget:
        raise ValueError("boundary scan work limit exceeded")
    for begin in range(0, total, _BATCH):
        ordinal = np.arange(begin, min(begin + _BATCH, total), dtype=np.int64)
        i = np.searchsorted(end, ordinal, side="right")
        col = first[i] + ordinal - (end[i] - lengths[i])
        x, y = a[i].T
        u, v = b[i].T
        left = np.maximum(x, col * _UNIT)
        right = np.minimum(u, (col + 1) * _UNIT)
        # Exact rational endpoint heights, in units of 1/(256*(u-x))
        # pixels. Subtract one integer numerator unit for a strict upper
        # bound. Endpoint-only contact then contributes no neighboring row.
        l = y * (u - left) + v * (left - x)
        r = y * (u - right) + v * (right - x)
        den = (u - x) * _UNIT
        low = np.minimum(l, r) // den
        high = (np.maximum(l, r) - 1) // den
        take = (low <= high) & (low >= 0) & (low < h)
        out[low[take], col[take]] = True
        take = (low < high) & (high >= 0) & (high < h)
        out[high[take], col[take]] = True
    return budget - total


def gaps(snapped, faces, complete):
    """Return a bool mask shaped like complete, indexed by cell [row,column].

    snapped[N,2] is integer (x,y) in 1/256 pixel units, faces[M,3] is
    zero-based, complete[H-1,W-1] indicates four supported raster samples.
    True means that an exposed edge intersects the OPEN square, including
    holes entirely within it. Pure cell-edge and corner contacts are ignored.
    """
    p, f, c = _checked(snapped, faces, complete)
    out = np.zeros(c.shape, bool)
    if not len(f) or not c.any():
        return out
    a, b = _boundary(p, f)
    steep = np.abs(a[:, 0] - b[:, 0]) < np.abs(a[:, 1] - b[:, 1])
    budget = _mark(out, a[~steep], b[~steep], _MAX_SPANS)
    _mark(out.T, a[steep, ::-1], b[steep, ::-1], budget)
    out &= c
    return out


def _checked(snapped, faces, complete):
    p, f, c = map(np.asarray, (snapped, faces, complete))
    if (
        p.ndim != 2
        or p.shape[1] != 2
        or p.dtype.kind not in "iu"
        or f.ndim != 2
        or f.shape[1] != 3
        or f.dtype.kind not in "iu"
        or c.ndim != 2
        or c.dtype != bool
    ):
        raise ValueError("expected integer snapped pairs and triangles, boolean complete cells")
    # Protect signed int64 products for both line keys and intersections.
    if (
        len(p) > 2**31
        or (p < -(2**29)).any()
        or (p > 2**29).any()
        or (f < 0).any()
        or (f >= len(p)).any()
    ):
        raise ValueError("invalid index or snapped coordinate outside integer envelope")
    p, f = p.astype(np.int64, copy=False), f.astype(np.int64, copy=False)
    a, b, d = p[f[:, 0]], p[f[:, 1]], p[f[:, 2]]
    b, d = b - a, d - a
    if (b[:, 0] * d[:, 1] == b[:, 1] * d[:, 0]).any():
        raise ValueError("degenerate snapped triangle")
    return p, f, c


def uncovered_centers(snapped, faces, complete):
    """Detect complete cells with zero winding at their centers.

    Assumes consistently positive nonoverlapping faces. Combine with gaps()
    to include all cells whose centers lie on an exposed edge. Vertex
    crossings use a lower-inclusive, upper-exclusive half-open convention.
    """
    p, f, c = _checked(snapped, faces, complete)
    if not len(f) or not c.any():
        return c.copy()
    h, w = c.shape
    a, b = _indexed(p, f)
    flip = b[:, 1] < a[:, 1]
    sign = np.where(flip, 1, -1).astype(np.int32)
    a[flip], b[flip] = b[flip], a[flip]
    # Rows y=256*r+128 in [a_y,b_y). Horizontal edges make no events.
    first = np.maximum(0, (a[:, 1] + 127) // 256)
    stop = np.minimum(h, (b[:, 1] + 127) // 256)
    lengths = np.maximum(stop - first, 0)
    end = lengths.cumsum(dtype=np.int64)
    total = int(end[-1]) if len(end) else 0
    if total > _MAX_SPANS:
        raise ValueError("center winding work limit exceeded")
    winding = np.zeros(c.shape, np.int32)
    for start in range(0, total, _BATCH):
        ordinal = np.arange(start, min(start + _BATCH, total), dtype=np.int64)
        i = np.searchsorted(end, ordinal, side="right")
        row = first[i] + ordinal - (end[i] - lengths[i])
        x, y = a[i].T
        u, v = b[i].T
        center = row * 256 + 128
        num = x * (v - center) + u * (center - y)
        # First column whose center is at or right of num/(v-y).
        col = np.maximum(0, (num + 128 * (v - y) - 1) // (256 * (v - y)))
        take = col < w
        np.add.at(winding, (row[take], col[take]), sign[i[take]])
    np.cumsum(winding, axis=1, dtype=np.int32, out=winding)
    return (winding == 0) & c
