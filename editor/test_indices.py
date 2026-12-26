"""Small synthetic OBJ probes. Never loads a mesh from outside the test directory."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

if __package__:
    from .verify_obj import verify
else:
    from verify_obj import verify


BASE = """o before
g left
v 30000.0000 0 1
v 30001 0 1
v 30000 1 1
v 29999 0 1
v 30000 -1 1
vt 200 200
vt 220 200
vt 200 220
vt 180 200
vt 200 180
vt 200.000000 200
vn 0 0 1
f 1/1/1 2/2/1 3/3/1
g right
f -5/-1/-1 -2/-3/-1 -1/-2/-1
"""


def strip(edited):
    # Hand-calculated shear values on each side of both crease types.
    positions = [(63, 252), (64, 256), (65, 252), (127, 4), (128, 0), (129, 4)]
    points = [(u, v, shift) for v, shift in positions for u in (2, 3)]
    indices = list(range(len(points)))
    if edited:
        indices.reverse()
    rows = ["v %d %d 1" % points[i][:2] for i in indices]
    for u, v, shift in points:
        rows.append(f"vt {20*u + (shift if edited else 0)} {20*v}")
    triangles = []
    for i in range(0, 10, 2):
        triangles.extend([(i, i+1, i+2), (i+2, i+1, i+3)])
    for f in reversed(triangles) if edited else triangles:
        if edited:
            f = f[1:] + f[:1]
        rows.append("f " + " ".join(f"{indices.index(i)+1}/{i+1}" for i in f))
    return "\n".join(rows)


class TestOBJ(unittest.TestCase):
    def check(self, before, after, edit="identity"):
        with TemporaryDirectory(dir=Path(__file__).resolve().parent) as tmp:
            a = Path(tmp) / "input.obj"
            b = Path(tmp) / "returned.obj"
            a.write_text(before, encoding="utf8")
            b.write_text(after, encoding="utf8")
            r = verify(a, b, edit=edit)
            self.assertEqual(json.loads(json.dumps(r, allow_nan=False)), r)
            return r

    def test_shear_both_creases(self):
        r = self.check(strip(False), strip(True), "shear")
        self.assertEqual((r["vertices_reordered"], r["faces_reordered"], r["winding_rotations"]),
                         (12, 10, 10))
        self.assertEqual(r["uv"]["max_abs"], 0)
        self.assertEqual(r["uv_edit"]["max_abs"], 256)
        self.assertEqual(r["uv_edit"]["float32_changed_vertices"], 10)
        self.assertFalse(r["metadata_changed"])
        self.assertEqual(len(r["charts"]), 1)

    def test_groups_aliases_and_negative_indices(self):
        out = BASE.replace("before", "after").replace("g right", "g top bottom")
        out = "mtllib deliberately_missing.mtl\ns 1\nusemtl new\n" + out
        r = self.check(BASE, out)
        self.assertTrue(r["metadata_changed"])
        self.assertEqual(r["before"]["extra_vt_indices"], 1)
        self.assertEqual(r["before"]["duplicate_vt_values"], 1)
        self.assertEqual(r["after"]["group_faces"], {"left": 1, "top": 1, "bottom": 1})
        self.assertEqual([c["vertices"] for c in r["charts"]], [3, 3])

    def test_lexical_tolerance_and_binary32(self):
        out = BASE.replace("30000.0000", "30000.002").replace("vt 220", "vt 220.002")
        r = self.check(BASE, out)
        for s in ("xyz", "uv"):
            self.assertEqual(r[s]["max_abs"], .002)
            self.assertEqual(r[s]["float32_changed_components"], 1)
        tiny = self.check(BASE, BASE.replace("30000.0000", "30000.0001"))
        self.assertEqual(tiny["xyz"]["changed_vertices"], 1)
        self.assertEqual(tiny["xyz"]["float32_changed_vertices"], 0)
        with self.assertRaisesRegex(ValueError, "unmatched XYZ"):
            self.check(BASE, out.replace("30000.002", "30000.002000001"))
        with self.assertRaisesRegex(ValueError, "UV differs"):
            self.check(BASE, out.replace("220.002", "220.002000001"))

    def test_reverse_ambiguity(self):
        old = BASE.replace("30001 0 1", "30000.003 0 1")
        new = old.replace("30000.0000", "30000.0015").replace("30000.003", "30000.010")
        with self.assertRaisesRegex(ValueError, "ambiguous XYZ"):
            self.check(old, new)

    def test_seams_and_invalid_input(self):
        for a,b,reason in [
            ("200.000000", "200.000001", "UV seam"),
            ("1/1/1 2/2/1", "2/2/1 1/1/1", "face winding"),
            ("220 200", "180 200", "non-positive UV"),
            ("-2/-3/-1", "0/-3/-1", "invalid index"),
            ("-2/-3/-1", "-2/-3/2", "invalid index"),
            ("30001", "nan", "nonfinite"),
            ("30001", "1e100", "binary32"),
            ("30001 0 1", "30001 0 1 1", "3 components"),
            ("vt 220 200", "vt 220 200 0", "2 components"),
        ]:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                self.check(BASE, BASE.replace(a,b))


if __name__ == "__main__":
    unittest.main()
