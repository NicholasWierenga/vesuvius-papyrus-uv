"""Synthetic exact checks for gap and center guards."""

from fractions import Fraction
import unittest
import numpy as np

if __package__:
    from .gap import gaps, uncovered_centers
else:
    from gap import gaps, uncovered_centers


def grid(xs, ys, drop=()):
    p = np.array([(x, y) for y in ys for x in xs], np.int64)
    f = []
    w = len(xs)
    for y in range(len(ys) - 1):
        for x in range(w - 1):
            if (x, y) in drop:
                continue
            i = y * w + x
            f.extend([[i, i + 1, i + w], [i + 1, i + w + 1, i + w]])
    return p, np.asarray(f, np.int64).reshape(-1, 3)


def crosses(a, b, x, y):
    lo, hi = Fraction(0), Fraction(1)
    for u, v, start in zip(a, b, (256 * x, 256 * y)):
        if u == v:
            if not start < u < start + 256:
                return False
        else:
            cuts = sorted(
                [Fraction(start - int(u), int(v - u)), Fraction(start + 256 - int(u), int(v - u))]
            )
            lo, hi = max(lo, cuts[0]), min(hi, cuts[1])
    return lo < hi


class Gaps(unittest.TestCase):
    def test_disconnected_slit_nine_complete(self):
        # Facing edges 121 and 123 in metric units, downsample 4.
        p, f = grid([0, 121 * 64, 123 * 64, 280 * 64], [0, 2560], {(1, 0)})
        complete = np.ones((10, 70), bool)
        complete[-1] = False
        want = np.zeros_like(complete)
        want[:9, 30] = True
        np.testing.assert_array_equal(gaps(p, f, complete), want)
        np.testing.assert_array_equal(uncovered_centers(p, f, complete), want)

    def test_u_slit_same_component_off_center(self):
        p, f = grid([0, 261, 263, 768], [0, 512, 768], {(1, 0)})
        c = np.ones((3, 3), bool)
        want = np.zeros_like(c)
        want[:2, 1] = True
        np.testing.assert_array_equal(gaps(p, f, c), want)
        self.assertFalse(uncovered_centers(p, f, c).any())

    def test_interior_hole_and_empty_unit_hole(self):
        c = np.ones((3, 3), bool)
        want = np.zeros_like(c)
        want[1, 1] = True
        for a, b in [(257, 263), (300, 470), (256, 512)]:
            p, f = grid([0, a, b, 768], [0, a, b, 768], {(1, 1)})
            np.testing.assert_array_equal(gaps(p, f, c), want & (a != 256))
            np.testing.assert_array_equal(uncovered_centers(p, f, c), want & (a <= 384 < b))

    def test_contacts_and_abutting_seams(self):
        c = np.ones((3, 3), bool)
        p, f = grid([0, 333], [0, 768])
        q, g = grid([333, 768], [0, 211, 450, 768])
        xy = np.vstack((p, q))
        tri = np.vstack((f, g + len(p)))
        self.assertFalse(gaps(xy, tri, c).any())
        self.assertFalse(uncovered_centers(xy, tri, c).any())
        p = np.array([[0, 0], [768, 0], [768, 768]])
        np.testing.assert_array_equal(gaps(p, [[0, 1, 2]], c), np.eye(3, dtype=bool))

    def test_random_against_exact_segment_clipping(self):
        rng = np.random.default_rng(4738)
        c = np.ones((4, 5), bool)
        for _ in range(120):
            p = rng.integers(-250, 1510, (3, 2))
            u, v = p[1] - p[0], p[2] - p[0]
            det = u[0] * v[1] - u[1] * v[0]
            if not det:
                continue
            if det < 0:
                p = p[::-1]
            edges = list(zip(p, np.roll(p, -1, axis=0)))
            want = np.array(
                [[any(crosses(a, b, x, y) for a, b in edges) for x in range(5)] for y in range(4)]
            )
            center = np.zeros_like(c)
            for y, x in np.ndindex(c.shape):
                q = np.array([256 * x + 128, 256 * y + 128])
                center[y, x] = any(
                    (b[0] - a[0]) * (q[1] - a[1]) < (b[1] - a[1]) * (q[0] - a[0]) for a, b in edges
                )
            np.testing.assert_array_equal(gaps(p, [[0, 1, 2]], c), want)
            np.testing.assert_array_equal(uncovered_centers(p, [[0, 1, 2]], c) | want, center | want)


if __name__ == "__main__":
    unittest.main()
