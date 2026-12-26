"""Projected OBJ support against original finest-grid quad cells.

Pure NumPy plus exact Python rational arithmetic. Triangle vertices must be
integer (u,v) lattice coordinates, not scaled or normalized texture values.
The unit of area is a source UV cell, not square millimeters.
"""

from __future__ import annotations

from collections import defaultdict
from fractions import Fraction as F
from functools import lru_cache
from math import gcd

import numpy as np


def _add_intervals(delta, start, stop, col, sign):
    if not delta.shape[1]:
        return
    use = (stop > start) & (col < delta.shape[1])
    x = np.maximum(col[use], 0)
    np.add.at(delta, (start[use], x), sign[use])
    np.add.at(delta, (stop[use], x), -sign[use])


def _diagonal(delta, planes, step, x, y, end, sign):
    """Add signed runs to one of two diagonal difference planes."""
    h, w = delta.shape[0] - 1, delta.shape[1]
    lo, hi = np.maximum(y, 0), np.minimum(end, h)
    zeros = np.zeros_like(x)
    if step == 1:
        # In row r the crossed column is r - offset.
        offset = y - x
        _add_intervals(delta, lo, np.minimum(hi, offset), zeros, sign)
        first, last = np.maximum(lo, offset), np.minimum(hi, offset + w)
        a, b = first - offset, last - offset
    else:
        # In row r the crossed column is offset-1-r.
        offset = x + y
        _add_intervals(delta, np.maximum(lo, offset), hi, zeros, sign)
        first, last = np.maximum(lo, offset - w), np.minimum(hi, offset)
        a, b = offset - 1 - first, offset - 1 - last
    use = first < last
    if not use.any():
        return
    if step not in planes:
        planes[step] = np.zeros((h, w), np.int32)
    plane = planes[step]
    np.add.at(plane, (first[use], a[use]), sign[use])
    use &= (last < h) & (b >= 0) & (b < w)
    np.add.at(plane, (last[use], b[use]), -sign[use])


def _cancel(boundary, x, y, u, v, sign):
    """Coalesce arbitrary oblique edges, including across batch boundaries."""
    if not len(x):
        return
    order = np.lexsort((u, v, x, y))
    coords = np.column_stack((x[order], y[order], u[order], v[order]))
    start = np.r_[0, np.flatnonzero((coords[1:] != coords[:-1]).any(1)) + 1]
    sums = np.add.reduceat(sign[order], start)
    keep = sums != 0
    for key, s in zip(coords[start[keep]].tolist(), sums[keep].tolist()):
        edge = tuple(key)
        total = boundary.get(edge, 0) + s
        if total:
            boundary[edge] = total
        else:
            boundary.pop(edge, None)


def _collect(triangles, delta, planes):
    h, w = delta.shape[0] - 1, delta.shape[1]
    boundary = {}
    twice = degenerate = reversed_faces = outside_faces = 0
    for begin in range(0, len(triangles), 65536):
        block = triangles[begin : begin + 65536]
        # The bound keeps all coordinate differences and determinant products
        # representable in signed int64. Outlying inputs are never rounded.
        if int(block.min()) < -(1 << 29) or int(block.max()) > (1 << 29):
            raise ValueError("lattice coordinate beyond exact integer range")
        t = np.asarray(block, dtype=np.int64)
        a, b = (t[:, k] - t[:, 0] for k in (1, 2))
        det = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
        sign = np.sign(det)
        degenerate += int((det == 0).sum())
        reversed_faces += int((det < 0).sum())
        areas = np.abs(det)
        twice += int(areas.sum()) if int(areas.max()) * len(areas) < 2**63 else sum(map(int, areas))
        outside_faces += int((((t < 0) | (t > [w, h])).any((1, 2)) & (det != 0)).sum())
        edges = t.reshape(-1, 2)
        other = t[:, [1, 2, 0]].reshape(-1, 2)
        dy = other[:, 1] - edges[:, 1]
        side = -np.sign(dy) * np.repeat(sign, 3)
        # Orient each segment from lower row to higher row. Crossing an edge
        # left-to-right changes the coverage multiplicity by side (+1 or -1).
        use = side != 0
        left, right = edges[use], other[use]
        swap = dy[use] < 0
        x, y = np.where(swap[:, None], right, left).T
        u, v = np.where(swap[:, None], left, right).T
        s = side[use].astype(np.int32)
        dx, dy = u - x, v - y
        vertical = dx == 0
        _add_intervals(
            delta, np.maximum(0, y[vertical]), np.minimum(h, v[vertical]), x[vertical], s[vertical]
        )
        for step in (1, -1):
            diag = dx == step * dy
            if diag.any():
                _diagonal(delta, planes, step, x[diag], y[diag], v[diag], s[diag])
        other = (~vertical) & (abs(dx) != dy)
        _cancel(boundary, x[other], y[other], u[other], v[other], s[other])
    return (
        boundary,
        dict(
            faces=len(triangles),
            outside_faces=outside_faces,
            degenerate_faces=degenerate,
            reversed_faces=reversed_faces,
        ),
        F(twice, 2),
    )


def _crossed(delta, boundary):
    """Use an infinitesimal reference at (u+epsilon, v+epsilon²).

    Each oblique line crossing a cell is x=(a+b*t)/den in cell coordinates,
    t the fractional row. No point sampling or epsilon enters the arithmetic.
    """
    h, w = delta.shape[0] - 1, delta.shape[1]
    mixed = defaultdict(dict)
    for (x, y, u, v), side in boundary.items():
        dx, dy = u - x, v - y
        factor = gcd(dx, dy)
        dx //= factor
        dy //= factor
        for row in range(max(0, y), min(h, v)):
            top = x * dy + (row - y) * dx
            c = max(0, -(-top // dy))
            if c < w:
                delta[row, c] += side
                delta[row + 1, c] -= side
            left = max(0, min(top, top + dx) // dy)
            end = min(w, -(-max(top, top + dx) // dy))
            for col in range(left, end):
                lines = mixed[row * w + col]
                key = (top - col * dy, dx, dy)
                lines[key] = lines.get(key, 0) + side
    return mixed


@lru_cache(maxsize=4096)
def _fractions(reference, lines):
    """Return exact covered, multiply covered, multiplicity area and peak.

    Partition a unit cell at all changes in horizontal intercept ordering.
    Between events strip widths are affine, so midpoint quadrature is exact.
    """
    initial = reference - sum(s for a, b, d, s in lines if a <= 0)
    events = {F(0), F(1)}
    for i, (a, b, d, s) in enumerate(lines):
        for numerator in (-a, d - a):
            event = F(numerator, b)
            if 0 < event < 1:
                events.add(event)
        for e, f, g, _ in lines[:i]:
            divisor = b * g - f * d
            if divisor:
                event = F(e * d - a * g, divisor)
                if 0 < event < 1:
                    events.add(event)
    cuts = sorted(events)
    union = overlap = mass = F(0)
    peak = 0
    for low, high in zip(cuts, cuts[1:]):
        mid = (low + high) / 2
        hits = defaultdict(int)
        for a, b, d, s in lines:
            hits[(a + b * mid) / d] += s
        count = initial
        left = F(0)
        hits[F(1)] += 0
        for x, s in sorted(hits.items()):
            if x > 1:
                break
            if x > left:
                if count < 0:
                    raise ArithmeticError("negative interior winding")
                area = (x - left) * (high - low)
                if count:
                    union += area
                    mass += area * count
                if count > 1:
                    overlap += area
                peak = max(peak, count)
                left = x
            count += s
    return union, overlap, mass, peak


def _sweep(delta, boundary, planes):
    mixed = _crossed(delta, boundary)
    base = delta[:-1]
    np.cumsum(base, axis=0, dtype=np.int32, out=base)
    for step, diag in planes.items():
        if not diag.any():
            continue
        for r in range(1, len(diag)):
            if step > 0:
                diag[r, 1:] += diag[r - 1, :-1]
            else:
                diag[r, :-1] += diag[r - 1, 1:]
        if step > 0:
            base += diag
        else:
            base[:, 1:] += diag[:, :-1]
    np.cumsum(base, axis=1, dtype=np.int32, out=base)
    return base, mixed


def _fraction_totals(terms):
    """Combine like denominators before adding the exact rational areas."""
    return sum((F(n, d) for d, n in terms.items()), F(0))


def _summarize(mask, base, planes, mixed, witnesses):
    h, w = mask.shape
    hist = np.zeros((2, 5), np.int64)
    partial = np.zeros(2, np.int64)
    full = np.zeros(2, np.int64)
    totals = [defaultdict(int) for _ in range(4)]
    found = {}
    peak = overlap_cells = mass4 = overlap4 = 0
    p = planes.get(1)
    m = planes.get(-1)

    def example(kind, idx, covered, multiple):
        old = found.get(kind)
        y, x = divmod(int(idx), w)
        if old is None or (y, x) < (old["v"], old["u"]):
            found[kind] = dict(
                u=x, v=y, covered=str(covered), multiple=str(multiple), source=bool(mask[y, x])
            )

    special = np.zeros(mask.shape, bool) if witnesses and mixed else None
    for idx, segments in mixed.items():
        y, x = divmod(idx, w)
        if p is not None and p[y, x]:
            segments[0, 1, 1] = int(p[y, x])
            p[y, x] = 0
        if m is not None and m[y, x]:
            segments[1, -1, 1] = int(m[y, x])
            m[y, x] = 0
        lines = tuple(sorted((a, b, d, s) for (a, b, d), s in segments.items() if s))
        area, multiple, mass, maximum = _fractions(int(base[y, x]), lines)
        valid = int(mask[y, x])
        for group, value in ((valid, area), (2, multiple), (3, mass)):
            totals[group][value.denominator] += value.numerator
        peak = max(peak, maximum)
        overlap_cells += int(multiple > 0)
        if area == 1:
            full[valid] += 1
        elif area:
            partial[valid] += 1
        if witnesses:
            special[y, x] = True
            if valid and area < 1:
                example("removed", idx, area, multiple)
            if not valid and area:
                example("added", idx, area, multiple)
            if 0 < area < 1:
                example("fractional", idx, area, multiple)
            if multiple:
                example("overlap", idx, area, multiple)
        base[y, x] = 0

    # The only remaining interior boundaries have slopes +1 and -1.
    # Their two diagonals cut a cell into four equal-area sectors. Winding
    # in each is a signed sum of the reference and the two jump counts.
    chunk = max(1, 131072 // max(1, w))
    for y in range(0, h, chunk):
        sl = slice(y, y + chunk)
        b = base[sl]
        pos = 0 if p is None else p[sl]
        neg = 0 if m is None else m[sl]
        q = np.zeros_like(b, np.uint8)
        multiple = np.zeros_like(q)
        for sector in (b, b - pos, b + neg, b - pos + neg):
            if (sector < 0).any():
                raise ArithmeticError("negative sector winding")
            q += sector > 0
            multiple += sector > 1
            peak = max(peak, int(sector.max(initial=0)))
            mass4 += int(sector.sum(dtype=np.int64))
        valid = mask[sl]
        hist += np.bincount((q + 5 * valid).ravel(), minlength=10).reshape(2, 5)
        overlap_cells += int(np.count_nonzero(multiple))
        overlap4 += int(multiple.sum(dtype=np.int64))
        if witnesses:
            erased = valid & (q < 4)
            if special is not None:
                erased &= ~special[sl]
            candidates = dict(
                added=(~valid) & (q > 0),
                removed=erased,
                fractional=(q > 0) & (q < 4),
                overlap=multiple > 0,
            )
            for kind, matching in candidates.items():
                if matching.any():
                    item = int(matching.argmax())
                    example(kind, y * w + item, F(int(q.flat[item]), 4), F(int(multiple.flat[item]), 4))

    partial += hist[:, 1:4].sum(axis=1)
    full += hist[:, 4]
    for i in (0, 1):
        totals[i][4] += sum(j * int(hist[i, j]) for j in range(1, 5))
    totals[2][4] += overlap4
    totals[3][4] += mass4
    return (
        tuple(_fraction_totals(group) for group in totals),
        partial,
        full,
        peak,
        overlap_cells,
        found,
    )


def audit(complete, triangles_uv, *, witnesses=False):
    """Measure projected support and multiplicity over original finest-grid cells.

    complete[v,u] refers to [u,u+1] by [v,v+1]. triangles_uv is integer
    (N,3,2) with final order (u,v). Winding is normalized per face. Collinear
    triangles have zero area. Projections outside the mask rectangle are
    reported separately as multiplicity-weighted area and excluded from the
    in-domain union. Optional witness coordinates are not emitted by default.
    """
    if np.ma.isMaskedArray(complete) or np.ma.isMaskedArray(triangles_uv):
        raise ValueError("masked arrays are ambiguous")
    mask, t = np.asarray(complete), np.asarray(triangles_uv)
    if mask.dtype != np.bool_ or mask.ndim != 2:
        raise ValueError("complete must be a boolean quad mask")
    if t.ndim != 3 or t.shape[1:] != (3, 2) or t.dtype.kind not in "iu":
        raise ValueError("expected integer lattice triangles of shape (N,3,2)")
    if len(t) >= 2**28:
        raise ValueError("too many faces for winding accumulators")
    h, w = mask.shape
    delta = np.zeros((h + 1, w), np.int32)
    planes = {}
    boundary, stats, total = _collect(t, delta, planes)
    base, mixed = _sweep(delta, boundary, planes)
    values, partial, full, peak, overlaps, found = _summarize(mask, base, planes, mixed, witnesses)
    added, kept, multiple, mass = values
    source = int(mask.sum())
    invalid = mask.size - source
    union = added + kept
    removed = F(source) - kept
    excess = mass - union
    outside = total - mass
    if not (
        0 <= kept <= source
        and 0 <= added <= invalid
        and 0 <= multiple <= excess
        and outside >= 0
        and (outside > 0) == bool(stats["outside_faces"])
    ):
        raise ArithmeticError("inconsistent exact area accounting")
    added_cells = int(full[0] + partial[0])
    removed_cells = source - int(full[1])
    stats.update(
        source_cells=source,
        invalid_cells=invalid,
        input_area=float(total),
        projected_area=float(union),
        retained_area=float(kept),
        added_area=float(added),
        removed_area=float(removed),
        outside_area=float(outside),
        overlap_area=float(multiple),
        excess_area=float(excess),
        max_multiplicity=peak,
        overlap_cells=overlaps,
        added_cells=added_cells,
        removed_cells=removed_cells,
        full_invalid_cells=int(full[0]),
        empty_valid_cells=removed_cells - int(partial[1]),
        partial_invalid_cells=int(partial[0]),
        partial_valid_cells=int(partial[1]),
        fractional_cells=int(partial.sum()),
        added_fraction=float(added / union) if union else None,
        removed_fraction=float(removed / source) if source else None,
        added_per_source=float(added / source) if source else None,
        added_over_invalid=float(added / invalid) if invalid else None,
        exact_in_domain_support=not added_cells and not removed_cells,
    )
    if witnesses:
        stats["witnesses"] = found
    return stats
