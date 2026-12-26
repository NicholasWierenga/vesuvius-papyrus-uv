"""Generate small, original B10 geometry fixtures using only the standard library."""

from pathlib import Path
from struct import Struct


KINDS = ("plain", "groups", "loops", "reindexed", "seam", "twins")
_FLOAT = Struct("<f")


def _xyz(u, v):
    # Quantize the slanted, gently curved sheet once, before decimal export.
    a, b = u - 12, v - 72
    xyz = (
        (178000031 + 198131*u + 1973*v) / 10000,
        (139000047 - 1601*u + 199367*v) / 10000,
        (1030000290 + 76400*u - 12290*v + 336*a*a + 19*b*b + 60*a*b) / 100000,
    )
    return tuple(_FLOAT.unpack(_FLOAT.pack(q))[0] for q in xyz)


def generate(path, kind="plain"):
    """Create an unedited metric OBJ exclusively at path. Return its Path."""
    if kind not in KINDS:
        raise ValueError(f"unknown fixture {kind!r}")
    sites = [(u, v) for v in range(0, 145, 8) for u in range(0, 25, 8)]
    n = len(sites)
    vertices = [None] * n
    textures = [None] * n if kind != "loops" else []
    indices = {}
    for i, (u, v) in enumerate(sites):
        vi, ti = (17*i + 11) % n, (23*i + 7) % n
        if kind != "reindexed":
            vi = ti = i
        vertices[vi] = _xyz(u, v)
        if kind != "loops":
            textures[ti] = (20*u, 20*v)
        indices[u, v] = (vi + 1, ti + 1)

    if kind == "seam":
        textures.append((164, 1280))
    if kind == "twins":
        vertices.append(_xyz(8, 64))
        textures.append((160, 1280))

    faces = []
    for v in range(0, 144, 8):
        if v == 0:
            faces.append("g lower" if kind == "groups" else "g sheet")
        elif v == 64 and kind == "groups":
            faces.append("g upper")
        for u in range(0, 24, 8):
            a, b, c, d = (u, v), (u+8, v), (u+8, v+8), (u, v+8)
            for triangle in ((a, b, c), (a, c, d)):
                corners = []
                for point in triangle:
                    vi, ti = indices[point]
                    if kind == "loops":
                        textures.append((20*point[0], 20*point[1]))
                        ti = len(textures)
                    elif point == (8, 64) and u == 8:
                        if kind in ("seam", "twins"):
                            ti = len(textures)
                        if kind == "twins":
                            vi = len(vertices)
                    corners.append(f"{vi}/{ti}")
                faces.append("f " + " ".join(corners))

    path = Path(path)
    with path.open("x", encoding="ascii", newline="\n") as out:
        for x, y, z in vertices:
            out.write(f"v {x!r} {y!r} {z!r}\n")
        for s, t in textures:
            out.write(f"vt {s} {t}\n")
        for line in faces:
            out.write(line + "\n")
    return path


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--kind", choices=KINDS, default="plain")
    args = parser.parse_args()
    generate(args.path, args.kind)
