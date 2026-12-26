"""Fixed horizontal UV warp in source cells. See the accompanying README for the test scope."""
import numpy as np


def transform(uv, bounds, inverse=False):
    """Return a new float64 array shaped (..., 2), with (u, v) in that order.

    bounds = (a, c, b, d) defines an open rectangle. Its border and exterior
    remain fixed. Use the same bounds for the forward and inverse calls.
    """
    src, box = np.asarray(uv), np.asarray(bounds)
    if src.shape[-1:] != (2,) or src.dtype.kind not in "iuf":
        raise ValueError("expected a real (..., 2) UV array")
    if box.shape != (4,) or box.dtype.kind not in "iuf":
        raise ValueError("expected four real bounds (a, c, b, d)")
    if not isinstance(inverse, (bool, np.bool_)):
        raise TypeError("inverse must be boolean")
    a, c, b, d = map(float, box)
    w, height = b - a, d - c
    if not (0 < w < np.inf and 0 < height < np.inf):
        raise ValueError("expected finite bounds with a < b and c < d")
    result = np.array(src, dtype=np.float64, order="C", copy=True)
    if not np.isfinite(result).all():
        raise ValueError("expected finite UV coordinates")
    u, v = result.reshape(-1, 2).T
    inside = (a < u) & (u < b) & (c < v) & (v < d)
    if not inside.any():
        return result
    y = v[inside] - c
    theta = np.pi * (u[inside] - a) / w
    h = (min(0.20, 0.45 * np.pi / w) * np.sin(np.pi * y / height)**2
         * np.sin(2 * np.pi * y / 23))
    if inverse:
        h = -h
    s = np.sin(theta)
    u[inside] += w / np.pi * np.arctan2(h * s**2, 1 - h * s * np.cos(theta))
    return result


def edit_metric(vt, bounds):
    """Edit N pairs of metric texture coordinates on this specific 20:1 grid.

    bounds are in source cells. Use the same box across all meshes in one case.
    The returned array contains binary32 texture pairs. Leave XYZ and faces alone.
    """
    vt = np.asarray(vt)
    if vt.ndim != 2 or vt.shape[1] != 2 or vt.dtype.kind not in "iuf":
        raise ValueError("expected numeric metric UV pairs")
    with np.errstate(over="raise", invalid="raise"):
        original = vt.astype(np.float32).astype(np.float64)
        return (20 * transform(original / 20, bounds)).astype(np.float32)


if __name__ == "__main__":
    # A generated rectangle. The center-column slice isolates sampling in v.
    box = (0, 0, 96, 72)
    v, u = np.indices((73, 97))
    points = np.stack((u, v), axis=-1)
    warped = transform(points, box)
    restored = transform(warped, box, inverse=True)
    np.testing.assert_allclose(restored, points, atol=1e-12, rtol=0)
    edge = (u == 0) | (v == 0) | (u == 96) | (v == 72)
    np.testing.assert_array_equal(warped[edge], points[edge])
    np.testing.assert_array_equal(warped[..., 1], points[..., 1])
    if np.any(np.diff(warped[..., 0], axis=1) <= 0):
        raise AssertionError("row order changed")
    edited = edit_metric(points[:, 48, :] * 20, box)[:, 0] / 20.0
    interpolated = np.interp(v[:, 48], v[::8, 48], edited[::8])
    error = np.max(np.abs(interpolated - edited))
    print(f"Generated center column, largest stride-8 deviation {error:.6f} source cells")
