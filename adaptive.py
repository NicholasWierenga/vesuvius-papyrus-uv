"""Adaptive positive-UV triangulation of complete cells on a vertex grid.

All geometry is indexed by original integer lattice positions. The guarantee
concerns the UV domain. Coarse triangles need not reproduce the finest XYZ
geometry between their vertices. Use step=1 for the finest tessellation.
"""

import numpy as np


def _integer(value):
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, (int, np.integer)):
        raise ValueError("expected an integer")
    return int(value)


def _rectangles(cells, step):
    """Partition complete cells into rectangles bounded by the stride tiles."""
    h, w = cells.shape
    if step == 1:
        y, x = np.nonzero(cells)
        return x, y, x + 1, y + 1
    ys, xs = np.arange(0, h, step), np.arange(0, w, step)

    def reduce(op):
        return op.reduceat(op.reduceat(cells, ys, axis=0), xs, axis=1)

    full = reduce(np.logical_and)
    row, col = np.nonzero(full)
    x, y = xs[col], ys[row]
    plain = x, y, np.minimum(x + step, w), np.minimum(y + step, h)
    mixed = reduce(np.logical_or) & ~full
    if not mixed.any():
        return plain

    # Merge identical horizontal runs on consecutive rows in each partial tile.
    parts = []
    for i, j in zip(*np.nonzero(mixed)):
        x0, y0 = int(xs[j]), int(ys[i])
        block = cells[y0 : y0 + step, x0 : x0 + step]
        padded = np.zeros((len(block), block.shape[1] + 2), bool)
        padded[:, 1:-1] = block
        r, c = np.nonzero(padded[:, :-1] != padded[:, 1:])
        last = {}
        for v, l, u in zip(r[::2].tolist(), c[::2].tolist(), c[1::2].tolist()):
            row = v + y0
            old = last.get((l, u))
            if old is not None and old[3] == row:
                old[3] += 1
            else:
                rect = [x0 + l, row, x0 + u, row + 1]
                parts.append(rect)
                last[l, u] = rect
    return tuple(np.concatenate((a, b)) for a, b in zip(plain, np.asarray(parts, np.int64).T))


def _half(first, second, extra):
    """Split A->B->C on both outer legs, retaining the base CA."""
    pivot = first[-2]
    for i in range(len(first) - 2):
        extra.append((first[i], first[i + 1], second[-1]))
    for i in range(1, len(second) - 1):
        extra.append((pivot, second[i], second[i + 1]))
    return pivot, second[0], second[1]


def _stitch(ids, uv, step):
    # Vertex IDs are sorted along rows. 'order' and 'rank' index the same
    # corners along columns, so every intervening point splits both owners.
    faces = np.empty((2 * len(ids), 3), np.int64)
    faces[::2] = ids[:, :3]
    faces[1::2] = ids[:, (0, 2, 3)]
    if step == 1:
        return faces
    bl, tl, tr, br = ids.T
    order = np.argsort(uv[:, 0], kind="stable")
    rank = np.empty_like(order)
    rank[order] = np.arange(len(order))
    extra = []
    for i in np.flatnonzero((rank[bl] - rank[tl] > 1) | (tr - tl > 1)):
        left = order[rank[tl[i]] : rank[bl[i]] + 1][::-1]
        top = range(tl[i], tr[i] + 1)
        faces[2 * i] = _half(left, top, extra)
    for i in np.flatnonzero((rank[br] - rank[tr] > 1) | (br - bl > 1)):
        right = order[rank[tr[i]] : rank[br[i]] + 1]
        bottom = range(br[i], bl[i] - 1, -1)
        faces[2 * i + 1] = _half(right, bottom, extra)
    if extra:
        faces = np.concatenate((faces, np.asarray(extra, np.int64)))
    return faces


def _separate(cells, uv, faces):
    """Split local point-only contacts into upper and lower vertex fans."""
    u, v = uv.T
    h, w = cells.shape
    i = np.flatnonzero((u > 0) & (u < w) & (v > 0) & (v < h))
    x, y = u[i], v[i]
    nw, ne = cells[y - 1, x - 1], cells[y - 1, x]
    sw, se = cells[y, x - 1], cells[y, x]
    touching = i[(nw == se) & (ne == sw) & (nw != ne)]
    if not len(touching):
        return uv
    dup = np.full(len(uv), -1, np.int64)
    dup[touching] = np.arange(len(uv), len(uv) + len(touching))
    r, c = np.nonzero(dup[faces] >= 0)
    lower = v[faces[r]].max(axis=1) > v[faces[r, c]]
    r, c = r[lower], c[lower]
    faces[r, c] = dup[faces[r, c]]
    return np.concatenate((uv, uv[touching]))


def triangles(mask, step, *, origin=(0, 0)):
    """Return int64 (uv[N,2], faces[M,3]) over exactly the complete unit cells.

    mask[v,u] marks a usable vertex. Tiles start at local (0,0). A positive
    step limits their span in each axis. origin=(u0,v0) shifts the returned
    coordinates. Faces are zero-based with positive signed UV determinant.
    Do not weld coincident UVs if disconnected corner fans must stay apart.
    """
    if np.ma.isMaskedArray(mask):
        raise ValueError("supply explicit boolean vertex validity")
    m = np.asarray(mask)
    step = _integer(step)
    if m.ndim != 2 or m.dtype != bool or step < 1:
        raise ValueError("expected boolean [height,width] and positive integer step")
    try:
        u0, v0 = map(_integer, origin)
    except (TypeError, ValueError) as exc:
        raise ValueError("expected integer origin (u,v)") from exc
    height, width = m.shape
    for start, size in ((u0, width), (v0, height)):
        if start < -(2**63) or start + max(size - 1, 0) >= 2**63:
            raise ValueError("translated lattice must fit int64")
    cells = m[:-1, :-1] & m[:-1, 1:] & m[1:, :-1] & m[1:, 1:]
    if not cells.any():
        return np.empty((0, 2), np.int64), np.empty((0, 3), np.int64)
    step = min(step, max(height, width) - 1)
    l, t, r, b = _rectangles(cells, step)
    # Each rectangle contributes (BL,TL,TR,BR). Sorted unique positions
    # give shared indices and all potential split points on every edge.
    corners = np.column_stack((b * width + l, t * width + l, t * width + r, b * width + r))
    keys, inverse = np.unique(corners.ravel(), return_inverse=True)
    uv = np.column_stack((keys % width, keys // width)).astype(np.int64, copy=False)
    faces = _stitch(inverse.reshape(-1, 4), uv, step)
    uv = _separate(cells, uv, faces)
    uv += (u0, v0)
    return uv, faces
