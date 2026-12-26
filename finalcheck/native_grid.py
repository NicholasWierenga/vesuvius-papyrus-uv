"""NumPy replay of Villa 54e1f07's metric OBJ raster, unit stretch, downsample 4.

Inputs are paired vertex and texture indices, with OBJ numeric fields already
converted to float32. SurfaceMeshing.cpp:180-193,204-282,474-554 defines
the reference. This implementation solves the integer edge tests per scanline.
"""

from operator import index
import numpy as np

_Q = 256
_BATCH = 131072


def _expand(first, count):
    """Yield (interval index, coordinate), in order and bounded batches."""
    end = np.cumsum(count, dtype=np.int64)
    if not len(end):
        return
    for begin in range(0, int(end[-1]), _BATCH):
        k = np.arange(begin, min(begin + _BATCH, int(end[-1])), dtype=np.int64)
        i = np.searchsorted(end, k, side="right")
        yield i, first[i] + (k + count[i] - end[i])


def _area(t):
    d = t[:, 1:] - t[:, :1]
    return d[:, 0, 0] * d[:, 1, 1] - d[:, 0, 1] * d[:, 1, 0]


def _spans(t, width, height):
    """For each integer scanline, solve all three signed edge inequalities."""
    fy = np.maximum(0, (t[:, :, 1].min(axis=1) + _Q - 1) // _Q)
    ly = np.minimum(height - 1, t[:, :, 1].max(axis=1) // _Q)
    lengths = np.maximum(ly - fy + 1, 0)
    if lengths.sum(dtype=np.int64) > 32_000_000:
        raise ValueError("face scanline work exceeds 32M visits")
    for face, y in _expand(fy, lengths):
        left = np.zeros(len(y), np.int64)
        right = np.full(len(y), width - 1, np.int64)
        for j in range(3):
            ax, ay = t[face, j].T
            bx, by = t[face, (j + 1) % 3].T
            dx, dy = bx - ax, by - ay
            closed = (dy < 0) | ((dy == 0) & (dx < 0))
            # Inside iff c - 256*dy*x >= 0, using one integer unit for strictness.
            c = dx * (y * _Q - ay) + dy * ax - (~closed)
            i = dy < 0
            left[i] = np.maximum(left[i], -(c[i] // (-_Q * dy[i])))
            i = dy > 0
            right[i] = np.minimum(right[i], c[i] // (_Q * dy[i]))
            right[(dy == 0) & (c < 0)] = -1
        for row, x in _expand(left, np.maximum(right - left + 1, 0)):
            yield face[row], y[row], x


def raster(xyz, vt, faces, shape_yx):
    """Return float32 XYZ, int32 original face owners and a JSON-safe report.

    The minimum used texture coordinate is output index (0,0). Unknown sites
    have all coordinates and owner set to -1. Multiple candidate faces are
    counted even if their positions agree. Earliest valid face wins.
    """
    p, uv = np.asarray(xyz, dtype=np.float32), np.asarray(vt, dtype=np.float32)
    f = np.asarray(faces)
    if (
        p.ndim != 2
        or p.shape[1] != 3
        or uv.shape != (len(p), 2)
        or f.ndim != 2
        or f.shape[1] != 3
        or f.dtype.kind not in "iu"
        or not 0 < len(f) < 2**31
        or f.min() < 0
        or f.max() >= len(p)
    ):
        raise ValueError("expected paired XYZ and VT, and nonempty zero-based triangles")
    f = f.astype(np.int64, copy=True)
    used = np.unique(f)
    if not np.isfinite(p[used]).all() or not np.isfinite(uv[used]).all():
        raise ValueError("referenced position or texture is nonfinite")
    low, high = uv[used].min(axis=0), uv[used].max(axis=0)
    span = high - low
    if not np.isfinite(span).all() or np.any(span >= 1_000_000):
        raise ValueError("metric extent outside validated range")
    dims = np.maximum(2, 1 + np.ceil(span).astype(np.int64) // 4)
    width, height = map(int, dims)
    if shape_yx is not None and tuple(map(index, shape_yx)) != (height, width):
        raise ValueError(f"shape_yx differs from metric downsample 4: {(height, width)}")
    if height * width > 64_000_000:
        raise ValueError("raster exceeds the 64M-site replay envelope")
    step = span.astype(np.float64) / (dims - 1)
    grid = (uv[used].astype(np.float64) - low) / np.maximum(span.astype(np.float64), 1e-12) * (dims - 1)
    scaled = grid * _Q
    below = np.floor(scaled)
    fixed = np.zeros((len(p), 2), np.int64)
    fixed[used] = (below + (scaled - below >= 0.5)).astype(np.int64)
    raw_area = _area(uv[f].astype(np.float64))
    area = _area(fixed[f])
    flip = area < 0
    f[flip, 1:] = f[flip, 1:][:, ::-1]
    keep = np.flatnonzero(area)
    t = fixed[f[keep]]
    inv = 1.0 / np.abs(area[keep]).astype(np.float64)
    pos = np.full((height * width, 3), -1, np.float32)
    owner = np.full(height * width, len(f), np.int32)
    hits = np.zeros(height * width, np.int32)
    invalid = 0
    for loc, y, x in _spans(t, width, height):
        face = keep[loc]
        pixel = y * width + x
        np.add.at(hits, pixel, 1)
        for j in range(3):
            ax, ay = t[loc, (j + 1) % 3].T
            bx, by = t[loc, (j + 2) % 3].T
            num = (bx - ax) * (y * _Q - ay) - (by - ay) * (x * _Q - ax)
            weight = (num * inv[loc]).astype(np.float32)
            term = weight[:, None] * p[f[face, j]]
            if j == 0:
                point = term
            else:
                point += term
        valid = np.isfinite(point).all(axis=1) & (point != -1.0).all(axis=1) & (point[:, 2] > 0)
        invalid += int((~valid).sum())
        np.minimum.at(owner, pixel[valid], face[valid].astype(np.int32))
        take = valid & (owner[pixel] == face)
        pos[pixel[take]] = point[take]
    owner[owner == len(f)] = -1
    count = int((owner >= 0).sum())
    report = dict(
        shape_yx=[height, width],
        downsample=4,
        origin_uv=low.tolist(),
        min_uv=low.tolist(),
        max_uv=high.tolist(),
        metric_step=step.tolist(),
        referenced_vertices=len(used),
        faces=len(f),
        raw_flipped_faces=int((raw_area < 0).sum()),
        raw_degenerate_faces=int((raw_area == 0).sum()),
        flipped_faces=int(flip.sum()),
        degenerate_faces=int((area == 0).sum()),
        valid_samples=count,
        unowned_samples=owner.size - count,
        ambiguous_samples=int((hits > 1).sum()),
        sample_claims=int(hits.sum()),
        invalid_claims=invalid,
        max_claims=int(hits.max()),
    )
    return pos.reshape(height, width, 3), owner.reshape(height, width), report
