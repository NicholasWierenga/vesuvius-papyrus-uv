"""Continuous discrepancy between an edited coarse map and a native fine map.

The common-refinement vertices are found by integer arithmetic. The edits
and differences at those vertices are evaluated in binary64. No rasterizer,
vertex welding, nearest-neighbor search or finite sampling grid is used.
"""

from __future__ import annotations

import numpy as np

if __package__:
    from .oracle import audit
else:
    from oracle import audit


def _spans(length):
    """Expand ragged nonnegative lengths in bounded batches."""
    stop = length.cumsum(dtype=np.int64)
    if not len(stop):
        return
    for begin in range(0, int(stop[-1]), 65536):
        index = np.arange(begin, min(int(stop[-1]), begin + 65536), dtype=np.int64)
        slot = np.searchsorted(stop, index, side="right")
        yield slot, index + length[slot] - stop[slot]


def _indices(uv, columns):
    return uv[..., 1] * columns + uv[..., 0]


def _lattice(shape, tri, coarse, ids):
    """Evaluate the original edited map at all supported integer fine nodes."""
    h, w = shape
    result = np.full((h * w, 2), np.nan)
    result[ids] = coarse
    if not np.array_equal(result[ids], coarse):
        raise ValueError("ambiguous edits at identical original UV coordinates")
    for begin in range(0, len(tri), 32768):
        f = tri[begin : begin + 32768].astype(np.int64)
        a, b, c = np.moveaxis(f, 1, 0)
        ax, ay = (b - a).T
        bx, by = (c - a).T
        det = ax * by - ay * bx
        # A lattice triangle with absolute determinant one contains only
        # its three vertex lattice sites. They were assigned above.
        take = abs(det) > 1
        if not take.any():
            continue
        f, det = f[take], det[take]
        ax, ay, bx, by = (v[take] for v in (ax, ay, bx, by))
        low, high = f[..., 1].min(1), f[..., 1].max(1)
        for row_id, offset in _spans(high - low + 1):
            y = low[row_id] + offset
            lo, hi = np.zeros_like(y), np.full_like(y, w - 1)
            for j in range(3):
                # Each oriented edge imposes dy*x <= dx*(y-y0)+dy*x0.
                v = f[row_id, j]
                dx, dy = ((f[row_id, (j + 1) % 3] - v) * np.sign(det[row_id])[:, None]).T
                rhs = dx * (y - v[:, 1]) + dy * v[:, 0]
                right = dy > 0
                left = dy < 0
                hi[right] = np.minimum(hi[right], rhs[right] // dy[right])
                lo[left] = np.maximum(lo[left], -((-rhs[left]) // dy[left]))
            for r, k in _spans(np.maximum(hi - lo + 1, 0)):
                x, z = lo[r] + k, y[r]
                i = row_id[r]
                du = x - f[i, 0, 0]
                dv = z - f[i, 0, 1]
                wb = du * by[i] - dv * bx[i]
                wc = dv * ax[i] - du * ay[i]
                weights = np.column_stack((det[i] - wb - wc, wb, wc)) / det[i, None]
                values = result[_indices(f[i], w)]
                fitted = np.einsum("ni,nij->nj", weights, values)
                idx = z * w + x
                known = np.isfinite(result[idx, 0])
                if not np.allclose(result[idx[known]], fitted[known], rtol=2e-14, atol=1e-12):
                    raise ValueError("inconsistent edit on a coarse seam")
                idx, fitted = idx[~known], fitted[~known]
                result[idx] = fitted
                if not np.allclose(result[idx], fitted, rtol=2e-14, atol=1e-12):
                    raise ValueError("ambiguous interpolation at a shared lattice site")
    return result


def _segments(tri, shape):
    """Deduplicate primitive edges by their unordered fine-node endpoints."""
    h, w = shape
    n = h * w
    groups = []
    for begin in range(0, len(tri), 65536):
        part = tri[begin : begin + 65536].astype(np.int64)
        for side in range(3):
            p = part[:, side]
            dx, dy = (part[:, (side + 1) % 3] - p).T
            # Vertical, horizontal and anti-diagonal coarse edges coincide
            # with fine edges. Their only refinement vertices are lattice nodes.
            keep = (dx != 0) & (dy != 0) & (dx + dy != 0)
            if not keep.any():
                continue
            dx, dy = dx[keep], dy[keep]
            steps = np.gcd(dx, dy)
            start = _indices(p[keep], w)
            advance = (dy // steps) * w + dx // steps
            for i, offset in _spans(steps):
                a = start[i] + offset * advance[i]
                b = a + advance[i]
                key = np.minimum(a, b) * n + np.maximum(a, b)
                groups.append(np.unique(key))
    if not groups:
        return np.empty(0, np.int64)
    return np.unique(np.concatenate(groups))


def _peak(diff):
    return float(np.hypot(diff[:, 0], diff[:, 1]).max(initial=0))


def _round(field):
    with np.errstate(over="ignore"):
        rounded = field.astype(np.float32)
    if not np.isfinite(rounded).all():
        raise ValueError("VT cannot be represented by finite binary32 values")
    return rounded.astype(np.float64)


def _crossings(keys, shape, ideal, field):
    """Each primitive segment meets each integer line family strictly inside
    it at a nonlattice point. Different families cannot share such a point.
    """
    h, w = shape
    n = h * w
    counts = [0, 0, 0]
    actual = rounded = unrounded = 0.0
    for begin in range(0, len(keys), 65536):
        a, b = divmod(keys[begin : begin + 65536], n)
        y, x = divmod(a, w)
        yy, xx = divmod(b, w)
        dx, dy = xx - x, yy - y
        for family, den in enumerate((abs(dx), abs(dy), abs(dx + dy))):
            for i, offset in _spans(den - 1):
                counts[family] += len(i)
                k = offset + 1
                d = den[i]
                # Integer quotients locate the exact containing fine edge.
                u, fx = divmod(x[i] * d + dx[i] * k, d)
                v, fy = divmod(y[i] * d + dy[i] * k, d)
                idx = v * w + u
                if family == 0:  # vertical grid edge
                    first, last, f = idx, idx + w, fy
                elif family == 1:  # horizontal grid edge
                    first, last, f = idx, idx + 1, fx
                else:  # BL to TR, from southwest toward northeast
                    first, last, f = idx + w, idx + 1, fx
                if (f <= 0).any() or (f >= d).any():
                    raise ArithmeticError("nonprimitive coarse subsegment")
                t = (k / d)[:, None]
                ref = (1 - t) * ideal[a[i]] + t * ideal[b[i]]
                alpha = (f / d)[:, None]

                def discrepancy(left, right):
                    delta = (1 - alpha) * left + alpha * right - ref
                    if not np.isfinite(delta).all():
                        raise ValueError("missing VT or nonfinite edit discrepancy")
                    return _peak(delta)

                actual = max(actual, discrepancy(field[first], field[last]))
                rounded = max(rounded, discrepancy(_round(field[first]), _round(field[last])))
                unrounded = max(unrounded, discrepancy(ideal[first], ideal[last]))
    return counts, actual, rounded, unrounded


def error(field, uv, faces, vt, complete):
    """Maximum Euclidean VT discrepancy over a common, exactly covered domain.

    field is [H+1,W+1,2] on the native fine lattice and complete is its H×W
    boolean quad mask. uv holds original integer lattice [column,row] positions,
    faces holds zero-based vertex triples, and vt holds edited coarse coordinates
    in the same output units as field. Neither VT array is normalized here.
    """
    if any(np.ma.isMaskedArray(a) for a in (field, uv, faces, vt, complete)):
        raise ValueError("explicit boolean support required")
    field, uv, faces, vt, mask = map(np.asarray, (field, uv, faces, vt, complete))
    if mask.ndim != 2 or mask.dtype != np.bool_:
        raise ValueError("expected boolean quad support")
    h, w = (s + 1 for s in mask.shape)
    if (
        uv.ndim != 2
        or uv.shape[1] != 2
        or uv.dtype.kind not in "iu"
        or faces.ndim != 2
        or faces.shape[1] != 3
        or faces.dtype.kind not in "iu"
        or vt.shape != uv.shape
        or vt.dtype.kind not in "fiu"
        or field.shape != (h, w, 2)
        or field.dtype.kind not in "fiu"
    ):
        raise ValueError("unexpected lattice, face or texture coordinate shape or dtype")
    if (
        h * w > 2**31
        or max(h, w) > 2**29
        or (uv < 0).any()
        or (uv >= [w, h]).any()
        or (faces < 0).any()
        or (faces >= len(uv)).any()
    ):
        raise ValueError("out-of-range original lattice or indices")
    used = np.zeros(len(uv), bool)
    used[faces] = True
    if not np.isfinite(vt[used]).all():
        raise ValueError("missing coarse edit")
    tri = uv.astype(np.int32, copy=False)[faces]
    support = audit(mask, tri)
    if (
        not support["exact_in_domain_support"]
        or support["overlap_cells"]
        or support["outside_faces"]
        or support["degenerate_faces"]
    ):
        raise ValueError("need exact nonoverlapping coverage and nondegenerate faces")
    live = np.zeros((h, w), bool)
    for y in (0, 1):
        for x in (0, 1):
            live[y : y + h - 1, x : x + w - 1] |= mask
    if not live.any():
        raise ValueError("empty domain has no maximum")
    field = field.astype(np.float64, copy=False).reshape(-1, 2)
    ids = _indices(uv[used].astype(np.int64), w)
    ideal = _lattice((h, w), tri, vt[used].astype(np.float64), ids)
    live = live.ravel()
    # Unused fine nodes may be unavailable. No required endpoint may be.
    node = rounded_node = 0.0
    for start in range(0, len(live), 131072):
        sl = slice(start, start + 131072)
        actual, reference = field[sl][live[sl]], ideal[sl][live[sl]]
        if not np.isfinite(actual).all() or not np.isfinite(reference).all():
            raise ValueError("missing or nonfinite required fine VT")
        node = max(node, _peak(actual - reference))
        rounded_node = max(rounded_node, _peak(_round(actual) - reference))
    counts, bound, rounded, unrounded = _crossings(_segments(tri, (h, w)), (h, w), ideal, field)
    nodes = int(live.sum())
    return dict(
        max_error=max(node, bound),
        max_node_error=node,
        max_crossing_error=bound,
        max_rounded_error=max(rounded, rounded_node),
        max_ideal_error=unrounded,
        lattice_points=nodes,
        crossing_points=sum(counts),
        evaluated_points=nodes + sum(counts),
        vertical_crossings=counts[0],
        horizontal_crossings=counts[1],
        anti_diagonal_crossings=counts[2],
    )
