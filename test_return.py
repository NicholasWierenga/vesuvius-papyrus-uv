"""The metric comparison grid and its originating tracing have different bounds."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import tifffile
import patchobj


class ReturnSize(unittest.TestCase):
    def test_large_import_is_not_a_source(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "meta.json").write_text(json.dumps({"scale": [0.25, 0.25]}))
            # Match a real return's dimensions, using generated coordinates only.
            shape = (1771, 1200)
            a = np.ones(shape, dtype=np.float32)
            for axis in "xyz":
                tifffile.imwrite(path / (axis + ".tif"), a, metadata=None)
            with self.assertRaisesRegex(ValueError, "source grid"):
                patchobj.load_surface(path)
            with self.assertRaisesRegex(ValueError, "comparison grid"):
                patchobj.load_surface(path, expected_native_yx=shape[::-1])
            _, valid, _, _ = patchobj.load_surface(path, expected_native_yx=shape)
            self.assertEqual(valid.shape, shape)
            self.assertTrue(valid.all())

    def test_each_native_plane_has_to_match(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "meta.json").write_text(json.dumps({"scale": [0.25, 0.25]}))
            for axis, shape in zip("xyz", [(7, 9), (7, 9), (8, 9)]):
                tifffile.imwrite(path / (axis + ".tif"), np.ones(shape, "f4"), metadata=None)
            with self.assertRaisesRegex(ValueError, "comparison grid"):
                patchobj.load_surface(path, expected_native_yx=(7, 9))


if __name__ == "__main__":
    unittest.main()
