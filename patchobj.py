"""Strict indexed OBJ interchange for an original, unscaled TIFXYZ grid."""

from pathlib import Path
from decimal import Decimal
from dataclasses import dataclass
from hashlib import sha256
import json
import numpy as np
import tifffile


def require(value, reason):
    if not value:
        raise ValueError(reason)


def complete(live):
    return live[:-1, :-1] & live[1:, :-1] & live[:-1, 1:] & live[1:, 1:]


def incident(cells):
    h, w = cells.shape
    kept = np.zeros((h + 1, w + 1), bool)
    for i, j in np.ndindex(2, 2):
        kept[i : i + h, j : j + w] |= cells
    return kept


def load_surface(root, *, expected_native_yx=None):
    """Read a source tracing or a native comparison return with known dimensions.

    The benchmark can produce more samples than the input tracing has vertices.
    The operator always uses the source mode and its original two-million limit.
    """
    root = Path(root)
    digests = {}

    def payload(name):
        value = (root / name).read_bytes()
        digests[name] = sha256(value).hexdigest()
        return value

    import io

    def plane(name, kind):
        with tifffile.TiffFile(io.BytesIO(payload(name))) as tif:
            require(
                len(tif.pages) == 1 and tif.pages[0].ndim == 2,
                "expected one two-dimensional TIFF plane",
            )
            page = tif.pages[0]
            require(
                page.dtype == np.dtype(kind) and page.tags.valueof("Orientation", 1) == 1,
                "wrong TIFF sample type or orientation",
            )
            require(
                page.shape[0] * page.shape[1] <= 32_000_000,
                "large plane outside the validated envelope",
            )
            if name != "mask.tif":
                h, w = page.shape
                if expected_native_yx is None:
                    require(min(h, w) >= 2 and h * w <= 2_000_000,
                            "expected a 2D source grid up to two million vertices")
                else:
                    require((h, w) == expected_native_yx and min(h, w) >= 2 and h * w <= 4_000_000,
                            "unexpected or oversized native comparison grid")
            return page.asarray(maxworkers=1)

    meta = json.loads(payload("meta.json"))
    scale = np.asarray(meta["scale"], dtype=np.float32)
    require(
        scale.shape == (2,) and (scale > 0).all() and np.isfinite(scale).all(),
        "expected positive XY scale",
    )
    xyz = np.stack([plane(axis + ".tif", "float32") for axis in "xyz"], axis=2)
    h, w = xyz.shape[:2]
    live = np.isfinite(xyz).all(2) & (xyz[..., 2] > 0) & (xyz[..., :2] >= 0).all(2)
    if (root / "mask.tif").exists():
        mask = plane("mask.tif", "uint8")
        a, b = mask.shape
        require(not (a % h or b % w), "need a same-size or integer-multiple uint8 mask")
        live &= mask.reshape(h, a // h, w, b // w).min(axis=(1, 3)) > 0
    return xyz, live, scale, digests


def sample(xyz, uv):
    return xyz[uv[:, 1], uv[:, 0]]


def metric(uv, scale):
    return (uv.astype(np.float32) * np.reciprocal(np.asarray(scale, dtype=np.float32))).astype(
        np.float64
    )


def normals(points, faces):
    sums = np.zeros_like(points, dtype=np.float64)
    for begin in range(0, len(faces), 65536):
        tri = faces[begin : begin + 65536]
        a, b, c = points[tri].astype(np.float64).transpose(1, 0, 2)
        weighted = np.cross(b - a, c - a)
        for col in tri.T:
            np.add.at(sums, col, weighted)
    length = np.linalg.norm(sums, axis=1)
    sums[length == 0] = [0, 0, 1]
    return sums / np.where(length > 0, length, 1)[:, None]


def _metric_text(value):
    # Print the exact dyadic value passed to the orientation and overlap checks.
    # A shorter decimal can round-trip through binary32 yet change a decimal sign.
    return str(int(value)) if value.is_integer() else format(Decimal.from_float(value), "f")


def write(path, points, vt, faces):
    """One normal, texture coordinate and index per vertex. Never overwrite."""
    points = np.asarray(points, dtype=np.float32)
    vt = np.asarray(vt, dtype=np.float32)
    faces = np.asarray(faces)
    require(
        len(points) > 0
        and points.shape == (len(points), 3)
        and vt.shape == (len(points), 2)
        and np.isfinite(points).all()
        and np.isfinite(vt).all(),
        "empty or invalid vertex arrays",
    )
    require(
        faces.ndim == 2
        and len(faces) > 0
        and faces.shape[1] == 3
        and faces.dtype.kind in "iu"
        and faces.min() >= 0
        and faces.max() < len(points),
        "invalid indexed faces",
    )
    ns = normals(points, faces)
    with Path(path).open("x", encoding="ascii", newline="\n", buffering=1 << 20) as stream:
        # Nine significant digits suffice for binary32 native readback.
        for (x, y, z), (u, v), (a, b, c) in zip(points.tolist(), vt.tolist(), ns.tolist()):
            stream.write(
                f"v {x:.9g} {y:.9g} {z:.9g}\nvt {_metric_text(u)} {_metric_text(v)}\nvn {a:.6f} {b:.6f} {c:.6f}\n"
            )
        for i, j, k in (faces + 1).tolist():
            stream.write(f"f {i}/{i}/{i} {j}/{j}/{j} {k}/{k}/{k}\n")


MAX_OBJ_BYTES = 128 * 1024**2


@dataclass
class Mesh:
    points: np.ndarray
    vt: np.ndarray
    faces: np.ndarray
    raw_vt: np.ndarray | None = None

    def __post_init__(self):
        # A manually constructed legacy Mesh has no higher-precision source.
        if self.raw_vt is None:
            self.raw_vt = np.array(self.vt, dtype=np.float64, copy=True)


def parse(data: bytes):
    """Parse one immutable OBJ snapshot without opening any paths.

    Points use native float32 precision. Each referenced vertex has one
    distinct parsed float64 texture pair (raw_vt), also exposed after the
    float32 native conversion (vt). Unused vertices receive NaNs in both
    arrays. Face order, vertex order and winding are unchanged.
    """
    from array import array
    from io import BytesIO, TextIOWrapper
    from math import isfinite

    require(isinstance(data, bytes), "expected an immutable OBJ byte snapshot")
    require(len(data) <= MAX_OBJ_BYTES, "OBJ exceeds the snapshot byte limit")
    # Numeric buffers avoid retaining a Python tuple and scalar per record.
    points, texture = array("d"), array("d")
    faces, texture_faces = array("q"), array("q")
    with TextIOWrapper(BytesIO(data), encoding="utf-8-sig") as stream:
        for line in stream:
            fields = line.partition("#")[0].split()
            if not fields:
                continue
            key = fields[0]
            if key == "v":
                require(len(fields) == 4, "expected XYZ only at every v")
                points.extend(map(float, fields[1:]))
            elif key == "vt":
                require(len(fields) == 3, "expected UV only at every vt")
                texture.extend(map(float, fields[1:]))
            elif key == "f":
                require(len(fields) == 4, "triangles only")
                for word in fields[1:]:
                    idx = word.split("/")
                    require(len(idx) in (2, 3) and idx[0] and idx[1], "expected v/vt corners")
                    i, j = int(idx[0]), int(idx[1])
                    require(1 <= i <= 2**63 - 1 and 1 <= j <= 2**63 - 1, "invalid face reference")
                    faces.append(i - 1)
                    texture_faces.append(j - 1)
            elif key == "vn":
                require(
                    len(fields) == 4 and all(isfinite(float(s)) for s in fields[1:]),
                    "expected a finite XYZ normal",
                )
            elif key not in {"s", "o", "g", "usemtl", "mtllib"}:
                raise ValueError(f"unexpected OBJ record {key}")
    require(len(points) and len(texture) and len(faces), "empty OBJ")
    t = np.frombuffer(texture, dtype=np.float64).reshape(-1, 2)
    f = np.frombuffer(faces, dtype=np.int64).reshape(-1, 3)
    g = np.frombuffer(texture_faces, dtype=np.int64).reshape(-1, 3)
    with np.errstate(over="ignore", under="ignore", invalid="ignore"):
        p = np.frombuffer(points, dtype=np.float64).reshape(-1, 3).astype(np.float32)
        native = t.astype(np.float32)
    require(
        np.isfinite(p).all() and np.isfinite(t).all() and np.isfinite(native).all(),
        "nonfinite geometry or texture coordinates",
    )
    require(f.max() < len(p) and g.max() < len(t), "invalid face reference")
    # Duplicated texture indices are acceptable only when their parsed
    # numeric pairs are identical. Check every corner, including repeated
    # references within a single triangle and across batches.
    selected = np.full(len(p), -1, dtype=np.int64)
    selected[f] = g
    for start in range(0, len(f), 65536):
        part = slice(start, start + 65536)
        require(
            np.array_equal(t[selected[f[part]]], t[g[part]]),
            "one original vertex has multiple edited UVs",
        )
    raw_vt = t[selected]
    vt = native[selected].astype(np.float64)
    raw_vt[selected < 0] = np.nan
    vt[selected < 0] = np.nan
    return Mesh(p, vt, f, raw_vt)


def read(path):
    """Read one bounded snapshot and parse the same bytes."""
    with Path(path).open("rb") as stream:
        return parse(stream.read(MAX_OBJ_BYTES + 1))


def pruned(mesh):
    ids, remap = np.unique(mesh.faces, return_inverse=True)
    return Mesh(mesh.points[ids], mesh.vt[ids], remap.reshape(-1, 3), mesh.raw_vt[ids])


def full_grid(live):
    """All original complete quads, using the native anti-diagonal."""
    y, x = np.nonzero(complete(live))
    w = live.shape[1]
    quads = (y * w + x)[:, None] + [0, 1, w, w + 1]
    ids, remap = np.unique(quads.ravel(), return_inverse=True)
    faces = remap.reshape(-1, 4)[:, [2, 0, 1, 2, 1, 3]].reshape(-1, 3)
    return np.column_stack((ids % w, ids // w)), faces
