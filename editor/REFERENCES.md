# B10 original synthetic OBJ references

These are predetermined arithmetic checks for all six fixtures. Coordinates describe an invented sheet only. There are no image, scan, model or editor inputs. Each generator call writes the unedited OBJ. The fixed edit is evaluated separately.

## Domain and edit

Use all 4 by 19 points on u = 0,8,16,24 and v = 0,8,...,144. Source spacing is 1 and scale is 0.05. A dense source would have 25 x 145 = 3,625 nodes and 6,912 unit triangles. The compact fixture has 54 rectangles with the diagonal from lower left to upper right. Each gives two CCW triangles, for 108 triangles, 324 face corners, 76 unique XYZ points, 42 boundary vertices, 34 interior vertices, 183 edges and 42 boundary edges in the unsplit grid. The grid includes rows at both creases at 64 and 128, so no triangle spans a crease.

Use original metric texture coordinates (U,V) = (20u,20v). The locked edit adds 4 min(t,128-t) to U for t = v modulo 128, leaving V unchanged. The intact UV area is 1,382,400 square metric units both times, or 12,800 per triangle. The original UV range [0,480] x [0,2880] becomes [0,736] x [0,2880]. These are continuous extents, not predictions of importer grid shape or sample centers. At u=8 the following values probe both sides of each crease.

| v | 56 | 64 | 72 | 120 | 128 | 136 |
|---|---:|---:|---:|---:|---:|---:|
| edited U | 384 | 416 | 384 | 192 | 160 | 192 |
| edited V | 1120 | 1280 | 1440 | 2400 | 2560 | 2720 |

## Fixed variants

Indices below are one-based. For the plain OBJ, i = 1 + u/8 + 4(v/8). Each other variant changes only the indicated property.

| Kind | v records | vt records | Distinct UV | g statements | Probe |
|---|---:|---:|---:|---:|---|
| plain | 76 | 76 | 76 | 1 | shared indices, group sheet |
| groups | 76 | 76 | 76 | 2 | groups lower and upper, 48 and 60 triangles split at v=64 |
| loops | 76 | 324 | 76 | 1 | separate vt index per corner, equal values at each shared vertex |
| reindexed | 76 | 76 | 76 | 1 | vertex and texture tables independently permuted with ordered triangle corners preserved |
| seam | 76 | 77 | 77 | 1 | vertex 34 has two UVs, differing by +4 in U on the right |
| twins | 77 | 77 | 76 | 1 | vertices 34 and 77 have identical XYZ and UV, three incident corners each |

For reindexed, vertex i becomes 1 + (17(i-1)+11) mod 76 and texture i becomes 1 + (23(i-1)+7) mod 76. Both multipliers are coprime to 76. The ordinary pair 34/34 becomes 41/7. For seam and twins, only the three incident corners at (8,64) in rectangles to its right get the new texture index. The seam splits the UV pair (160,1280) and (164,1280), or (416,1280) and (420,1280) after the edit. Two adjacent triangles each lose 320 square units, bringing total area to 1,381,760. No triangle folds. Twins instead duplicates the physical ID without changing any face-corner coordinate or introducing any zero-area face. These two variants are ambiguity probes. Keep their results separate from equivalent geometry controls.

## Binary32 references

The source surface has affine X and Y and a shallow quadratic height. The values below follow from exact rational coordinates rounded to the nearest multiple of 1/512 at magnitudes from 16384 to 32768 and 1/1024 from 8192 to 16384. Decimal serialization preserves the entire binary32 value.

| (u,v) | X | Y | Z |
|---|---:|---:|---:|
| (0,0) | 17800.00390625 | 13900.0048828125 | 10301.990234375 |
| (8,64) | 17971.134765625 | 15174.6728515625 | 10298.333984375 |
| (8,128) | 17983.76171875 | 16450.62109375 | 10290.8984375 |
| (24,144) | 18303.927734375 | 16767.046875 | 10302.62890625 |
