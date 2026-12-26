"""Strict orientation and positive-area overlap gate for edited 2-D triangles.

Validate each actual triangulation separately, including any lifted chart.
Signs are for the supplied binary coordinates, without an epsilon clearance.
An exhausted work budget raises ValueError and never produces a pass.
"""

from __future__ import annotations

import numpy as np

MAX_FACES = 250_000
MAX_VERTICES = 1_000_000
MAX_FRONTIER = 1_000_000
MAX_BOX_TESTS = 20_000_000
MAX_PAIRS = 4_000_000
MAX_EXACT = 250_000
_BATCH = 16_384
_EPS = np.finfo(np.float64).eps
_TINY = np.finfo(np.float64).tiny


def _filtered(a, b, c):
    """Broadcast determinants with a conservative direct-product error bound."""
    d, e = b - a, c - a
    l = d[..., 0] * e[..., 1]
    r = d[..., 1] * e[..., 0]
    det = l - r
    # Ambiguous cancellation, subnormals and overflow go to exact arithmetic.
    bound = (8 * _EPS) * (np.abs(l) + np.abs(r)) + 32 * _TINY
    zero = (((d[..., 0] == 0) | (e[..., 1] == 0)) & ((d[..., 1] == 0) | (e[..., 0] == 0))) | (
        b == c
    ).all(axis=-1)
    return det, (np.abs(det) > bound) & np.isfinite(det), zero


def _integer_points(points):
    """Express a few float64 points on their common exact dyadic grid."""
    ratios = [float(x).as_integer_ratio() for p in points for x in p]
    scale = max(d for _, d in ratios)
    xy = [n * (scale // d) for n, d in ratios]
    return list(zip(xy[::2], xy[1::2])), scale


def _exact(a, b, c, stats):
    stats["exact_predicates"] += 1
    if stats["exact_predicates"] > MAX_EXACT:
        raise ValueError("exact orientation work limit exceeded")
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _orientation(tris, stats):
    det, reliable, zero = _filtered(tris[:, 0], tris[:, 1], tris[:, 2])
    bad = np.flatnonzero(zero | (reliable & (det <= 0)))
    if len(bad):
        raise ValueError(f"nonpositive UV determinant at face {bad[0]}")
    for i in np.flatnonzero(~reliable):
        (a, b, c), scale = _integer_points(tris[i])
        value = _exact(a, b, c, stats)
        if value <= 0:
            raise ValueError(f"nonpositive UV determinant at face {i}")
        try:
            det[i] = value / (scale * scale)
        except OverflowError:
            det[i] = np.inf
    low, high = float(det.min()), float(det.max())
    stats["min_determinant"] = low if 0 < low < np.inf else None
    stats["max_determinant"] = high if 0 < high < np.inf else None


def _exact_overlap(a, b, stats):
    pts, _ = _integer_points((*a, *b))
    for p, q in ((pts[:3], pts[3:]), (pts[3:], pts[:3])):
        for i in range(3):
            if all(_exact(p[i - 1], p[i], x, stats) <= 0 for x in q):
                return False
    return True


def _check_pairs(tris, left, right, stats):
    """Interior overlap iff none of the six supporting lines separates."""
    stats["bbox_pairs"] += len(left)
    if stats["bbox_pairs"] > MAX_PAIRS:
        raise ValueError("triangle-pair work limit exceeded")
    todo = np.arange(len(left))
    uncertain = np.zeros(len(left), bool)
    for first, second in ((left, right), (right, left)):
        for j in range(3):
            f = first[todo]
            det, reliable, zero = _filtered(tris[f, j - 1, None], tris[f, j, None], tris[second[todo]])
            # A point on the edge contributes no positive area. A positive
            # vertex proves this particular axis cannot separate the pair.
            separates = (zero | (reliable & (det < 0))).all(axis=1)
            uncertain[todo] |= ~(reliable & (det > 0)).any(axis=1)
            todo = todo[~separates]
            if not len(todo):
                return
    for i in todo:
        a, b = left[i], right[i]
        if not uncertain[i] or _exact_overlap(tris[a], tris[b], stats):
            raise ValueError(f"positive-area overlap between faces {int(a)} and {int(b)}")


def _spread(bits):
    """Place sixteen bits in even lanes for spatial sorting only."""
    x = bits.astype(np.uint32)
    for shift, mask in ((8, 0x00FF00FF), (4, 0x0F0F0F0F), (2, 0x33333333), (1, 0x55555555)):
        x = (x | (x << shift)) & mask
    return x


def _levels(tris):
    lo, hi = tris.min(axis=1), tris.max(axis=1)
    scale = np.maximum(np.abs(lo).max(axis=0), np.abs(hi).max(axis=0))
    center = lo / scale + hi / scale
    center -= center.min(axis=0)
    span = center.max(axis=0)
    bins = center / np.where(span > 0, span, 1) * 65535
    morton = _spread(bins[:, 0]) | (_spread(bins[:, 1]) << 1)
    order = np.argsort(morton, kind="stable").astype(np.int32)
    n = len(order)
    size = 1 << (n - 1).bit_length()
    # Negative upper endpoints let all four components reduce by minimum.
    row = np.full((4, size), np.inf)
    row[:2, :n], row[2:, :n] = lo[order].T, -hi[order].T
    levels = [row]
    while row.shape[1] > 1:
        row = np.minimum(row[:, ::2], row[:, 1::2])
        levels.append(row)
    return order, levels


def _walk(tris, stats):
    """Breadth-first box self-intersection. Each unordered pair appears once."""
    order, levels = _levels(tris)
    a = b = np.zeros(1, dtype=np.int32)
    for row in reversed(levels[:-1]):
        leaf = row is levels[0]
        next_a, next_b, count = [], [], 0
        stats["box_tests"] += 4 * len(a)
        if stats["box_tests"] > MAX_BOX_TESTS:
            raise ValueError("bounding-box work limit exceeded")
        x, y, neg_x, neg_y = row
        for start in range(0, len(a), _BATCH):
            u, v = a[start : start + _BATCH] * 2, b[start : start + _BATCH] * 2
            for da, db in ((0, 0), (0, 1), (1, 0), (1, 1)):
                i, j = u + da, v + db
                # Boxes sharing only an extremal coordinate cannot overlap
                # in positive area. Sorting never changes these exact bounds.
                take = (
                    (i < j if leaf else i <= j)
                    & (x[i] < -neg_x[j])
                    & (x[j] < -neg_x[i])
                    & (y[i] < -neg_y[j])
                    & (y[j] < -neg_y[i])
                )
                if not take.any():
                    continue
                if leaf:
                    _check_pairs(tris, order[i[take]], order[j[take]], stats)
                else:
                    count += np.count_nonzero(take)
                    if count > MAX_FRONTIER:
                        raise ValueError("bounding-box frontier limit exceeded")
                    next_a.append(i[take])
                    next_b.append(j[take])
        if not next_a:
            return
        a, b = np.concatenate(next_a), np.concatenate(next_b)


def validate(vt, faces):
    """Return JSON-friendly diagnostics or raise ValueError if not certified.

    vt[V,2] are real finite texture coordinates. faces[F,3] index vertices
    from zero and must all have strictly positive determinant. Pass the exact
    coordinates and triangle order that each consumer will use.
    """
    if np.ma.isMaskedArray(vt) or np.ma.isMaskedArray(faces):
        raise ValueError("masked mesh inputs are unsupported")
    coords, f = np.asarray(vt), np.asarray(faces)
    if (
        coords.ndim != 2
        or coords.shape[1] != 2
        or not 3 <= len(coords) <= MAX_VERTICES
        or coords.dtype.kind not in "iuf"
        or coords.itemsize > 8
        or f.ndim != 2
        or f.shape[1] != 3
        or f.dtype.kind not in "iu"
        or not 1 <= len(f) <= MAX_FACES
        or f.min() < 0
        or f.max() >= len(coords)
    ):
        raise ValueError("invalid or oversized texture-coordinate / triangle arrays")
    if coords.dtype.kind in "iu" and (int(coords.min()) < -(2**53) or int(coords.max()) > 2**53):
        raise ValueError("integer texture coordinates outside exact float64 range")
    coords = coords.astype(np.float64, copy=False)
    if not np.isfinite(coords).all():
        raise ValueError("nonfinite texture coordinates")
    stats = dict(vertices=len(coords), faces=len(f), exact_predicates=0, bbox_pairs=0, box_tests=0)
    tris = coords[f]
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        _orientation(tris, stats)
        _walk(tris, stats)
    return stats
