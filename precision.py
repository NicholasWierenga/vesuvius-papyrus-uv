"""Check an edited metric chart before accepting its float32 import.

One source-lattice interval is nominally 1 / scale[axis] metric UV units.
This check assumes a chart with a four-unit downstream sampling step.
A displacement above 1/4096 of one step is outside this conservative scope.
The chart may change shape, but each axis must still span at least one step
or the original extent for a smaller input. The span test is global. It
cannot verify local distortion or recover an editor's intended scale.

The caller verifies source correspondence first and separately validates the
native float32 and snapped triangulations after this check. The input here is
the stored float64 parse of the text, not unbounded-precision decimal geometry.
"""

from __future__ import annotations

import numpy as np

import edit_check
from patchobj import metric

STEP_UV = 4.0
LIMIT_UV = STEP_UV / 4096


def check(mesh, faces, scale, uv):
    """Return a JSON-ready import report or raise ValueError before output."""
    raw = np.asarray(mesh.raw_vt)
    native = np.asarray(mesh.vt)
    uv = np.asarray(uv)
    faces = np.asarray(faces)
    scale = np.asarray(scale, dtype=np.float32)
    if (
        raw.ndim != 2
        or raw.shape[1] != 2
        or raw.dtype != np.float64
        or native.shape != raw.shape
        or native.dtype.kind != "f"
        or not np.isfinite(native).all()
        or uv.shape != raw.shape
        or uv.dtype.kind not in "iu"
        or scale.shape != (2,)
        or not np.isfinite(scale).all()
        or (scale <= 0).any()
    ):
        raise ValueError(
            "expected aligned float64 UV parse, native UV, lattice nodes and positive scales"
        )

    # A fold or overlap can disappear on conversion even with tiny displacement.
    raw_chart = edit_check.validate(raw, faces)
    used = np.zeros(len(raw), bool)
    used[faces] = True
    raw = raw[used]
    native = native[used].astype(np.float64, copy=False)
    delta = raw - native
    distances = np.hypot(delta[:, 0], delta[:, 1])
    maximum = float(distances.max())
    if not np.isfinite(maximum) or maximum > LIMIT_UV:
        raise ValueError(
            f"float32 import rounding of {maximum:.12g} exceeds {LIMIT_UV} metric UV units"
        )
    changed = int(np.count_nonzero(distances))
    warnings = []
    if changed:
        noun = "vertex" if changed == 1 else "vertices"
        warnings.append(
            f"Float32 import moved {changed} referenced texture {noun} "
            f"by up to {maximum:.12g} metric UV units."
        )

    # Match the source writer's float32 reciprocal and multiplication order.
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        source_span = np.ptp(metric(uv[used], scale), axis=0)
        raw_span = np.ptp(raw, axis=0)
        native_span = np.ptp(native, axis=0)
    spans = np.array([source_span, raw_span, native_span])
    if not np.isfinite(spans).all() or (spans <= 0).any():
        raise ValueError("nonpositive or nonfinite metric UV span")
    required = np.minimum(source_span, STEP_UV)
    # Below one step, tolerate a single float32 spacing in source text.
    slack = np.where(required < STEP_UV, np.spacing(required.astype(np.float32)), 0.0)
    if np.any(np.minimum(raw_span, native_span) < required - slack):
        raise ValueError(
            "edited UV span below metric minimum for this source "
            f"{required.tolist()} (check for normalized coordinates)"
        )
    return dict(
        raw_chart=raw_chart,
        max_rounding_uv=maximum,
        limit_uv=LIMIT_UV,
        changed_vertices=changed,
        warnings=warnings,
        source_span_uv=source_span.tolist(),
        raw_span_uv=raw_span.tolist(),
        native_span_uv=native_span.tolist(),
        min_span_uv=required.tolist(),
        span_tolerance_uv=slack.tolist(),
    )
