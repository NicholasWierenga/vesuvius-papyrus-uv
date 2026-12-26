"""Independent rational refinement checks for the native diagonal convention."""

from fractions import Fraction as F
import unittest

import numpy as np

from warp import error


def sub(a, b):
    return a[0] - b[0], a[1] - b[1]


def det(a, b):
    return a[0] * b[1] - a[1] * b[0]


def samples(w, h, uv, triangles):
    # Explicit segment intersections against every fine triangle edge,
    # independent of the production primitive-edge and line-family method.
    q = {(x, y) for y in range(h + 1) for x in range(w + 1)}
    edges = set()
    for y in range(h):
        for x in range(w):
            a, b, c, d = (x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)
            edges.update(((a, b), (a, c), (b, c), (c, d), (b, d)))
    for tri in triangles:
        for i in range(3):
            a, b = uv[tri[i]], uv[tri[i - 1]]
            u = sub(b, a)
            for p, r in edges:
                v = sub(r, p)
                denom = det(u, v)
                if not denom:
                    continue
                s = F(det(sub(p, a), v), denom)
                t = F(det(sub(p, a), u), denom)
                if 0 <= s <= 1 and 0 <= t <= 1:
                    q.add((a[0] + s * u[0], a[1] + s * u[1]))
    return q


def evaluate(q, uv, tris, vt):
    for tri in tris:
        a, b, c = [uv[i] for i in tri]
        area = det(sub(b, a), sub(c, a))
        wb = F(det(sub(q, a), sub(c, a)), area)
        wc = F(det(sub(b, a), sub(q, a)), area)
        wa = 1 - wb - wc
        if min(wa, wb, wc) >= 0:
            weights = (wa, wb, wc)
            return [sum(F(vt[k][d]) * val for k, val in zip(tri, weights)) for d in range(2)]
    raise AssertionError("point outside reference cells")


def brute(w, h, uv, tris, vt, perturb=False):
    fine = [(x, y) for y in range(h + 1) for x in range(w + 1)]
    original = [evaluate(q, uv, tris, vt) for q in fine]
    field = np.asarray(original, float)
    if perturb:
        field[3] += [3.125, 2.25]
    fs = []
    for y in range(h):
        for x in range(w):
            a = y * (w + 1) + x
            fs.extend(((a, a + 1, a + w + 1), (a + w + 1, a + 1, a + w + 2)))
    q = samples(w, h, uv, tris)
    targets = [evaluate(x, uv, tris, vt) for x in q]

    def peak(data):
        errors = []
        for p, b in zip(q, targets):
            a = evaluate(p, fine, fs, data)
            errors.append(float(sum((x - y) ** 2 for x, y in zip(a, b))) ** 0.5)
        return max(errors)

    ref = (len(q), peak(field.tolist()), peak(field.astype(np.float32).tolist()), peak(original))
    return field.reshape(h + 1, w + 1, 2), ref


class TestWarp(unittest.TestCase):
    def test_unit_square_counterexample(self):
        uv = np.array([[0, 0], [1, 0], [0, 1], [1, 1]])
        vt = uv.astype(float)
        vt[-1, 1] = 1.2
        fine = vt.reshape((2, 2, 2))
        mask = np.ones((1, 1), bool)
        original = error(fine, uv, [[2, 0, 1], [2, 1, 3]], vt, mask)
        self.assertEqual(original["max_error"], 0.0)
        self.assertGreater(original["max_rounded_error"], 0.0)
        self.assertEqual(original["evaluated_points"], 4)
        r = error(fine, uv, [[0, 1, 3], [0, 3, 2]], vt, mask)
        self.assertAlmostEqual(r["max_error"], 0.1)
        self.assertEqual(r["anti_diagonal_crossings"], 1)
        self.assertEqual(r["max_node_error"], 0.0)
        self.assertEqual(r["evaluated_points"], 5)

    def test_nonprimitive_intersections_and_rounding(self):
        uv = [(0, 0), (6, 0), (6, 4), (0, 4)]
        vt = [(0, 0), (10, -1), (9, 7), (1, 9)]
        for tris, count in (([(0, 1, 2), (0, 2, 3)], 14), ([(3, 1, 0), (2, 1, 3)], 6)):
            f, ref = brute(6, 4, uv, tris, vt)
            r = error(f, uv, tris, vt, np.ones((4, 6), bool))
            self.assertEqual(r["crossing_points"], count)
            self.assertEqual((r["horizontal_crossings"], r["vertical_crossings"]), (2, 4))
            self.assertEqual(r["evaluated_points"], ref[0])
            self.assertAlmostEqual(r["max_error"], ref[1])
            self.assertAlmostEqual(r["max_rounded_error"], ref[2])
            saved = error(f.astype(np.float32), uv, tris, vt, np.ones((4, 6), bool))
            self.assertAlmostEqual(saved["max_error"], ref[2])
            self.assertAlmostEqual(saved["max_ideal_error"], ref[3])

    def test_fan_against_exact_rational_barycentrics(self):
        rng = np.random.default_rng(818)
        for k in range(10):
            w, h = map(int, rng.integers(3, 8, size=2))
            mid = (int(rng.integers(1, w)), int(rng.integers(1, h)))
            uv = [(0, 0), (w, 0), (w, h), (0, h), mid]
            tris = [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)]
            vt = rng.integers(-10, 15, size=(5, 2)).tolist()
            f, ref = brute(w, h, uv, tris, vt, perturb=bool(k % 2))
            r = error(f, uv, tris, vt, np.ones((h, w), bool))
            self.assertEqual(r["evaluated_points"], ref[0])
            self.assertAlmostEqual(r["max_error"], ref[1], places=11)
            self.assertAlmostEqual(r["max_rounded_error"], ref[2], places=11)
            self.assertAlmostEqual(r["max_ideal_error"], ref[3], places=11)

    def test_t_junction_and_duplicate_node_ambiguity(self):
        uv = np.array([[0, 0], [4, 0], [4, 4], [0, 4], [2, 2], [0, 0]])
        vt = uv.astype(float)
        f = np.indices((5, 5))[::-1].transpose(1, 2, 0).copy()
        triangles = [[0, 1, 2], [5, 4, 3], [4, 2, 3]]
        mask = np.ones((4, 4), bool)
        r = error(f, uv, triangles, vt, mask)
        self.assertEqual(r["max_error"], 0)
        self.assertEqual(r["anti_diagonal_crossings"], 4)
        for i in (4, 5):
            bad = vt.copy()
            bad[i, 0] += 0.1
            with self.assertRaises(ValueError):
                error(f, uv, triangles, bad, mask)

    def test_holes_missing_vts_and_overdraw(self):
        uv = np.array([[0, 0], [1, 0], [1, 1], [0, 1]])
        fn = np.full((2, 3, 2), np.nan)
        fn[:, :2, :] = np.array([[[0, 0], [1, 0]], [[0, 1], [1, 1]]])
        faces = [[3, 0, 1], [3, 1, 2]]
        mask = np.array([[True, False]])
        r = error(fn, uv, faces, uv, mask)
        self.assertEqual(r["evaluated_points"], 4)
        with self.assertRaises(ValueError):
            error(fn, uv, faces + faces, uv, mask)
        with self.assertRaises(ValueError):
            error(fn, uv, faces[:1], uv, mask)
        with self.assertRaises(ValueError):
            error(fn, uv.astype(float), faces, uv, mask)
        fn[0, 0] = np.nan
        with self.assertRaisesRegex(ValueError, "missing"):
            error(fn, uv, faces, uv, mask)


if __name__ == "__main__":
    unittest.main()
