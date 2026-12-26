"""Synthetic checks with an independent rational convex-polygon clipper."""

from fractions import Fraction as F
from itertools import combinations
import json
import unittest

import numpy as np

from oracle import audit


def cross(a, b, p):
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def clip(subject, a, b):
    """Exact Sutherland-Hodgman half-plane clip, independent of edge sweeps."""
    result = []
    for p, q in zip(subject, subject[1:] + subject[:1]):
        dp, dq = cross(a, b, p), cross(a, b, q)
        if dp >= 0:
            result.append(p)
        if (dp < 0) != (dq < 0):
            t = F(dp, dp - dq)
            result.append(tuple(x + t * (y - x) for x, y in zip(p, q)))
    return result


def intersection(cell, triangles):
    p = cell
    for t in triangles:
        for a, b in zip(t, t[1:] + t[:1]):
            p = clip(p, a, b)
    return abs(sum(x * v - y * u for (x, y), (u, v) in zip(p, p[1:] + p[:1]))) * F(1, 2)


def explicit(mask, triangles):
    """Check one, two or three triangles by exact inclusion-exclusion."""
    ts = []
    for t in triangles.tolist():
        d = cross(*t)
        if d:
            ts.append(t if d > 0 else t[::-1])
    union = double = mass = added = F(0)
    peak = covered_invalid = miss_valid = frac_valid = frac_invalid = full_invalid = empty_valid = 0
    for y, x in np.ndindex(mask.shape):
        cell = [(x, y), (x + 1, y), (x + 1, y + 1), (x, y + 1)]
        one, two, three = (sum(intersection(cell, g) for g in combinations(ts, n)) for n in (1, 2, 3))
        area = one - two + three
        union += area
        double += two - 2 * three
        mass += one
        peak = max(peak, 3 if three else 2 if two else 1 if one else 0)
        if mask[y, x]:
            miss_valid += int(area < 1)
            frac_valid += int(0 < area < 1)
            empty_valid += int(area == 0)
        else:
            added += area
            covered_invalid += int(area > 0)
            frac_invalid += int(0 < area < 1)
            full_invalid += int(area == 1)
    total = sum(F(cross(*t), 2) for t in ts)
    return dict(
        added_area=float(added),
        removed_area=float(int(mask.sum()) - union + added),
        input_area=float(total),
        retained_area=float(union - added),
        projected_area=float(union),
        overlap_area=float(double),
        excess_area=float(mass - union),
        outside_area=float(total - mass),
        max_multiplicity=peak,
        added_cells=covered_invalid,
        removed_cells=miss_valid,
        partial_valid_cells=frac_valid,
        partial_invalid_cells=frac_invalid,
        full_invalid_cells=full_invalid,
        empty_valid_cells=empty_valid,
    )


def rectangle(x, y, u, v):
    return [[[x, v], [x, y], [u, y]], [[x, v], [u, y], [u, v]]]


def cells(mask):
    return np.array(
        [t for y, x in zip(*np.nonzero(mask)) for t in rectangle(x, y, x + 1, y + 1)], np.int64
    ).reshape(-1, 3, 2)


class TestOracle(unittest.TestCase):
    def test_ring_hole_thin_notch_checkerboard_and_components(self):
        ring = np.ones((7, 7), bool)
        ring[2:5, 2:5] = False
        notch = np.ones((7, 7), bool)
        notch[:6, 3] = False
        checker = np.indices((7, 7)).sum(0) % 2 == 0
        islands = np.zeros((7, 7), bool)
        islands[:2, :2] = islands[4:, 4:] = True
        for mask in (ring, notch, checker, islands):
            with self.subTest(count=int(mask.sum())):
                baseline = audit(mask, rectangle(0, 0, 7, 7))
                self.assertEqual(baseline["added_area"], int((~mask).sum()))
                self.assertEqual(baseline["full_invalid_cells"], int((~mask).sum()))
                exact = audit(mask, cells(mask))
                self.assertTrue(exact["exact_in_domain_support"])
                self.assertEqual(exact["added_area"], 0)
                self.assertEqual(exact["removed_area"], 0)
                self.assertEqual(exact["overlap_area"], 0)
                self.assertEqual(exact["max_multiplicity"], 1)

    def test_seam_mixed_resolution_and_reversed_winding(self):
        # T-junctions in 3D topology are outside this projected-area check.
        pieces = rectangle(0, 0, 3, 7) + rectangle(3, 0, 8, 2) + rectangle(3, 2, 8, 7)
        pieces[3] = pieces[3][::-1]
        r = audit(np.ones((7, 8), bool), pieces)
        self.assertEqual(r["reversed_faces"], 1)
        self.assertEqual(r["projected_area"], 56)
        self.assertEqual(r["overlap_cells"], 0)
        self.assertTrue(r["exact_in_domain_support"])

    def test_half_missing_overlap_and_singletons(self):
        mask = np.ones((1, 1), bool)
        t = rectangle(0, 0, 1, 1)[0]
        twice = audit(mask, [t, t])
        self.assertEqual(twice["input_area"], 1)
        self.assertEqual(twice["projected_area"], 0.5)
        self.assertEqual(twice["overlap_area"], 0.5)
        self.assertEqual(twice["removed_area"], 0.5)
        self.assertEqual(twice["max_multiplicity"], 2)
        self.assertEqual(twice["partial_valid_cells"], 1)
        crossed = audit(mask, [t, [[0, 0], [1, 0], [1, 1]]], witnesses=True)
        self.assertEqual(crossed["projected_area"], 0.75)
        self.assertEqual(crossed["overlap_area"], 0.25)
        self.assertEqual(crossed["witnesses"]["removed"]["covered"], "3/4")
        self.assertEqual(crossed["witnesses"]["overlap"]["multiple"], "1/4")
        tripled = audit(mask, [t, t, t])
        self.assertEqual(tripled["overlap_area"], 0.5)
        self.assertEqual(tripled["excess_area"], 1.0)
        self.assertEqual(tripled["max_multiplicity"], 3)

    def test_exact_sliver_touch_and_outside(self):
        n = 2**28 + 1
        mask = np.zeros((1, 1), bool)
        sliver = audit(mask, [[[0, 0], [n, 0], [n, 1]]], witnesses=True)
        self.assertEqual(sliver["added_area"], 1 / (2 * n))
        self.assertEqual(sliver["partial_invalid_cells"], 1)
        self.assertEqual(sliver["witnesses"]["added"]["covered"], f"1/{2 * n}")
        self.assertEqual(sliver["outside_faces"], 1)
        touch = audit(mask, [[[-1, 0], [0, 0], [0, 1]], [[1, 1], [3, 1], [2, 2]]])
        self.assertEqual(touch["added_cells"], 0)
        self.assertEqual(touch["outside_area"], 1.5)
        self.assertEqual(touch["max_multiplicity"], 0)
        frac = audit(mask, [[[0, 0], [2, 1], [1, 3]]], witnesses=True)
        self.assertEqual(frac["witnesses"]["added"]["covered"], "7/12")
        self.assertEqual(frac["outside_area"], float(F(23, 12)))

    def test_empty_and_invalid_inputs(self):
        empty = np.empty((0, 3, 2), int)
        r = audit(np.zeros((1, 1), bool), empty)
        self.assertIsNone(r["added_fraction"])
        self.assertIsNone(r["removed_fraction"])
        json.dumps(r, allow_nan=False)
        self.assertEqual(audit(np.ones((2, 3), bool), empty)["removed_cells"], 6)
        for shape in ((0, 0), (0, 1), (1, 0)):
            r = audit(np.zeros(shape, bool), rectangle(-1, -1, 3, 3))
            self.assertEqual(r["outside_area"], 16)
        r = audit(np.zeros((2, 2), bool), [[[-1, -1], [1, 1], [3, 3]]])
        self.assertEqual(r["degenerate_faces"], 1)
        self.assertEqual(r["outside_area"], 0)
        for t in (empty.astype(float), np.zeros((1, 2, 3), int), np.full((1, 3, 2), 2**31, np.uint32)):
            with self.assertRaises(ValueError):
                audit(np.ones((2, 2), bool), t)

    def test_exact_against_convex_clipping(self):
        rng = np.random.default_rng(2777)
        for _ in range(150):
            arr = rng.integers(-3, 8, size=(3, 3, 2))
            mask = rng.integers(0, 2, size=(3, 4)).astype(bool)
            ref = explicit(mask, arr)
            got = audit(mask, arr, witnesses=True)
            json.dumps(got, allow_nan=False)
            self.assertEqual({k: got[k] for k in ref}, ref, arr.tolist())


if __name__ == "__main__":
    unittest.main()
