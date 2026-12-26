"""Check the authored fixtures against independent counts and coordinates."""

from collections import Counter, defaultdict
from pathlib import Path
from struct import pack, unpack
from tempfile import TemporaryDirectory
import unittest

from fixture import generate


def parse(path):
    vertices, textures, groups, faces = {}, {}, Counter(), []
    group = None
    for line in path.read_text(encoding="ascii").splitlines():
        key, *fields = line.split()
        if key == "v":
            vertices[len(vertices) + 1] = tuple(map(float, fields))
        elif key == "vt":
            textures[len(textures) + 1] = tuple(map(int, fields))
        elif key == "g":
            group, = fields
        elif key == "f":
            groups[group] += 1
            faces.append(tuple(tuple(map(int, f.split("/"))) for f in fields))
        else:
            raise AssertionError(key)
    return vertices, textures, groups, faces


def area(points):
    (x, y), (u, v), (a, b) = points
    return ((u-x)*(b-y) - (v-y)*(a-x)) / 2


def shear(p):
    x, y = p
    offset = y % 2560
    return x + min(offset, 2560-offset) // 5, y


class FixtureTest(unittest.TestCase):
    def test_fixtures(self):
        counts = {"plain": (76, 76), "groups": (76, 76), "loops": (76, 324),
                  "reindexed": (76, 76), "seam": (76, 77), "twins": (77, 77)}
        with TemporaryDirectory(dir=Path.cwd()) as tmp:
            path = generate(Path(tmp) / "grid.obj")
            with self.assertRaises(FileExistsError):
                generate(path)
            unused = Path(tmp) / "unused.obj"
            with self.assertRaises(ValueError):
                generate(unused, "unknown")
            self.assertFalse(unused.exists())
            xyz, uv, _, base = parse(path)
            self.assertEqual(xyz[1], (17800.00390625, 13900.0048828125, 10301.990234375))
            self.assertEqual(xyz[34], (17971.134765625, 15174.6728515625, 10298.333984375))
            self.assertEqual(xyz[66], (17983.76171875, 16450.62109375, 10290.8984375))
            self.assertEqual(xyz[76], (18303.927734375, 16767.046875, 10302.62890625))
            self.assertEqual(set(uv.values()), {(x, y) for x in range(0, 481, 160)
                                                for y in range(0, 2881, 160)})
            probes = [shear(uv[i])[0] for i in (30,34,38,62,66,70)]
            self.assertEqual(probes, [384,416,384,192,160,192])
            for kind, count in counts.items():
                with self.subTest(kind=kind):
                    V, T, G, F = parse(generate(Path(tmp)/(kind + ".obj"), kind))
                    self.assertEqual((len(V), len(T)), count)
                    self.assertEqual(len(set(V.values())), 76)
                    self.assertEqual(len(set(T.values())), 76 + (kind == "seam"))
                    self.assertEqual(len(F), 108)
                    self.assertEqual(G, {"lower":48, "upper":60} if kind == "groups"
                                     else {"sheet":108})
                    for p in V.values():
                        self.assertEqual(p, unpack("3f", pack("3f", *p)))
                        self.assertGreater(min(p), 0)
                    if kind == "reindexed":
                        self.assertEqual((V[41], T[7]), (xyz[34], uv[34]))
                    if kind == "twins":
                        self.assertEqual((V[77], T[77]), (V[34], T[34]))
                    by_vertex, edges = defaultdict(set), Counter()
                    changed, seen, slots, raw, edited = 0, Counter(), Counter(), [], []
                    for face, original in zip(F, base):
                        self.assertEqual(len(face), 3)
                        self.assertEqual([V[i] for i,j in face], [xyz[i] for i,j in original])
                        self.assertGreater(area([V[i][:2] for i,j in face]), 0)
                        tex = [T[j] for i,j in face]
                        raw.append(area(tex))
                        edited.append(area(list(map(shear, tex))))
                        for k, ((i,j), (vi,ti)) in enumerate(zip(face,original)):
                            by_vertex[i].add(T[j])
                            seen[i] += 1
                            slots[j] += 1
                            edges[tuple(sorted((i, face[k-1][0])))] += 1
                            if T[j] != uv[ti]:
                                self.assertEqual((kind,i,j,T[j]), ("seam",34,77,(164,1280)))
                                changed += 1
                    self.assertEqual(changed, 3 if kind == "seam" else 0)
                    self.assertEqual((len(seen), len(slots)), count)
                    self.assertEqual([i for i,v in by_vertex.items() if len(v)>1],
                                     [34] if kind == "seam" else [])
                    if kind == "twins":
                        self.assertEqual((seen[34], seen[77]), (3,3))
                    else:
                        self.assertEqual(Counter(edges.values()), {1:42, 2:141})
                    self.assertEqual(raw, edited)
                    self.assertEqual(Counter(edited), {12800:106, 12480:2}
                                     if kind == "seam" else {12800:108})
                    self.assertEqual(sum(edited), 1381760 if kind == "seam" else 1382400)


if __name__ == "__main__":
    unittest.main()
