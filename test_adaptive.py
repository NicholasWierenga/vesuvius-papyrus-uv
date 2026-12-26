"""Independent integer checks for the adaptive triangulation. Synthetic only."""

from collections import Counter, defaultdict
from math import gcd
import unittest
import numpy as np
from adaptive import triangles


def full_cells(m):
    # Deliberately use each two-by-two window rather than the operator's mask.
    h, w = m.shape
    return {(u, v) for v in range(h - 1) for u in range(w - 1) if m[v : v + 2, u : u + 2].all()}


def true_boundary(cells):
    edges = Counter()
    for u, v in cells:
        tl, tr, br, bl = (u, v), (u + 1, v), (u + 1, v + 1), (u, v + 1)
        for neighbor, a, b in [
            ((u, v - 1), tl, tr),
            ((u + 1, v), tr, br),
            ((u, v + 1), br, bl),
            ((u - 1, v), bl, tl),
        ]:
            if neighbor not in cells:
                edges[a, b] += 1
    return edges


def connected(graph):
    seen, todo = set(), [next(iter(graph))]
    while todo:
        p = todo.pop()
        if p not in seen:
            seen.add(p)
            todo.extend(graph[p])
    return len(seen) == len(graph)


class Adaptive(unittest.TestCase):
    def check(self, m, step, origin=(0, 0)):
        uv, f = triangles(m, step, origin=origin)
        self.assertEqual((uv.shape[1:], f.shape[1:]), ((2,), (3,)))
        self.assertEqual((uv.dtype, f.dtype), (np.int64, np.int64))
        self.assertEqual(set(f.ravel().tolist()), set(range(len(uv))))
        p = [(int(x) - origin[0], int(y) - origin[1]) for x, y in uv]
        cells = full_cells(m)
        positions = set(p)
        for x, y in positions:
            self.assertTrue(0 <= y < m.shape[0] and 0 <= x < m.shape[1] and m[y, x])
        for (x, y), count in Counter(p).items():
            q = [(x - 1, y - 1) in cells, (x, y - 1) in cells, (x, y) in cells, (x - 1, y) in cells]
            diagonal = q in ([1, 0, 1, 0], [0, 1, 0, 1])
            self.assertEqual(count, 2 if diagonal else 1)
        directed = Counter()
        link = defaultdict(lambda: defaultdict(set))
        area2 = 0
        for a, b, c in f.tolist():
            (x, y), (i, j), (u, v) = p[a], p[b], p[c]
            det = (i - x) * (v - y) - (u - x) * (j - y)
            self.assertGreater(det, 0)
            self.assertLessEqual(max(x, i, u) - min(x, i, u), step)
            self.assertLessEqual(max(y, j, v) - min(y, j, v), step)
            area2 += det
            for root, l, r in ((a, b, c), (b, c, a), (c, a, b)):
                directed[l, r] += 1
                link[root][l].add(r)
                link[root][r].add(l)
        self.assertEqual(area2, 2 * len(cells))
        boundary = Counter()
        for (a, b), n in directed.items():
            self.assertEqual(n, 1)
            x, y = p[a]
            dx, dy = p[b][0] - x, p[b][1] - y
            length = gcd(abs(dx), abs(dy))
            du, dv = dx // length, dy // length
            for j in range(1, length):
                self.assertNotIn((x + j * du, y + j * dv), positions, "T-junction")
            if (b, a) not in directed:
                self.assertTrue(dx == 0 or dy == 0, "exposed diagonal")
                for j in range(length):
                    start = x + j * du, y + j * dv
                    stop = x + (j + 1) * du, y + (j + 1) * dv
                    boundary[start, stop] += 1
        # Preserve both orientations in the counter. A crack cannot disappear
        # by cancellation of coincident, oppositely directed boundary edges.
        self.assertEqual(boundary, true_boundary(cells))
        for graph in link.values():
            self.assertTrue(connected(graph), "disconnected vertex fan")
            degree = Counter(map(len, graph.values()))
            self.assertFalse(set(degree) - {1, 2})
            self.assertIn(degree[1], (0, 2))
        return p, f.tolist()

    def test_untouched_and_partial_stride(self):
        m = np.ones((12, 19), bool)
        for step in (1, 2, 3, 4, 7, 9, 99):
            p, f = self.check(m, step, (-401, 287))
            want = []
            for t in range(0, 11, step):
                for l in range(0, 18, step):
                    r, b = min(18, l + step), min(11, t + step)
                    want.extend([[(l, b), (l, t), (r, t)], [(l, b), (r, t), (r, b)]])
            self.assertEqual([[p[i] for i in tri] for tri in f], want)

    def test_one_hole_splits_adjacent_edges_only(self):
        m = np.ones((41, 41), bool)
        m[13, 13] = False
        p, f = self.check(m, 8)
        self.assertLess(len(f), 90)
        self.assertIn([(32, 40), (32, 32), (40, 32)], [[p[i] for i in tri] for tri in f])
        self.assertGreater(len(f), 50)

    def test_corner_contacts_both_orientations(self):
        m = np.array([[1, 1, 0], [1, 1, 1], [0, 1, 1]], bool)
        for case in [m, m[:, ::-1]]:
            for step in [1, 2, 80]:
                p, f = self.check(case, step)
                self.assertEqual((len(p), len(f), p.count((1, 1))), (8, 4, 2))

    def test_rings_slits_borders_checkerboard_crescent(self):
        v, u = np.indices((23, 31))
        r2 = (u - 15) ** 2 + (v - 11) ** 2
        ring = (r2 >= 18) & (r2 <= 110)
        crescent = (r2 <= 110) & ((u - 19) ** 2 + (v - 10) ** 2 > 68)
        slit = np.ones_like(ring)
        slit[2:19, 11] = False
        slit[:10, 24] = False
        slit[14, 21:] = False
        islands = ((u <= 8) & (v <= 10)) | ((u >= 10) & (v >= 12)) | ((u >= 27) & (v < 9))
        checker = (u + v) % 2 == 0
        row = (v == 8) | (v == 9)
        both = ~(((u // 4 + v // 4) % 2 == 0) & (u % 4 != 0) & (v % 4 != 0))
        for name, m in [
            ("ring", ring),
            ("crescent", crescent),
            ("slits", slit),
            ("islands", islands),
            ("checker", checker),
            ("strip", row),
            ("gaps", both),
        ]:
            for step in [1, 2, 5, 8, 12, 50]:
                with self.subTest(case=name, step=step):
                    self.check(m, step)

    def test_random_unequal_sides(self):
        rng = np.random.default_rng(76293)
        for _ in range(120):
            h, w = rng.integers(2, 20, 2)
            m = rng.random((h, w)) < rng.choice([0.4, 0.65, 0.8, 0.92, 0.97])
            self.check(m, int(rng.integers(1, max(h, w) + 2)))

    def test_every_realizable_three_by_three_cell_pattern(self):
        bits = np.arange(65536, dtype=np.uint16)[:, None] >> np.arange(16, dtype=np.uint16)
        masks = (bits & 1).astype(bool).reshape(-1, 4, 4)
        windows = np.lib.stride_tricks.sliding_window_view(masks, (2, 2), axis=(1, 2))
        cells = windows.all(axis=(-2, -1)).reshape(-1, 9)
        _, rows = np.unique(cells, axis=0, return_index=True)
        self.assertEqual(len(rows), 232)
        for i in rows:
            for step in [1, 2, 3]:
                self.check(masks[i], step)

    def test_empty_and_validation(self):
        for shape in [(0, 0), (0, 8), (3, 0), (1, 8), (3, 1), (6, 7)]:
            self.check(np.zeros(shape, bool), 3)
        m = np.ones((2, 3), bool)
        self.check(m, 3, (-(2**63), 2**63 - 2))
        for invalid in [0, True, -1, 1.5]:
            with self.assertRaises(ValueError):
                triangles(m, invalid)
        for invalid in [m.astype(np.uint8), m[:, 0], np.ma.array(m)]:
            with self.assertRaises(ValueError):
                triangles(invalid, 1)
        for origin in [None, (0,), (0.0, 0), (1, 2, 3), (2**63 - 2, 0)]:
            with self.assertRaises(ValueError):
                triangles(m, 3, origin=origin)


if __name__ == "__main__":
    unittest.main()
