"""In-memory checks for OBJ edit import. No mesh, cache or service is needed."""

import json
from types import SimpleNamespace
import unittest

import numpy as np

import edit_check
from patchobj import metric
from precision import LIMIT_UV, check


UV = np.array([[0, 0], [1, 0], [0, 1], [1, 1]], dtype=np.int32)
FACES = np.array([[0, 1, 2], [1, 3, 2]], dtype=np.int32)
SCALE = np.array([0.01, 0.01], dtype=np.float32)


def chart(coords):
    raw = np.asarray(coords, dtype=np.float64)
    return SimpleNamespace(raw_vt=raw, vt=raw.astype(np.float32).astype(np.float64))


def square(coords):
    return check(chart(coords), FACES, SCALE, UV)


class Precision(unittest.TestCase):
    def test_two_folds_hidden_by_rounding(self):
        cases = (
            [(0, 0), (100.0000037, 0), (0, 100.0000037), (50.0078107, 49.9921895)],
            [
                (1000000, 1000000),
                (1000100.031, 1000000.031),
                (1000000.031, 1000100.031),
                (1000050.032, 1000049.970),
            ],
        )
        for raw in cases:
            native = edit_check.validate(chart(raw).vt, FACES)
            self.assertGreater(native["min_determinant"], 0)
            with self.assertRaisesRegex(ValueError, "nonpositive UV determinant"):
                square(raw)

    def test_overlap_hidden_by_rounding(self):
        # The narrow strip of positive-area overlap disappears in float32.
        raw = [(0, 0), (100, 0), (0, 100), (0, 99.999999), (99.999999, 0), (100, 100)]
        uv = UV[[0, 1, 2, 2, 1, 3]]
        f = np.arange(6, dtype=np.int32).reshape(2, 3)
        mesh = chart(raw)
        edit_check.validate(mesh.vt, f)
        with self.assertRaisesRegex(ValueError, "positive-area overlap"):
            check(mesh, f, SCALE, uv)

    def test_clear_controls(self):
        with self.assertRaisesRegex(ValueError, "nonpositive"):
            square([(0, 0), (100, 0), (0, 100), (39, 51)])
        result = square([(0, 0), (100, 0), (0, 100), (125, 111)])
        self.assertEqual(result["raw_chart"]["min_determinant"], 10000.0)
        self.assertEqual(result["source_span_uv"], [100.0, 100.0])
        self.assertEqual(result["native_span_uv"], [125.0, 111.0])
        self.assertEqual(result["max_rounding_uv"], 0.0)
        self.assertEqual(result["warnings"], [])
        json.dumps(result, allow_nan=False)

    def test_import_delta_includes_translation(self):
        with self.assertRaisesRegex(ValueError, "float32 import rounding"):
            square(UV * 100.0 + 1000000.030)
        tiny = square(UV * 100.0 + 1000000.0002)
        self.assertTrue(0 < tiny["max_rounding_uv"] < LIMIT_UV)
        self.assertEqual(tiny["changed_vertices"], 4)
        self.assertEqual(len(tiny["warnings"]), 1)
        json.dumps(tiny, allow_nan=False)

    def test_euclidean_limit(self):
        base = UV * 100.0 + 2**20
        result = square(base + [LIMIT_UV, 0.0])
        self.assertEqual(result["max_rounding_uv"], LIMIT_UV)
        self.assertTrue(result["warnings"])
        with self.assertRaisesRegex(ValueError, "rounding"):
            square(base + [LIMIT_UV * 0.75, LIMIT_UV * 0.75])

    def test_normalized_or_one_axis_collapse(self):
        for extent in ([1, 1], [3, 200], [100, 3.9999999]):
            with self.assertRaisesRegex(ValueError, "span"):
                square(UV * extent)
        report = square(UV * [4, 20])
        self.assertEqual(report["min_span_uv"], [4.0, 4.0])

    def test_small_source_metric_and_anisotropy(self):
        scale = np.array([0.3, 0.4], dtype=np.float32)
        expected = metric(UV, scale)
        parsed = np.array([[float(f"{v:.9g}") for v in p] for p in expected])
        result = check(chart(parsed), FACES, scale, UV)
        np.testing.assert_array_equal(result["source_span_uv"], np.ptp(expected, axis=0))
        np.testing.assert_array_equal(result["min_span_uv"], np.ptp(expected, axis=0))
        with self.assertRaisesRegex(ValueError, "span"):
            check(chart(expected * [1.0, 0.9]), FACES, scale, UV)

    def test_bad_correspondence(self):
        mesh = chart(UV * 100.0)
        for v, scale in [(UV[:-1], SCALE), (UV, [0, 1]), (UV, [np.nan, 1])]:
            with self.assertRaises(ValueError):
                check(mesh, FACES, scale, v)
        mesh.vt[3, 1] = np.nan
        with self.assertRaises(ValueError):
            check(mesh, FACES, SCALE, UV)


if __name__ == "__main__":
    unittest.main()
