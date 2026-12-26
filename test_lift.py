"""Synthetic-only checks for the closed-triangle edit lift."""

from itertools import combinations
import unittest
from unittest.mock import patch
import numpy as np
from adaptive import triangles
import lift as module
from lift import lift


def referenced(m):
    q = m[:-1, :-1] & m[1:, :-1] & m[:-1, 1:] & m[1:, 1:]
    out = np.zeros_like(m)
    for y in (0, 1):
        for x in (0, 1):
            out[y : y + len(q), x : x + q.shape[1]] |= q
    return out


def shear(points):
    u, v = points[..., 0], points[..., 1]
    bend = v % 128
    return np.stack((20 * u + 4 * np.minimum(bend, 128 - bend), 20 * v), axis=-1).astype(float)


def cross(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


class Lift(unittest.TestCase):
    def test_exact_lattice_triangle_coverage(self):
        # All non-collinear triples of a 7-by-5 lattice. Independently
        # intersect the three closed half-planes at all 35 integer sites.
        grid = np.array([(x, y) for y in range(5) for x in range(7)], np.int64)
        p = grid[np.asarray(list(combinations(range(len(grid)), 3)))]
        det = cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
        p[det < 0] = p[det < 0, ::-1]
        p = p[det != 0]
        inside = np.ones((len(p), len(grid)), bool)
        for j in range(3):
            a, b = p[:, j, None], p[:, (j + 1) % 3, None]
            inside &= cross(b - a, grid[None] - a) >= 0
        counts = np.zeros_like(inside, dtype=np.int32)
        for i, q in module._visits(p):
            self.assertTrue(((q >= 0) & (q < [7, 5])).all())
            np.add.at(counts, (i, q[:, 0] + 7 * q[:, 1]), 1)
        np.testing.assert_array_equal(counts, inside)

    def test_long_thin_and_batch_limits(self):
        p = np.array(
            [
                [[0, 0], [100001, 1], [100000, 1]],
                [[0, 0], [100000, 0], [0, 1]],
                [[0, 0], [1, 0], [0, 100000]],
            ]
        )
        count = np.zeros(3, np.int64)
        for i, points in module._visits(p):
            self.assertLessEqual(len(points), module._BATCH)
            count += np.bincount(i, minlength=3)
        self.assertEqual(count.tolist(), [3, 100002, 100002])

    def test_affine_and_controlled_shear(self):
        m = np.ones((145, 147), bool)
        m[7:140, 37:42] = False
        m[:78, 85] = False
        m[15:26, 122:131] = False
        m[100:121, 103:111] = False
        m[-4:, :6] = False
        m[-2, 2] = True  # isolated valid point has no complete cell
        needed = referenced(m)
        uv, f = triangles(m, 8)
        lattice = np.indices(m.shape)[::-1].transpose(1, 2, 0)
        for fn in [shear, lambda p: p @ np.array([[1.125, -0.25], [0.375, 2.25]]) + [-91.0, 4.0]]:
            result = lift(needed, uv, f, fn(uv))
            self.assertEqual(result.shape, m.shape + (2,))
            self.assertEqual(result.dtype, np.float64)
            np.testing.assert_array_equal(result[needed], fn(lattice)[needed])
            self.assertTrue(np.isnan(result[~needed]).all())
            self.assertTrue(np.isnan(result[-2, 2]).all())

    def test_piecewise_linear_metric_never_bilinear(self):
        m = np.ones((5, 5), bool)
        uv, f = triangles(m, 4)
        vt = (uv * [2.0, 3.0]).copy()
        vt[-1, 0] += 2.0
        y, x = np.indices(m.shape)
        expected = np.stack((2 * x + np.maximum(x + y - 4, 0) / 2, 3 * y), axis=2)
        with patch.object(module, "_FACES", 1), patch.object(module, "_BATCH", 3):
            np.testing.assert_array_equal(lift(m, uv, f, vt), expected)
        # Same vertices, both diagonals. Endpoints match, but interior
        # interpolation conflicts on the crossing. A vertex lookup misses it.
        double = np.vstack((f, [[0, 1, 3], [0, 3, 2]]))
        with patch.object(module, "_FACES", 1):
            with self.assertRaisesRegex(ValueError, "inconsistent"):
                lift(m, uv, double, vt)

    def test_pinch_and_tolerance(self):
        m = np.array([[1, 1, 0], [1, 1, 1], [0, 1, 1]], bool)
        uv, f = triangles(m, 8)
        pinch = np.flatnonzero((uv == [1, 1]).all(axis=1))
        self.assertEqual(len(pinch), 2)
        vt = uv.astype(float)
        vt[pinch[-1], 0] += 1e-10
        self.assertTrue(np.isfinite(lift(m, uv, f, vt)[m]).all())
        vt[pinch[-1], 0] += 1e-7
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            lift(m, uv, f, vt)

    def test_orphan_pair_cannot_overwrite_or_extend(self):
        m = np.ones((6, 5), bool)
        uv, f = triangles(m, 8)
        extra = np.vstack((uv, uv[0]))
        edit = extra.astype(float)
        edit[-1, 0] += 2.0
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            lift(m, extra, f, edit)
        # The corner UVs exist but provide no triangular coverage.
        with self.assertRaisesRegex(ValueError, "uncovered"):
            lift(m, extra, f[:0], extra)

    def test_uncovered_and_empty(self):
        m = np.ones((6, 5), bool)
        uv, f = triangles(m, 8)
        with self.assertRaisesRegex(ValueError, "uncovered"):
            lift(m, uv, f[:1], uv)
        with self.assertRaisesRegex(ValueError, "uncovered"):
            lift(m, uv, f[:0], uv)
        empty = np.zeros((3, 4), bool)
        uv, f = triangles(empty, 8)
        self.assertTrue(np.isnan(lift(empty, uv, f, uv)).all())

    def test_orientation_and_numeric_scale(self):
        m = np.ones((2, 2), bool)
        uv, f = triangles(m, 1)
        for bad in (f[:, ::-1], np.array([[0, 0, 1]])):
            with self.assertRaisesRegex(ValueError, "positive"):
                lift(m, uv, bad, uv)
        for bad in [uv * [1, -1], uv * [1, 0], uv * [1, 1e-17]]:
            with self.assertRaisesRegex(ValueError, "edited"):
                lift(m, uv, f, bad)
        tiny = lift(m, uv, f, uv * 1e-200)
        np.testing.assert_array_equal(tiny.reshape(-1, 2), uv * 1e-200)

    def test_bad_inputs(self):
        m = np.ones((3, 4), bool)
        uv, f = triangles(m, 4)
        for u, g, t in [
            (uv.astype(float), f, uv),
            (uv, f.astype(bool), uv),
            (uv, f - 10, uv),
            (uv, f + 10, uv),
            (uv + 1, f, uv),
            (uv, f, np.full_like(uv, np.inf, dtype=float)),
            (uv, f, uv[:2]),
        ]:
            with self.assertRaises(ValueError):
                lift(m, u, g, t)
        m[0, 0] = False
        with self.assertRaises(ValueError):
            lift(m, uv, f, uv)


if __name__ == "__main__":
    unittest.main()
