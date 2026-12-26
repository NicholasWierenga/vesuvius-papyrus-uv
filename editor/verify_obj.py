"""Check a UV-only Wavefront OBJ round trip. Python standard library only.

The original and returned files must already share a native XYZ frame.
No axis conversion, scale fit, material access or topology repair occurs.
"""

from collections import Counter, defaultdict
from decimal import Decimal, DecimalException, localcontext
from itertools import product
from math import floor, isfinite, sqrt
from pathlib import Path
import re
from struct import pack, unpack
from types import SimpleNamespace


ATOL = Decimal("0.002")
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _binary32(x):
    try:
        return pack("!f", float(x))
    except OverflowError as exc:
        raise ValueError("coordinate outside binary32 range") from exc


def _numbers(tag, words):
    arity = 2 if tag == "vt" else 3
    if len(words) != arity:
        raise ValueError(f"{tag} requires {arity} components")
    if any(not _NUMBER.fullmatch(w) for w in words):
        raise ValueError(f"invalid or nonfinite {tag} component")
    result = tuple(Decimal(w) for w in words)
    for x in result:
        f = unpack("!f", _binary32(x))[0]
        if not isfinite(f) or (f == 0 and x != 0):
            raise ValueError(f"{tag} outside binary32 range")
    return result


def _index(text, count):
    if not re.fullmatch(r"[+-]?[0-9]+", text):
        raise ValueError("invalid index")
    n = int(text)
    if not n or abs(n) > count:
        raise ValueError("invalid index")
    return n - 1 if n > 0 else count + n


def _read(path, label):
    xyz, vt, vn, faces, uv_ids = [], [], [], [], []
    triangles, metadata, records = set(), [], Counter()
    groups, obj, smoothing, material = (), "", "", ""
    line = 0
    try:
        with Path(path).open(encoding="utf-8-sig") as stream:
            for line, raw in enumerate(stream, 1):
                fields = raw.partition("#")[0].split()
                if not fields:
                    continue
                tag, words = fields[0], fields[1:]
                if tag == "v":
                    xyz.append(_numbers(tag, words))
                    uv_ids.append(set())
                elif tag in ("vt", "vn"):
                    (vt if tag == "vt" else vn).append(_numbers(tag, words))
                elif tag == "f":
                    if len(words) != 3:
                        raise ValueError("face must be a triangle")
                    corners, normals = [], []
                    for word in words:
                        parts = word.split("/")
                        if len(parts) not in (2, 3) or not parts[1]:
                            raise ValueError("expected v/vt or v/vt/vn")
                        i, j = _index(parts[0], len(xyz)), _index(parts[1], len(vt))
                        if i in corners:
                            raise ValueError("repeated vertex in triangle")
                        corners.append(i)
                        normals.append(vn[_index(parts[2], len(vn))] if len(parts) == 3 else None)
                        if uv_ids[i] and vt[next(iter(uv_ids[i]))] != vt[j]:
                            raise ValueError("UV seam at shared vertex")
                        uv_ids[i].add(j)
                    key = tuple(sorted(corners))
                    if key in triangles:
                        raise ValueError("duplicate triangle")
                    triangles.add(key)
                    faces.append(tuple(corners))
                    metadata.append((groups, obj, smoothing, material, tuple(normals)))
                elif tag in ("g", "o", "s", "usemtl", "mtllib"):
                    value = " ".join(words)
                    records[tag, value] += 1
                    if tag == "g":
                        groups = tuple(sorted(set(words)))
                    elif tag == "o":
                        obj = value
                    elif tag == "s":
                        smoothing = value
                    elif tag == "usemtl":
                        material = value
                else:
                    raise ValueError(f"unsupported OBJ directive {tag!r}")
    except (ValueError, DecimalException, OverflowError, OSError) as e:
        raise ValueError(f"{label} line {line}: {e}") from e
    if not faces:
        raise ValueError(f"{label}: no triangles")
    if len(set(xyz)) != len(xyz):
        raise ValueError(f"{label}: duplicate XYZ")
    used = {j for ids in uv_ids for j in ids}
    summary = {
        "vertices": len(xyz), "faces": len(faces), "vt": len(vt), "vn": len(vn),
        "unused_vt": len(vt) - len(used), "duplicate_vt_values": len(vt) - len(set(vt)),
        "extra_vt_indices": sum(max(0, len(ids) - 1) for ids in uv_ids),
        "group_faces": dict(Counter(g for m in metadata for g in m[0])),
        "object_faces": dict(Counter(m[1] for m in metadata)),
    }
    uv = [vt[min(ids)] if ids else None for ids in uv_ids]
    return SimpleNamespace(xyz=xyz, uv=uv, faces=faces, metadata=metadata, summary=summary,
                           records=(records, Counter(vn)))


def _match(a, b):
    if len(a.xyz) != len(b.xyz):
        raise ValueError("vertex count changed")
    if len(a.faces) != len(b.faces):
        raise ValueError("face count changed")
    if None in a.uv or None in b.uv:
        raise ValueError("unused vertex")

    def cell(point):
        return tuple(floor(x / (2 * ATOL)) for x in point)

    buckets = defaultdict(list)
    for j, point in enumerate(b.xyz):
        buckets[cell(point)].append(j)
    forward, inverse = [], {}
    for i, p in enumerate(a.xyz):
        hits = []
        for key in product(*(range(k - 1, k + 2) for k in cell(p))):
            for j in buckets.get(key, ()):
                if all(abs(x - y) <= ATOL for x, y in zip(p, b.xyz[j])):
                    hits.append(j)
        if not hits:
            raise ValueError(f"unmatched XYZ at source vertex {i + 1}")
        if len(hits) != 1 or hits[0] in inverse:
            raise ValueError(f"ambiguous XYZ at source vertex {i + 1}")
        forward.append(hits[0])
        inverse[hits[0]] = i
    # Every source has exactly one candidate. Equal counts and injectivity
    # imply every target also has exactly one candidate.
    return forward, inverse


def _faces(a, b, inverse):
    keyed = {tuple(sorted(f)): i for i, f in enumerate(a.faces)}
    moved = rotated = meta_changed = 0
    for j, face in enumerate(b.faces):
        mapped = tuple(inverse[k] for k in face)
        i = keyed.get(tuple(sorted(mapped)))
        if i is None:
            raise ValueError(f"triangle incidence changed at returned face {j + 1}")
        n = mapped.index(a.faces[i][0])
        if mapped[n:] + mapped[:n] != a.faces[i]:
            raise ValueError(f"face winding changed at returned face {j + 1}")
        moved += (i != j)
        rotated += (n != 0)
        m = b.metadata[j]
        normals = m[-1][n:] + m[-1][:n]
        meta_changed += a.metadata[i] != (*m[:-1], normals)
    for mesh in (a, b):
        for i, j, k in mesh.faces:
            (u, v), (x, y), (s, t) = mesh.uv[i], mesh.uv[j], mesh.uv[k]
            if (x - u) * (t - v) <= (y - v) * (s - u):
                raise ValueError("non-positive UV winding")
    return moved, rotated, meta_changed


def _expected(pair, edit):
    u, v = pair
    if edit == "identity":
        return pair
    # Metric vt at scale .05. The periodic offset uses the absolute row.
    t = (v / 20) % 128
    if t < 0:
        t += 128
    return u + 4 * min(t, 128 - t), v


def _stats(left, right):
    total = peak2 = maximum = changed = components = f32 = f32_components = 0
    for a, b in zip(left, right):
        delta = tuple(abs(x - y) for x, y in zip(a, b))
        sq = sum(float(d) ** 2 for d in delta)
        total += sq
        peak2 = max(peak2, sq)
        maximum = max(maximum, *delta)
        changed += (a != b)
        components += sum(d != 0 for d in delta)
        n = sum(_binary32(x) != _binary32(y) for x, y in zip(a, b))
        f32 += (n > 0)
        f32_components += n
    return dict(max_abs=float(maximum), rms=sqrt(total / (len(left) * len(left[0]))),
                max_distance=sqrt(peak2), rms_distance=sqrt(total / len(left)),
                changed_vertices=changed, changed_components=components,
                float32_changed_vertices=f32, float32_changed_components=f32_components)


def _charts(faces):
    # Connectivity by shared edge. A point contact can belong to two charts.
    parent, edges = list(range(len(faces))), {}

    def find(i):
        while i != parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, f in enumerate(faces):
        for x, y in zip(f, f[1:] + f[:1]):
            peer = edges.setdefault((min(x, y), max(x, y)), i)
            parent[find(i)] = find(peer)
    charts = defaultdict(list)
    for i in range(len(faces)):
        charts[find(i)].append(i)
    return list(charts.values())


def verify(before, after, *, edit="shear"):
    """Compare by native XYZ, then check oriented faces and absolute metric UVs.

    RMS is per component. The distance metrics use the Euclidean vector norm.
    xyz compares returned to source, uv to the selected edit, uv_edit to source.
    """
    if edit not in ("shear", "identity"):
        raise ValueError("edit must be shear or identity")
    with localcontext() as ctx:
        ctx.prec = 200
        a, b = _read(before, "before"), _read(after, "after")
        order, inverse = _match(a, b)
        moved, rotated, metadata = _faces(a, b, inverse)
        xyz = [b.xyz[j] for j in order]
        uv = [b.uv[j] for j in order]
        expected = [_expected(pair, edit) for pair in a.uv]
        for i, (p, q) in enumerate(zip(expected, uv)):
            if any(abs(s - t) > ATOL for s, t in zip(p, q)):
                raise ValueError(f"UV differs from {edit} oracle at source vertex {i + 1}")
        charts = []
        for fc in _charts(a.faces):
            ids = {k for i in fc for k in a.faces[i]}
            charts.append(dict(first_face=fc[0] + 1, faces=len(fc), vertices=len(ids),
                               vertices_reordered=sum(order[k] != k for k in ids)))
        return dict(edit=edit, atol=float(ATOL), vertices=len(order), faces=len(a.faces),
                    vertices_reordered=sum(i != j for i, j in enumerate(order)),
                    faces_reordered=moved, winding_rotations=rotated, charts=charts,
                    metadata_changed=bool(metadata or a.records != b.records),
                    faces_metadata_changed=metadata, before=a.summary, after=b.summary,
                    xyz=_stats(a.xyz, xyz), uv=_stats(expected, uv), uv_edit=_stats(a.uv, uv))
