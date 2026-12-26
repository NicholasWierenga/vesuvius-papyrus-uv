"""No OBJ, image or service needed. Check the edited sheet gate on synthetic UV."""

import json
import unittest
from unittest.mock import patch

import numpy as np

import edit_check as ec


def grid(n, m=None):
    m = n if m is None else m
    y, x = np.indices((n + 1, m + 1), dtype=np.int32)
    vt = np.column_stack((x.ravel(), y.ravel())).astype(np.float64)
    i = (y[:-1, :-1] * (m + 1) + x[:-1, :-1]).ravel()
    f = np.empty((len(i) * 2, 3), np.int32)
    f[::2] = np.column_stack((i, i + 1, i + m + 2))
    f[1::2] = np.column_stack((i, i + m + 2, i + m + 1))
    return vt, f


def two(a, b):
    return ec.validate(np.vstack((a, b)), np.arange(6).reshape(2, 3))


def exact_projected_overlap(a, b):
    # Independent integer oracle using open extents on each edge normal.
    for poly in (a, b):
        for j in range(3):
            x, y = poly[j]
            u, v = poly[j - 1]
            pa = [xx * (y - v) - yy * (x - u) for xx, yy in a]
            pb = [xx * (y - v) - yy * (x - u) for xx, yy in b]
            if max(pa) <= min(pb) or max(pb) <= min(pa):
                return False
    return True


class Checks(unittest.TestCase):
    def test_retriangulation(self):
        uv = np.array([[0.0, 0.0], [1.0, 0.0], [0.2, 0.2], [0.0, 1.0]])
        self.assertEqual(ec.validate(uv, [[0, 1, 2], [0, 2, 3]])["min_determinant"], 0.2)
        with self.assertRaisesRegex(ValueError, "nonpositive"):
            ec.validate(uv, [[0, 1, 3], [1, 2, 3]])

    def test_contacts_and_overlap(self):
        a = [[0, 0], [1, 0], [0, 1]]
        self.assertEqual(two(a, [[0.5, 0.5], [1, 0.5], [0.5, 1]])["bbox_pairs"], 1)
        two(a, [[0.25, 0.75], [0.75, 0.25], [0.8, 0.8]])
        two(a, [[1, 0], [2, 0], [1, 1]])
        for b in (a, [[0.1, 0.1], [0.3, 0.1], [0.2, 0.4]], [[-0.5, 0.4], [1.1, 0.3], [0.9, 0.6]]):
            with self.assertRaisesRegex(ValueError, "positive-area"):
                two(a, b)

    def test_one_ulp(self):
        a = [[0, 0], [1, 0], [0, 1]]
        for b in [1.0, np.nextafter(1.0, 2.0)]:
            two(a, [[0, b], [b, 0], [1, 1]])
        b = np.nextafter(1.0, 0.0)
        with self.assertRaisesRegex(ValueError, "overlap"):
            two(a, [[0, b], [b, 0], [1, 1]])

    def test_thin_exact(self):
        # Determinant exactly 1 even though rounded products cancel.
        n = 2**27
        a = [[0, 0], [n, n - 1], [n + 1, n]]
        b = [[n, n - 1], [2 * n + 1, 2 * n - 1], [n + 1, n]]
        r = two(a, b)
        self.assertGreaterEqual(r["exact_predicates"], 1)
        self.assertEqual(r["min_determinant"], 1)
        with self.assertRaisesRegex(ValueError, "positive-area"):
            two(a, a)
        with self.assertRaisesRegex(ValueError, "nonpositive"):
            two(a[::-1], b)
        for factor in (1e-200, 1e200):
            vt, f = grid(1)
            r = ec.validate(vt * factor, f)
            self.assertIsNone(r["min_determinant"])
            json.dumps(r, allow_nan=False)

    def test_grids(self):
        vt, f = grid(17, 29)
        np.random.default_rng(501).shuffle(f)
        for mat in (np.eye(2), [[2.0, 1.0], [-1.0, 2.0]], [[1.0, 0], [0, 2.0**-700]]):
            r = ec.validate(vt @ mat, f)
            self.assertEqual(r["faces"], len(f))
        self.assertEqual(ec.validate(vt, f)["bbox_pairs"], 17 * 29)
        with self.assertRaisesRegex(ValueError, "positive-area"):
            ec.validate(vt, np.vstack((f, f[200])))

    def test_random_integer_oracle(self):
        rng = np.random.default_rng(253)

        def triangle():
            while True:
                t = rng.integers(-8, 9, size=(3, 2)).tolist()
                (x, y), (u, v), (p, q) = t
                d = (u - x) * (q - y) - (v - y) * (p - x)
                if d:
                    return t if d > 0 else t[::-1]

        for _ in range(250):
            a, b = triangle(), triangle()
            if exact_projected_overlap(a, b):
                with self.assertRaisesRegex(ValueError, "overlap"):
                    two(a, b)
            else:
                two(a, b)

    def test_limits_and_bad_inputs(self):
        uv, f = grid(3)
        for cap in ("MAX_BOX_TESTS", "MAX_FRONTIER", "MAX_PAIRS"):
            with patch.object(ec, cap, 0), self.assertRaisesRegex(ValueError, "limit"):
                ec.validate(uv, f)
        with self.assertRaisesRegex(ValueError, "nonpositive"):
            ec.validate(uv, [[0, 0, 1]])
        with self.assertRaises(ValueError):
            ec.validate(uv, [[0, 1, len(uv)]])
        uv[0] = np.nan
        with self.assertRaises(ValueError):
            ec.validate(uv, f)


if __name__ == "__main__":
    unittest.main()
