"""Deterministic saves during restore, using only newly generated surfaces."""

from contextlib import contextmanager, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
import tifffile

import papyrus_uv as app
import patchobj as io


def stamp(path):
    return sha256(path.read_bytes()).hexdigest()


@contextmanager
def save_after(function, replacement, target):
    """Make a real atomic save at one precise return, without substituting I/O."""
    saved = False

    def on_event(frame, kind, value):
        nonlocal saved
        if saved or kind != "return" or frame.f_code is not function.__code__:
            return
        if function is app._snapshot and frame.f_locals["path"] != target:
            return
        os.replace(replacement, target)
        saved = True

    old = sys.getprofile()
    sys.setprofile(on_event)
    try:
        yield
    finally:
        sys.setprofile(old)
        if not saved:
            raise AssertionError("the intended save was not exercised")


class Snapshots(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source, self.prep, self.pin = self.prepare("one")
        self.receipt = self.prep / "receipt.json"
        self.edit = self.translate("initial", 0.125)
        self.revision = self.translate("revision", 12.0)

    def prepare(self, name):
        source = self.root / (name + ".tifxyz")
        source.mkdir()
        y, x = np.indices((17, 17), dtype=np.float32)
        for axis, values in zip("xyz", (100 + 4 * x, 200 + 4 * y, 300 + x / 8 + y / 4)):
            tifffile.imwrite(source / (axis + ".tif"), values, metadata=None)
        meta = dict(type="seg", format="tifxyz", scale=[0.25, 0.25], uuid=name)
        (source / "meta.json").write_text(json.dumps(meta), encoding="utf8")
        prep = self.root / (name + "-prep")
        _, pin = app.deliver(prep, source)
        self.assertEqual(pin, stamp(prep / "receipt.json"))
        return source, prep, pin

    def translate(self, name, amount, prep=None):
        m = io.read((prep or self.prep) / "surface.obj")
        path = self.root / (name + ".obj")
        io.write(path, m.points, m.vt + [amount, 0.0], m.faces)
        return path

    def restore(self, name, edited, expected=None):
        output = self.root / name
        report, receipt_hash = app.deliver(
            output,
            self.source,
            receipt=self.receipt,
            pin=self.pin,
            edited=edited,
            edited_sha256=expected,
        )
        self.assertEqual(receipt_hash, stamp(output / "receipt.json"))
        self.assertEqual(report["obj_sha256"], stamp(output / "surface.obj"))
        self.assertEqual(report["receipt_sha256"], self.pin)
        self.assertIn("max_rounding_uv", report["input_precision"])
        saved = json.loads((output / "receipt.json").read_bytes())
        self.assertEqual(saved["edited_sha256"], report["edited_sha256"])
        return report

    def test_save_after_topology_keeps_parsed_edit_digest(self):
        first = self.restore("first", self.edit)
        second = self.restore("second", self.revision)
        self.assertNotEqual(first["obj_sha256"], second["obj_sha256"])
        with save_after(app.verify_topology, self.revision, self.edit):
            raced = self.restore("saved", self.edit)
        self.assertEqual(stamp(self.edit), second["edited_sha256"])
        self.assertEqual(raced["edited_sha256"], first["edited_sha256"])
        self.assertEqual(raced["obj_sha256"], first["obj_sha256"])
        self.assertFalse(raced["edited_sha256_checked"])

    def test_edit_save_after_pin_before_parser(self):
        expected = stamp(self.edit)
        first = self.restore("first", self.edit)
        with save_after(app._snapshot, self.revision, self.edit):
            raced = self.restore("saved", self.edit, expected.upper())
        self.assertNotEqual(stamp(self.edit), expected)
        self.assertEqual(raced["edited_sha256"], expected)
        self.assertTrue(raced["edited_sha256_checked"])
        self.assertEqual(raced["obj_sha256"], first["obj_sha256"])

    def test_receipt_save_after_pin_cannot_change_source(self):
        source, prep, second_pin = self.prepare("two")
        self.assertNotEqual(second_pin, self.pin)
        with self.assertRaisesRegex(ValueError, "source"):
            with save_after(app._snapshot, prep / "receipt.json", self.receipt):
                app.deliver(
                    self.root / "wrong", source, receipt=self.receipt, pin=self.pin, edited=self.edit
                )
        self.assertEqual(stamp(self.receipt), second_pin)
        self.assertFalse((self.root / "wrong").exists())

    def test_receipt_save_preserves_original_on_success(self):
        _, prep, second_pin = self.prepare("two")
        first = self.restore("before", self.edit)
        with save_after(app._snapshot, prep / "receipt.json", self.receipt):
            raced = self.restore("after", self.edit)
        self.assertEqual(stamp(self.receipt), second_pin)
        self.assertEqual(first["source"], raced["source"])
        self.assertEqual(first["obj_sha256"], raced["obj_sha256"])

    def test_reject_mismatched_pins_before_decoding(self):
        expected = stamp(self.edit)
        self.edit.write_bytes(b"\xff")
        with self.assertRaisesRegex(ValueError, "edited OBJ.*SHA-256"):
            self.restore("bad-edit", self.edit, expected)
        self.receipt.write_bytes(b"not JSON")
        with self.assertRaisesRegex(ValueError, "receipt.*SHA-256"):
            self.restore("bad-receipt", self.revision)
        self.assertFalse((self.root / "bad-edit").exists())
        self.assertFalse((self.root / "bad-receipt").exists())

    def test_foreign_edit_requires_independent_intended_pin(self):
        # Distinct source metadata alone need not change the prepared OBJ.
        _, prep, other_pin = self.prepare("other")
        self.assertNotEqual(other_pin, self.pin)
        self.assertEqual(stamp(prep / "surface.obj"), stamp(self.prep / "surface.obj"))
        foreign = self.translate("other-edit", 1.0, prep=prep)
        with self.assertRaisesRegex(ValueError, "edited OBJ.*SHA-256"):
            self.restore("rejected", foreign, stamp(self.edit))
        self.assertFalse((self.root / "rejected").exists())
        report = self.restore("unbound", foreign)
        self.assertFalse(report["edited_sha256_checked"])
        self.assertIn("cannot prove editor origin", report["warning"])

    def test_precision_describes_parsed_edit_without_changing_native_uv(self):
        edit = self.translate("fraction", 0.1)
        # Simulate an external editor using compact decimals. The operator's
        # own writer now represents binary32 texture positions exactly.
        lines = edit.read_text(encoding="ascii").splitlines()
        lines = [
            ("vt " + " ".join(format(float(t), ".9g") for t in s.split()[1:]))
            if s.startswith("vt ")
            else s
            for s in lines
        ]
        edit.write_text("\n".join(lines) + "\n", encoding="ascii")
        m = io.parse(edit.read_bytes())
        report = self.restore("fractional", edit, stamp(edit))
        distances = np.hypot(*(m.raw_vt - m.vt).T)
        self.assertGreater(distances.max(), 0.0)
        self.assertEqual(report["input_precision"]["max_rounding_uv"], float(distances.max()))
        restored = io.read(self.root / "fractional" / "surface.obj")
        # This complete synthetic plane has four-voxel XY pitch and a
        # row-major full grid. The original proxy seats must match exactly.
        x, y = ((m.points[:, :2] - [100.0, 200.0]) / 4.0).astype(int).T
        np.testing.assert_array_equal(restored.vt[y * 17 + x], m.vt)

    def test_cli_with_and_without_edit_pin(self):
        for name, extra in (("prior-cli", []), ("pinned-cli", ["--edited-sha256", stamp(self.edit)])):
            target = self.root / name
            args = [
                "papyrus_uv.py",
                "restore",
                str(self.source),
                str(target),
                "--receipt",
                str(self.receipt),
                "--sha256",
                self.pin.upper(),
                "--edited",
                str(self.edit),
                *extra,
            ]
            stream = StringIO()
            with patch.object(sys, "argv", args), redirect_stdout(stream):
                app.main()
            summary = json.loads(stream.getvalue())
            proof = target / "receipt.json"
            self.assertEqual(summary["sha256"], stamp(proof))
            self.assertEqual(json.loads(proof.read_bytes())["edited_sha256_checked"], bool(extra))


if __name__ == "__main__":
    unittest.main()
