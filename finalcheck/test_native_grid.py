"""Generated-only coverage, indexing and float32 checks against a direct scalar scan."""

import math
import unittest
from unittest.mock import patch

import numpy as np

if __package__:
    from . import native_grid
else:
    import native_grid


def slow(xyz, vt, faces):
    p = np.asarray(xyz, np.float32)
    used = np.unique(faces)
    uv = np.asarray(vt, np.float32)
    low = uv[used].min(axis=0)
    ext = uv[used].max(axis=0) - low
    w, h = [max(2, 1 + math.ceil(float(a)) // 4) for a in ext]

    def snap(i, axis):
        n = (w, h)[axis]
        scaled = (float(uv[i, axis]) - float(low[axis])) / max(1e-12, float(ext[axis])) * (n - 1) * 256
        return math.floor(scaled) + int(scaled % 1 >= 0.5)

    points = np.full((h, w, 3), -1, np.float32)
    owner = np.full((h, w), -1, np.int32)
    count = np.zeros((h, w), np.int32)

    def orient(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    for fid, order in enumerate(faces):
        ids = list(order)
        grid = [(snap(i, 0), snap(i, 1)) for i in ids]
        area = orient(*grid)
        if not area:
            continue
        if area < 0:
            area = -area
            grid[1], grid[2] = grid[2], grid[1]
            ids[1], ids[2] = ids[2], ids[1]
        for y, x in np.ndindex(h, w):
            weights = []
            for i in (1, 2, 0):
                a, b = grid[i], grid[(i + 1) % 3]
                z = orient(a, b, (256 * x, 256 * y))
                # Include if inside after symbolic perturbation (x+eps,y-eps^2).
                if (z, a[1] - b[1], a[0] - b[0]) <= (0, 0, 0):
                    break
                weights.append(np.float32(z * (1.0 / area)))
            if len(weights) != 3:
                continue
            count[y, x] += 1
            if owner[y, x] >= 0:
                continue
            value = np.array([sum32([p[j, r] * wt for j, wt in zip(ids, weights)]) for r in range(3)])
            if np.isfinite(value).all() and not (value == -1).any() and value[2] > 0:
                owner[y, x] = fid
                points[y, x] = value
    return points, owner, count


def sum32(terms):
    return np.float32(np.float32(terms[0] + terms[1]) + terms[2])


class NativeGrid(unittest.TestCase):
    def compare(self, p, u, f):
        xyz, owner, claims = slow(p, u, f)
        got, ids, report = native_grid.raster(p, u, f, owner.shape)
        self.assertEqual(got.dtype, np.float32)
        self.assertEqual(ids.dtype, np.int32)
        np.testing.assert_array_equal(ids, owner)
        np.testing.assert_array_equal(got.view("u4"), xyz.view("u4"))
        self.assertEqual(report["sample_claims"], claims.sum())
        self.assertEqual(report["ambiguous_samples"], (claims > 1).sum())
        self.assertEqual(report["max_claims"], claims.max())
        return got, ids, report

    def test_bounds_and_diagonal(self):
        uv = np.array([[50, 8], [66, 8], [50, 24], [66, 24], [1e5, 1e5]], "f4")
        p = np.column_stack((uv, np.ones(len(uv))))
        faces = [[2, 0, 1], [2, 1, 3]]
        a, b, r = self.compare(p, uv, faces)
        self.assertEqual(r["origin_uv"], [50.0, 8.0])
        self.assertEqual(r["metric_step"], [4.0, 4.0])
        self.assertEqual(r["shape_yx"], [5, 5])
        self.assertEqual([(b == i).sum() for i in (-1, 0, 1)], [9, 6, 10])
        self.assertTrue(np.all(b[0] == -1) and np.all(b[:, -1] == -1))
        with self.assertRaises(ValueError):
            native_grid.raster(p, uv, faces, (6, 5))

    def test_shapes_half_snap_and_overlap(self):
        uv = np.array(
            [[0, 0], [16.1, 0], [0, 16], [0, 16], [16.1, 0], [0, 0], [0, 0], [0, 0.0078125], [0, 0.0001]]
        )
        p = np.column_stack((uv, np.arange(len(uv)) + 20))
        _, _, r = self.compare(p, uv, [[0, 1, 2], [3, 4, 5], [6, 1, 7], [6, 1, 8]])
        self.assertEqual(r["degenerate_faces"], 1)
        self.assertEqual(r["flipped_faces"], 1)
        self.assertGreater(r["ambiguous_samples"], 0)

    def test_split_batches(self):
        rng = np.random.default_rng(2777)
        with patch.object(native_grid, "_BATCH", 11):
            for _ in range(30):
                u = rng.uniform(-10, 29, (22, 2)).astype("f4")
                p = (rng.random((22, 3)) * 30000).astype("f4")
                f = rng.integers(0, 22, (15, 3))
                self.compare(p, u, f)

    def test_invalid_first_candidate(self):
        u = np.array([[10, 3], [47, 3], [10, 24]] * 2)
        p = np.ones((6, 3), "f4")
        p[:3, 2] = 0
        _, ids, r = self.compare(p, u, [[0, 1, 2], [3, 4, 5]])
        self.assertGreater(r["invalid_claims"], 0)
        self.assertTrue((ids == 1).any() and not (ids == 0).any())

    def test_degenerate_only(self):
        self.compare(np.ones((3, 3)), np.array([[2, 2], [4, 4], [8, 8]]), [[0, 1, 2]])


if __name__ == "__main__":
    unittest.main()
