"""Independent synthetic checks of the external OBJ handoff.

These text fixtures exercise the checker without running an external editor.
Face records have independent position and texture references.
"""

import json
import tempfile
import unittest
from pathlib import Path

from fixture import generate
from verify_obj import verify

# Two adjacent quads, vertex numbers 0..5.  Every position is used.
XYZ = (
    (100, 200, 300),
    (108, 200, 301),
    (108, 208, 305),
    (100, 208, 300.25),
    (116, 200, 301.5),
    (116, 208, 303),
)
TRI = ((0, 1, 2), (0, 2, 3), (1, 4, 5), (1, 5, 2))
UV = ((0, 0), (160, 0), (160, 160), (0, 160), (320, 0), (320, 160))
# Hand-calculated shift 4*8=32 at source row 8, zero at row 0.
EDIT = ((0, 0), (160, 0), (192, 160), (32, 160), (320, 0), (352, 160))


def replace(seq, index, value):
    return (*seq[:index], value, *seq[index + 1 :])


def signs(uv, tri=TRI):
    def area(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])

    return [area(uv[i], uv[j], uv[k]) for i, j, k in tri]


def obj(xyz=XYZ, uv=EDIT, faces=TRI, *, texture=None, normals=False, relative=False):
    lines = ["v " + " ".join(map(str, p)) for p in xyz]
    lines.extend("vt " + " ".join(map(str, p)) for p in uv)
    if normals:
        lines.append("vn 0 0 1")

    def corner(i, j):
        v = i - len(xyz) if relative else i + 1
        t = j - len(uv) if relative else j + 1
        normal = ("/-1" if relative else "/1") if normals else ""
        return f"{v}/{t}{normal}"

    for vi, ti in zip(faces, texture if texture is not None else faces, strict=True):
        lines.append("f " + " ".join(corner(i, j) for i, j in zip(vi, ti, strict=True)))
    return "\n".join(lines) + "\n"


class TestBridge(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.before = Path(temp.name) / "original mesh.obj"
        self.after = Path(temp.name) / "edited mesh.obj"
        self.before.write_text(obj(uv=UV), encoding="ascii")
        # Every negative case starts from a known passing pair.
        self.accept(obj())

    def accept(self, text, edit="shear"):
        self.after.write_text(text, encoding="ascii")
        report = verify(self.before, self.after, edit=edit)
        self.assertIsInstance(report, dict)
        json.dumps(report, allow_nan=False)

    def reject(self, text, reason, edit="shear"):
        self.after.write_text(text, encoding="ascii")
        with self.assertRaisesRegex(ValueError, reason):
            verify(self.before, self.after, edit=edit)

    def test_edit_oracle_separates_noop_and_correct_shear(self):
        self.accept(obj(uv=UV), edit="identity")
        self.reject(obj(uv=UV), "UV differs from shear oracle")
        self.reject(obj(), "UV differs from identity oracle", edit="identity")

    def test_independent_permutations_cyclic_origins_and_signed_indices(self):
        vertices = (2, 0, 5, 1, 4, 3)
        textures = (1, 4, 0, 3, 2, 5)
        ordered = [tri[1:] + tri[:1] for tri in reversed(TRI)]
        vi = [[vertices.index(i) for i in tri] for tri in ordered]
        ti = [[textures.index(i) for i in tri] for tri in ordered]
        self.assertNotEqual(vi, ti)
        for relative in (False, True):
            with self.subTest(relative=relative):
                self.accept(
                    obj(
                        [XYZ[i] for i in vertices],
                        [EDIT[i] for i in textures],
                        vi,
                        texture=ti,
                        normals=True,
                        relative=relative,
                    )
                )

    def test_flip_is_not_cyclic_rotation(self):
        flips = replace(TRI, 0, (1, 0, 2))
        self.assertLess(signs(EDIT, flips)[0], 0)
        # Flip complete v/vt pairs. Reject topology before UV winding.
        self.reject(obj(faces=flips), "face winding changed")

    def test_count_preserving_diagonal_change(self):
        faces = ((0, 1, 3), (1, 2, 3), *TRI[2:])
        self.assertEqual(signs(EDIT, faces), signs(EDIT))
        self.reject(obj(faces=faces), "triangle incidence changed")

    def test_duplicate_removed_and_repeated_corner(self):
        self.reject(obj(faces=(*TRI, TRI[0])), "duplicate triangle")
        self.reject(obj(faces=TRI[1:]), "face count changed")
        self.reject(obj(faces=replace(TRI, 0, (0, 1, 0))), "repeated vertex")

    def test_merging_distinct_positions_loses_bijection(self):
        # Weld 5 onto 3, consistently redirecting texture references. No
        # repeated corner, omitted vertex or duplicate unoriented triangle.
        faces = [tuple(3 if k == 5 else k for k in tri) for tri in TRI]
        self.assertTrue(all(len(set(f)) == 3 for f in faces))
        self.assertEqual(len({tuple(sorted(f)) for f in faces}), len(TRI))
        self.assertEqual({i for tri in faces for i in tri}, set(range(5)))
        self.reject(obj(XYZ[:5], EDIT[:5], faces), "vertex count changed")

    def test_exact_duplicate_and_nonbijective_coordinates(self):
        self.reject(obj(xyz=replace(XYZ, 5, XYZ[0])), "duplicate XYZ")
        near = replace(XYZ, 5, (100.0001, 200, 300))
        self.reject(obj(xyz=near), "ambiguous XYZ")

    def test_position_tolerance_and_coordinate_units(self):
        for shift in ("100.002", "99.998"):
            self.accept(obj(xyz=replace(XYZ, 0, (shift, 200, 300))))
        for shift in ("100.002001", "99.997999"):
            self.reject(obj(xyz=replace(XYZ, 0, (shift, 200, 300))), "unmatched XYZ")
        for factor in (0.001, 1000):
            self.reject(
                obj(xyz=[[n * factor for n in pt] for pt in XYZ]), "unmatched XYZ"
            )
        self.reject(obj(xyz=[(x, z, -y) for x, y, z in XYZ]), "unmatched XYZ")

    def test_equal_per_loop_alias_accepted_but_microscopic_seam_rejected(self):
        texture = replace(TRI, 1, (6, 2, 3))
        self.accept(obj(uv=(*EDIT, EDIT[0]), texture=texture))
        split = (*EDIT, (0.000001, 0))
        self.assertGreater(min(signs(split, texture)), 0)
        self.reject(obj(uv=split, texture=texture), "UV seam")

    def test_uv_tolerance_and_normalization(self):
        for shift in ("32.002", "31.998"):
            self.accept(obj(uv=replace(EDIT, 3, (shift, 160))))
        for shift in ("32.002001", "31.997999"):
            self.reject(
                obj(uv=replace(EDIT, 3, (shift, 160))), "UV differs from shear oracle"
            )
        for factor in (1 / 320, 0.05, 20):
            changed = [(u * factor, v * factor) for u, v in EDIT]
            self.assertGreater(min(signs(changed)), 0)
            self.reject(obj(uv=changed), "UV differs from shear oracle")

    def test_uv_only_mirror_zero_and_local_fold(self):
        mirror = [(-u, v) for u, v in EDIT]
        self.assertLess(max(signs(mirror)), 0)
        self.reject(obj(uv=mirror), "non-positive UV winding")
        for point in ((96, 80), (32, 0)):
            changed = replace(EDIT, 3, point)
            self.assertEqual([i for i, s in enumerate(signs(changed)) if s <= 0], [1])
            self.reject(obj(uv=changed), "non-positive UV winding")

    def test_invalid_absolute_zero_and_relative_indices(self):
        normal = obj(normals=True)
        self.accept(normal)
        for ref in (
            "0/1/1",
            "1/0/1",
            "1/1/0",
            "7/1/1",
            "1/7/1",
            "1/1/2",
            "-7/1/1",
            "1/-7/1",
            "1/1/-2",
            "x/1/1",
            "1/1.0/1",
        ):
            with self.subTest(ref=ref):
                self.reject(normal.replace("f 1/1/1 ", f"f {ref} ", 1), "invalid index")
        self.reject(
            obj().replace("f 1/1 2/2 3/3", "f 1/1 2/2 3/3 4/4", 1),
            "face must be a triangle",
        )

    def test_missing_texture_and_nonfinite_tokens(self):
        for bad in ("1", "1/", "1//1", "1/1/1/1"):
            with self.subTest(bad=bad):
                self.reject(obj().replace("f 1/1 ", f"f {bad} ", 1), "expected v/vt")
        for field, original in (("v", "v 100 200 300"), ("vt", "vt 0 0")):
            for invalid in ("nan", "inf", "-inf"):
                with self.subTest(field=field, number=invalid):
                    value = " ".join([field, invalid, *original.split()[2:]])
                    self.reject(
                        obj().replace(original, value, 1),
                        f"invalid or nonfinite {field} component",
                    )

    def test_component_tolerance_is_not_a_euclidean_bound(self):
        self.accept(obj(xyz=replace(XYZ, 0, ("100.002", "199.998", "300.002"))))
        report = verify(self.before, self.after)
        self.assertEqual(report["xyz"]["max_abs"], 0.002)
        self.assertAlmostEqual(report["xyz"]["max_distance"], 0.002 * 3**0.5)
        self.assertEqual(report["xyz"]["changed_components"], 3)
        self.assertEqual(report["xyz"]["changed_vertices"], 1)


class TestSheet(unittest.TestCase):
    """Test the generated curved sheet, including both bends in the edit."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.before = generate(self.folder / "original.obj", kind="plain")

    def shear(self, source):
        # Independent table in metric texture units, rows 0,8,...,144.
        shift = (
            0,
            32,
            64,
            96,
            128,
            160,
            192,
            224,
            256,
            224,
            192,
            160,
            128,
            96,
            64,
            32,
            0,
            32,
            64,
        )
        lines = source.read_text(encoding="ascii").splitlines()
        for i, line in enumerate(lines):
            if line.startswith("vt "):
                u, v = map(int, line.split()[1:])
                self.assertEqual(v % 160, 0)
                lines[i] = f"vt {u + shift[v // 160]} {v}"
        out = self.folder / ("edited_" + source.name)
        out.write_text("\n".join(lines) + "\n", encoding="ascii")
        return out

    def test_four_serializations_both_edits(self):
        for kind in ("plain", "loops", "groups", "reindexed"):
            returned = generate(self.folder / f"{kind}.obj", kind=kind)
            for mode, path in (("identity", returned), ("shear", self.shear(returned))):
                with self.subTest(kind=kind, mode=mode):
                    report = verify(self.before, path, edit=mode)
                    json.dumps(report, allow_nan=False)
                    self.assertEqual((report["vertices"], report["faces"]), (76, 108))
                    self.assertEqual(report["xyz"]["max_abs"], 0)
                    self.assertEqual(report["uv"]["max_abs"], 0)
                    self.assertEqual(
                        report["uv_edit"]["changed_vertices"],
                        68 if mode == "shear" else 0,
                    )
                    self.assertEqual(
                        report["uv_edit"]["max_abs"], 256 if mode == "shear" else 0
                    )
                    self.assertEqual(
                        report["vertices_reordered"], 76 if kind == "reindexed" else 0
                    )
                    self.assertEqual(
                        report["after"]["extra_vt_indices"],
                        248 if kind == "loops" else 0,
                    )
                    if kind == "groups":
                        self.assertTrue(report["metadata_changed"])
                        self.assertEqual(
                            report["after"]["group_faces"], {"lower": 48, "upper": 60}
                        )

    def test_bad_source_is_not_rescued_by_a_valid_return(self):
        edited = self.shear(self.before)
        verify(self.before, edited)
        for kind, reason in (("seam", "UV seam"), ("twins", "duplicate XYZ")):
            bad = generate(self.folder / f"{kind}.obj", kind=kind)
            with (
                self.subTest(kind=kind, which="original"),
                self.assertRaisesRegex(ValueError, f"before.*{reason}"),
            ):
                verify(bad, edited)
            with (
                self.subTest(kind=kind, which="returned"),
                self.assertRaisesRegex(ValueError, f"after.*{reason}"),
            ):
                verify(self.before, self.shear(bad))


if __name__ == "__main__":
    unittest.main()
