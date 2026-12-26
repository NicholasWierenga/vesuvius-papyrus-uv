"""Generated-only end-to-end editing checks for the texture transfer operator."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import numpy as np
import tifffile
import papyrus_uv as app
import patchobj as io


def fixture(root, kind="mask", shape=(85, 101)):
    root = Path(root)
    root.mkdir()
    h, w = shape
    v, u = np.indices(shape)
    points = np.stack(
        (1000 + u * 19 + 0.05 * v, 1400 + v * 21, 2000 + u * v / 100 + np.sin(u / 3) * 5), axis=2
    ).astype(np.float32)
    live = np.ones(shape, bool)
    live[12:15, 12:15] = False  # interior, missed by stride-eight vertices
    live[:24, 35:37] = False  # indentation narrower than stride
    live[65:66, 54:78] = False  # slit at an edit transition
    if kind == "mask" or kind == "block":
        mask = np.full(shape, 255, np.uint8)
        mask[~live] = 0
        if kind == "block":
            large = np.full((2 * h, 2 * w), 255, np.uint8)
            large[1::2, ::2] = mask
            mask = large
        tifffile.imwrite(root / "mask.tif", mask, metadata=None)
    elif kind == "empty":
        points.fill(-1)
    else:
        points[~live] = -1
    for i, key in enumerate("xyz"):
        tifffile.imwrite(root / (key + ".tif"), points[..., i], metadata=None)
    data = {"type": "seg", "format": "tifxyz", "scale": [0.05, 0.05], "uuid": "generated"}
    (root / "meta.json").write_text(json.dumps(data), encoding="utf8")
    return live


def shear(vt):
    result = vt.copy()
    t = np.mod(result[:, 1] / 20, 128)
    result[:, 0] += 4 * np.minimum(t, 128 - t)
    return result


class Operator(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.root = self.base / "input.tifxyz"
        self.live = fixture(self.root)
        self.prep = self.base / "prep"
        self.detail = self.base / "detail"
        _, self.pin = app.deliver(self.prep, self.root)
        self.obj = io.read(self.prep / "surface.obj")
        self.edited = self.base / "edited.obj"

    def restore(self):
        return app.deliver(
            self.detail, self.root, receipt=self.prep / "receipt.json", pin=self.pin, edited=self.edited
        )

    def test_known_shear(self):
        m = self.obj
        io.write(self.edited, m.points, shear(m.vt), np.roll(m.faces[::-1], 1, axis=1))
        doc, _ = self.restore()
        self.assertLess(doc["warp"]["max_rounded_error"], 1e-7)
        a = io.read(self.detail / "surface.obj")
        truth = io.load_surface(self.root)[0]
        uv, f = io.full_grid(self.live)
        np.testing.assert_array_equal(a.faces, f)
        np.testing.assert_array_equal(a.points, io.sample(truth, uv))
        np.testing.assert_array_equal(a.vt, shear(uv.astype(float) * 20))
        self.assertEqual(len(a.faces), int(io.complete(self.live).sum()) * 2)

    def test_vertex_and_block_masks(self):
        for kind in ("block", "sentinel"):
            fixture(self.base / kind, kind)
            np.testing.assert_array_equal(io.load_surface(self.base / kind)[1], self.live)

    def test_receipt_and_empty(self):
        self.pin = "0" * 64
        with self.assertRaisesRegex(ValueError, "digest|receipt"):
            self.restore()
        self.assertFalse(self.detail.exists())
        fixture(self.base / "empty", "empty")
        with self.assertRaisesRegex(ValueError, "no complete"):
            app.deliver(self.detail, self.base / "empty")
        self.assertFalse(self.detail.exists())

    def test_immutable_paths(self):
        with self.assertRaises(ValueError):
            app.deliver(self.prep, self.root)
        with self.assertRaises(ValueError):
            app.deliver(self.root / "inside", self.root)
        marker = self.root / "meta.json"
        marker.write_bytes(marker.read_bytes() + b" ")
        with self.assertRaisesRegex(ValueError, "source"):
            self.restore()
        self.assertFalse(self.detail.exists())

    def test_geometry_or_topology_changed(self):
        m = self.obj
        for i, (p, f) in enumerate(
            [(m.points + 1, m.faces), (m.points, m.faces[:, ::-1]), (m.points, m.faces[1:])]
        ):
            self.edited = self.base / f"bad{i}.obj"
            io.write(self.edited, p, m.vt, f)
            with self.assertRaises(ValueError):
                self.restore()
            self.assertFalse(self.detail.exists())

    def test_fold_and_hidden_snap_collapse(self):
        m = self.obj
        strip = m.vt.copy()
        strip[strip[:, 0] <= 160, 0] *= 1e-7
        for i, uv in enumerate((m.vt * [-1, 1], strip)):
            self.edited = self.base / f"bad{i}.obj"
            io.write(self.edited, m.points, uv, m.faces)
            with self.assertRaises(ValueError):
                self.restore()
            self.assertFalse(self.detail.exists())


class ContactAndText(unittest.TestCase):
    def test_disjoint_contact_and_conflict(self):
        with TemporaryDirectory() as folder:
            base = Path(folder)
            root = base / "input"
            fixture(root, "mask", shape=(3, 3))
            mask = np.array([[255, 255, 0], [255, 255, 255], [0, 255, 255]], np.uint8)
            # This is a disposable, generated mask.
            tifffile.imwrite(root / "mask.tif", mask, metadata=None)
            prep = base / "prepare"
            _, pin = app.deliver(prep, root)
            src = io.read(prep / "surface.obj")
            self.assertEqual(len(src.points), 8)
            details = base / "details"
            doc, _ = app.deliver(
                details,
                root,
                receipt=prep / "receipt.json",
                pin=pin,
                edited=prep / "surface.obj",
                edited_sha256=app.digest(prep / "surface.obj"),
            )
            self.assertEqual(doc["original_raster_yx"], [11, 11])
            self.assertEqual(doc["raster"]["shape_yx"], [11, 11])
            dst = io.read(details / "surface.obj")
            self.assertEqual(len(dst.points), 8)
            self.assertFalse(set(dst.faces[:2].ravel()) & set(dst.faces[2:].ravel()))
            ids = np.flatnonzero((src.vt == [20, 20]).all(axis=1))
            self.assertEqual(len(ids), 2)
            src.vt[ids[-1]] += [0.1, 0.0]
            bad = base / "different.obj"
            io.write(bad, src.points, src.vt, src.faces)
            with self.assertRaisesRegex(ValueError, "inconsistent|overlap|agreement"):
                app.deliver(base / "bad", root, receipt=prep / "receipt.json", pin=pin, edited=bad)

    def test_lossless_metric_decimal(self):
        from fractions import Fraction

        p = np.array(
            [[0.0, 0.0], [101.0, 0.0], [0.0, 109.0], [44.00733184814453125, 61.506938934326171875]],
            np.float32,
        )
        xyz = np.column_stack((p, np.ones(len(p))))
        with TemporaryDirectory() as folder:
            obj = Path(folder) / "out.obj"
            io.write(obj, xyz, p, np.array([[2, 0, 1], [2, 1, 3]]))
            coords = [
                [Fraction(c) for c in line.split()[1:]]
                for line in obj.read_text().splitlines()
                if line.startswith("vt ")
            ]
            for row, original in zip(coords, p):
                self.assertEqual(row, [Fraction(float(x)) for x in original])
            self.assertEqual(np.sign(109 * coords[3][0] + 101 * coords[3][1] - 109 * 101), 1)


if __name__ == "__main__":
    unittest.main()
