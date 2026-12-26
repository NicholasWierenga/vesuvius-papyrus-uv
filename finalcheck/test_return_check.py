"""Complete guard and CLI tests on generated data. No real files or native calls."""

from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
from contextlib import redirect_stdout
import json
import io
import unittest
import numpy as np
import tifffile

if __package__:
    from . import check_return as check
    from .fixtures import make
else:
    import check_return as check
    from fixtures import make


def digest(file):
    return sha256(file.read_bytes()).hexdigest()


def read_tree(base):
    return {path.relative_to(base): digest(path) for path in base.rglob("*") if path.is_file()}


class Guard(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.base = Path(workspace.name)
        self.src, self.restored, self.returned = make(self.base, "gap2")
        self.pin = digest(self.restored / "receipt.json")

    def run_cli(self, extra=(), pin=None):
        argv = [str(p) for p in (self.src, self.restored, self.returned)] + [
            "--sha256",
            pin or self.pin,
            *extra,
        ]
        out = io.StringIO()
        with redirect_stdout(out):
            code = check.main(argv)
        return code, json.loads(out.getvalue())

    def test_reviewer_example_without_modification(self):
        before = read_tree(self.base)
        code, report = self.run_cli()
        self.assertEqual(before, read_tree(self.base))
        self.assertEqual((code, report["status"]), (1, "WARN"))
        self.assertEqual(report["points"], dict(actual=400, expected=400, added=0, lost=0))
        self.assertEqual(report["complete_quads"]["actual"], 333)
        t = report["topology"]
        self.assertEqual((t["source_components"], t["returned_components"]), (4, 3))
        self.assertEqual(
            (t["mixed_component_quads"], t["boundary_crossing_quads"], t["flagged_quads"]), (9, 9, 9)
        )
        self.assertEqual(t["cross_component_edges"], 10)
        self.assertEqual(t["maximum_jumps_voxels"]["max_mixed_edge_jump"], 542)
        self.assertEqual(report["xyz_voxels"]["max_error"], 0)

    def test_controls(self):
        for arm in ("none", "gap6"):
            self.src, self.restored, self.returned = make(self.base, arm)
            self.pin = digest(self.restored / "receipt.json")
            code, r = self.run_cli()
            self.assertEqual((code, r["status"]), (0, "PASS"))
            self.assertEqual(r["complete_quads"]["actual"], 324)
            self.assertEqual(r["topology"]["mixed_component_quads"], 0)
            self.assertEqual(r["topology"]["flagged_quads"], 0)
            self.assertEqual(self.run_cli(["--warn-jump", "3.5"])[0], 1)

    def change(self, name, op):
        path = self.returned / name
        a = tifffile.imread(path)
        b = op(a)
        tifffile.imwrite(path, b if b is not None else a, metadata=None)

    def test_swapped_slots_and_no_owner(self):
        # One sample removed and a different off-chart site added. Count is unchanged.
        def swap(a):
            a[0, 0], a[1, 0] = float(a[1, 0]), float(a[0, 0])

        for channel in "xyz":
            self.change(channel + ".tif", swap)
        code, r = self.run_cli()
        self.assertEqual(code, 2)
        self.assertEqual(r["points"], dict(actual=400, expected=400, added=1, lost=1))
        self.assertIsNone(r["topology"])

    def test_one_moved_position(self):
        def shift(a):
            a[1, 0] += 1

        self.change("z.tif", shift)
        code, r = self.run_cli()
        self.assertEqual(code, 2)
        self.assertEqual(r["xyz_voxels"]["over_limit"], 1)
        self.assertIsNone(r["topology"])

    def test_wrong_return_for_same_shape_and_site_count(self):
        _, _, other = make(self.base, "gap6")
        self.returned = other
        self.assertEqual(self.run_cli()[0], 2)

    def test_pin_and_surface_and_source_mismatch(self):
        self.assertEqual(self.run_cli(pin="0" * 64)[0], 2)
        obj = self.restored / "surface.obj"
        orig = obj.read_bytes()
        obj.write_bytes(orig + b"\n")
        self.assertEqual(self.run_cli()[0], 2)
        obj.write_bytes(orig)
        meta = self.src / "meta.json"
        meta.write_bytes(meta.read_bytes() + b" ")
        self.assertEqual(self.run_cli()[0], 2)

    def test_wrong_shape(self):
        self.change("x.tif", lambda a: a[:-1].copy())
        self.assertEqual(self.run_cli()[0], 2)

    def test_return_mask_and_partial_sentinel(self):
        mask = self.returned / "mask.tif"
        tifffile.imwrite(mask, np.ones((11, 71), np.uint8))
        self.assertEqual(self.run_cli()[0], 2)
        mask.unlink()
        self.change("x.tif", lambda a: a.__setitem__((0, 0), 0))
        self.assertEqual(self.run_cli()[0], 2)

    def test_connected_slit(self):
        # One connected U. Its two-unit-wide slit has no sample at x=10.
        # All other coordinates, including the upper sides, are analytic.
        import papyrus_uv as app

        if __package__:
            from .fixtures import _grid
        else:
            from fixtures import _grid
        u = np.array([0, 4, 9, 10, 11, 16, 20])
        v = np.arange(6) * 4
        x, y = np.meshgrid(u, v)
        points = np.stack([100 + x, 100 + y, np.full_like(x, 500)], axis=-1).astype(np.float32)
        points[:3, 3] = -1
        src = self.base / "slit.tifxyz"
        _grid(src, points, 0.25)
        prep = self.base / "slit-prep"
        _, pin = app.deliver(prep, src, step=1)
        original = (prep / "surface.obj").read_text().splitlines()
        edited = self.base / "slit.obj"
        with edited.open("x") as f:
            for line in original:
                if line.startswith("vt "):
                    _, a, b = line.split()
                    line = f"vt {u[int(float(a) / 4)]} {b}"
                print(line, file=f)
        restore = self.base / "slit-restore"
        _, pin = app.deliver(restore, src, receipt=prep / "receipt.json", pin=pin, edited=edited)
        a, b = np.meshgrid(v, v)
        actual = np.stack([100 + a, 100 + b, np.full_like(a, 500)], axis=-1).astype(np.float32)
        actual[0, :, :] = -1
        actual[:, -1, :] = -1
        ret = self.base / "slit-return"
        _grid(ret, actual, 0.25)
        r = check.assess(src, restore, ret, pin)
        self.assertEqual(r["status"], "WARN")
        self.assertEqual(r["topology"]["mixed_component_quads"], 0)
        self.assertEqual(r["topology"]["same_component_gap_quads"], 2)
        self.assertEqual(r["topology"]["source_components"], 1)

    def test_close_components_can_have_small_jump(self):
        # No threshold on Euclidean jump gives correct topological membership.
        owners = np.array([[1, 2], [1, 2]], np.int32)
        valid = np.ones((2, 2), bool)
        xyz = np.array([[[1, 1, 2], [1.001, 1, 2]], [[1, 1.001, 2], [1.001, 1.001, 2]]], np.float32)
        mixed = check.components.joins(owners, valid)
        self.assertTrue(mixed[0, 0])
        self.assertLess(check.components.jumps(xyz, valid, mixed)["max_adjacent_jump"], 0.002)


if __name__ == "__main__":
    unittest.main()
