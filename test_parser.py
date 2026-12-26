"""Synthetic, in-memory OBJ parser tests. No source files or assets required."""

from unittest import TestCase, main
from unittest.mock import mock_open, patch
import numpy as np
import patchobj as obj


VERTICES = b"""v 0 0 1
v 10 20 30
v 1 0 1
v 0 1 1
v 1 1 1
"""
TEXTURE = b"""vt 0.1 100.0000037
vt 0.1 -0.75
vt 100.0000037 -0.75
vt 100.0000037 100.0000037
"""
FIRST = b"f 1/2 3/3 4/1\n"
SECOND = b"f 4/1 3/3 5/4\n"
DATA = VERTICES + TEXTURE + FIRST + SECOND


class Parser(TestCase):
    def test_snapshot_reordering_and_prune(self):
        prefix = b"\xef\xbb\xbf# comment\nmtllib other.mtl\nvn 0 0 1\nusemtl other\n"
        data = (prefix + DATA).replace(b"\n", b"\r\n")
        with patch.object(obj.Path, "open", side_effect=AssertionError("unexpected file read")):
            m = obj.parse(data)
        expected = np.array(
            [
                [0.1, -0.75],
                [np.nan, np.nan],
                [100.0000037, -0.75],
                [0.1, 100.0000037],
                [100.0000037, 100.0000037],
            ]
        )
        self.assertEqual(m.points.dtype, np.float32)
        self.assertEqual((m.raw_vt.dtype, m.vt.dtype), (np.float64, np.float64))
        np.testing.assert_array_equal(m.faces, [[0, 2, 3], [3, 2, 4]])
        np.testing.assert_array_equal(m.raw_vt, expected)
        np.testing.assert_array_equal(m.vt, expected.astype(np.float32).astype(np.float64))
        used = obj.pruned(m)
        np.testing.assert_array_equal(used.faces, [[0, 1, 2], [2, 1, 3]])
        np.testing.assert_array_equal(used.raw_vt, expected[[0, 2, 3, 4]])
        np.testing.assert_array_equal(used.vt, m.vt[[0, 2, 3, 4]])

    def test_float32_alias_seam_and_numeric_equivalence(self):
        self.assertEqual(np.float32(100.0000037), np.float32(100.0000036))

        def variant(other):
            return (
                VERTICES
                + TEXTURE
                + b"vt "
                + other
                + b" -0.75\n"
                + FIRST
                + SECOND.replace(b"3/3", b"3/5")
            )

        with self.assertRaisesRegex(ValueError, "multiple edited UVs"):
            obj.parse(variant(b"100.0000036"))
        ok = obj.parse(variant(b"100.0000037000"))
        self.assertEqual(ok.raw_vt[2, 0], 100.0000037)
        alias = variant(b"1e-60").replace(b"100.0000037 -0.75", b"0 -0.75")
        with self.assertRaisesRegex(ValueError, "multiple edited UVs"):
            obj.parse(alias)

    def test_mismatched_seam_across_face_batches(self):
        data = (
            VERTICES
            + TEXTURE
            + b"vt 100.0000036 -0.75\n"
            + FIRST * 65536
            + SECOND.replace(b"3/3", b"3/5")
        )
        with self.assertRaisesRegex(ValueError, "multiple edited UVs"):
            obj.parse(data)

    def test_rounding_can_change_orientation(self):
        # All coordinates are exactly the strings an editor could write.
        m = obj.parse(
            VERTICES
            + b"""vt 1.00000004 0
vt 0.500000031 0.5
vt 0 1.00000004
f 1/1 3/2 4/3
"""
        )

        def det(values):
            a, b, c = values[m.faces[0]]
            return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

        self.assertLess(det(m.raw_vt), 0)
        self.assertGreater(det(m.vt), 0)

    def test_signed_index_policy_and_winding(self):
        alternate = b"f +4/+1/1 +3/+3/1 +1/+2/1 # reversed\n"
        m = obj.parse(VERTICES + TEXTURE + b"vn 0 0 1\n" + alternate)
        np.testing.assert_array_equal(m.faces, [[3, 2, 0]])
        for bad in (
            b"-1/2",
            b"0/2",
            b"1/0",
            b"1/-2",
            b"6/2",
            b"1/5",
            b"1//1",
            b"1/1/1/2",
            b"1/9999999999999999999999999999",
        ):
            with self.subTest(corner=bad), self.assertRaises(ValueError):
                obj.parse(DATA.replace(b"1/2", bad))
        with self.assertRaises(ValueError):
            obj.parse(DATA.replace(FIRST, b"f 1/2 3/3 4/1 5/4\n"))

    def test_invalid_or_nonfinite(self):
        for extra in (
            b"v nan 1 2\n",
            b"v 1e39 1 2\n",
            b"vt nan 0\n",
            b"vt -inf 0\n",
            b"vt 1e39 4\n",
            b"vn 0 inf 0\n",
            b"unexpected data\n",
        ):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                obj.parse(DATA + extra)
        for bad in (b"", b"\xff", bytearray(DATA), DATA.decode()):
            with self.assertRaises(ValueError):
                obj.parse(bad)

    def test_legacy_constructor(self):
        m = obj.pruned(obj.parse(DATA))
        legacy = obj.Mesh(m.points, m.vt, m.faces)
        np.testing.assert_array_equal(legacy.raw_vt, m.vt)
        self.assertFalse(np.shares_memory(legacy.raw_vt, m.vt))

    def test_bound_and_wrapper(self):
        with patch.object(obj, "MAX_OBJ_BYTES", len(DATA)):
            opener = mock_open(read_data=DATA)
            with patch.object(obj.Path, "open", opener):
                m = obj.read("virtual.obj")
            opener.assert_called_once_with("rb")
            opener().read.assert_called_once_with(len(DATA) + 1)
            np.testing.assert_array_equal(m.raw_vt, obj.parse(DATA).raw_vt)
            with self.assertRaisesRegex(ValueError, "byte limit"):
                obj.parse(DATA + b"\n")
            with patch.object(obj.Path, "open", mock_open(read_data=DATA + b"\n")):
                with self.assertRaisesRegex(ValueError, "byte limit"):
                    obj.read("virtual.obj")


if __name__ == "__main__":
    main()
