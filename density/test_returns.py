"""Generated lattice checks. No native library or specimen is opened."""
import unittest
import numpy as np

import returns


def chart(shift=(0, 0), shape=(3, 4)):
    x, y = shift
    i, j = np.indices(shape)
    xyz = np.stack([x+j, y+i, 1+i+j+x+y], axis=-1).astype("f")
    return shift, xyz, np.ones(shape, bool)


class Check(unittest.TestCase):
    def test_axes(self):
        r = chart()
        v = returns.compare(r, {"x": chart((1, 0)), "y": chart((0, 1))})
        self.assertEqual(v["x"]["points"], dict(retained=9, lost=3, added=3))
        self.assertEqual(v["x"]["quads"], dict(retained=4, lost=2, added=2))
        self.assertEqual(v["y"]["points"], dict(retained=8, lost=4, added=4))
        self.assertEqual(v["x"]["common"]["n"], 6)
        self.assertEqual(v["y"]["common"]["maximum"], 0)
        self.assertFalse(v["x"]["strict"])

    def test_mask_and_outlier(self):
        r, a, b = chart(), chart(), chart()
        a[1][1, 2, 0] += 2
        b[2][1, 2] = False
        v = returns.compare(r, {"same": r, "offset": a, "missing": b})
        self.assertEqual(v["offset"]["pair"]["maximum"], 2)
        self.assertEqual(v["offset"]["common"]["maximum"], 0)
        self.assertEqual(v["missing"]["quads"]["lost"], 4)
        self.assertTrue(v["same"]["strict"])
        self.assertFalse(v["offset"]["strict"])
        self.assertFalse(v["missing"]["strict"])

    def test_disjoint(self):
        v = returns.compare(chart(), {"far": chart((5000000, 0))})["far"]
        self.assertEqual(v["points"], dict(retained=0, lost=12, added=12))
        self.assertIsNone(v["pair"]["rmse"])
        self.assertFalse(v["strict"])


if __name__ == "__main__":
    unittest.main()
