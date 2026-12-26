"""In-memory controls. No native library or files needed."""

import json
import unittest

import numpy as np

if __package__:
    from . import components as c
else:
    import components as c


def direct(mask):
    """Independent flood fill, used only on tiny fixtures."""
    out = np.zeros(mask.shape, np.int32)
    count = 0
    for pos in np.ndindex(mask.shape):
        if not mask[pos] or out[pos]:
            continue
        count += 1
        todo = [pos]
        out[pos] = count
        while todo:
            y, x = todo.pop()
            for j, i in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= j < mask.shape[0] and 0 <= i < mask.shape[1] and mask[j, i] and not out[j, i]:
                    todo.append((j, i))
                    out[j, i] = count
    return out


def four(adjacent):
    valid = np.zeros((11, 71), bool)
    xyz = np.full(valid.shape + (3,), np.nan, np.float32)
    owners = np.zeros(valid.shape, np.int32)
    offsets = [0, 21, 31, 60] if adjacent else [0, 20, 40, 60]
    y, x = np.indices((10, 10))
    for owner, first in enumerate(offsets, 1):
        sl = np.s_[:10, first : first + 10]
        valid[sl] = True
        owners[sl] = owner
        base = (0, 100, 678, 950)[owner - 1]
        xyz[sl] = np.stack((base + 4 * x, 4 * y, 0 * x), axis=-1)
    return xyz, valid, owners


class Components(unittest.TestCase):
    def test_four_islands(self):
        source = np.ones((3, 15), bool)
        source[:, 3::4] = False
        lab = c.labels(c.complete(source))
        self.assertEqual(lab.dtype, np.int32)
        np.testing.assert_array_equal(lab, np.tile([1, 1, 0, 0, 2, 2, 0, 0, 3, 3, 0, 0, 4, 4], (2, 1)))
        for adjacent, n, groups, num, high in [(False, 324, 4, 0, 4), (True, 333, 3, 9, 542)]:
            xyz, valid, owners = four(adjacent)
            mask = c.complete(valid)
            mixed = c.joins(owners, valid)
            self.assertEqual(valid.sum(), 400)
            self.assertEqual(mask.sum(), n)
            self.assertEqual(c.labels(mask).max(), groups)
            self.assertEqual(mixed.sum(), num)
            self.assertFalse(c.unknown(owners, valid).any())
            info = c.jumps(xyz, valid, mixed, owners)
            self.assertEqual(info["max_adjacent_jump"], high)
            self.assertEqual(info["max_horizontal_jump"], high)
            self.assertEqual(info["max_vertical_jump"], 4)
            self.assertEqual(info["max_mixed_edge_jump"], high if adjacent else None)
            self.assertEqual(info["max_cross_owner_jump"], high if adjacent else None)
            json.dumps(info, allow_nan=False)

    def test_unknown_and_partial(self):
        owners = np.array([[1, 0, 2], [1, 1, 2]], np.int64)
        valid = np.ones_like(owners, bool)
        np.testing.assert_array_equal(c.joins(owners, valid), [[False, True]])
        np.testing.assert_array_equal(c.unknown(owners, valid), [[True, True]])
        owners[0, 1] = -1
        self.assertTrue(c.unknown(owners, valid).all())
        valid[0, 1] = False
        self.assertFalse(c.unknown(owners, valid).any())
        self.assertFalse(c.joins(owners, valid).any())

    def test_diagonal_and_irregular(self):
        np.testing.assert_array_equal(c.labels(np.eye(4, dtype=bool)), np.diag([1, 2, 3, 4]))
        rng = np.random.default_rng(18)
        for shape in ((0, 5), (5, 0), (1, 9), (9, 1), (7, 16), (21, 23)):
            for ratio in (0.0, 0.15, 0.45, 0.65, 0.9, 1.0):
                m = rng.random(shape) < ratio
                for a in (m, m.T):
                    np.testing.assert_array_equal(c.labels(a), direct(a))

    def test_legitimate_long_jump(self):
        valid = np.ones((3, 4), bool)
        owners = np.ones_like(valid, np.uint32)
        xyz = np.zeros((3, 4, 3), np.int32)
        xyz[2, :, 2] = 10000
        mixed = c.joins(owners, valid)
        self.assertFalse(mixed.any())
        info = c.jumps(xyz, valid, mixed, owners)
        self.assertEqual(info["max_adjacent_jump"], 10000)
        self.assertIsNone(info["max_mixed_edge_jump"])
        self.assertIsNone(info["max_cross_owner_jump"])
        owners[2, :] = 2
        info = c.jumps(xyz, valid, c.joins(owners, valid), owners)
        self.assertEqual(info["max_mixed_edge_jump"], 10000)

    def test_no_samples(self):
        v = np.zeros((2, 3), bool)
        info = c.jumps(np.full((2, 3, 3), np.nan), v, c.complete(v))
        self.assertTrue(all(item is None for item in info.values()))


if __name__ == "__main__":
    unittest.main()
