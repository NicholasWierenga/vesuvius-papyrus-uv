# Does a compact OBJ survive a Blender UV edit?

**Yes for both development surfaces under the paired Y-forward, Z-up settings.** The unmodified Blender exports passed the frozen restore command. Both full-detail OBJs were byte-identical to the corresponding direct scripted edits. The default Blender axis pair failed the ordered XYZ check on a synthetic sheet.

[Operator guide](USAGE.md) · [Synthetic design](PLAN.md) · [All 17 crossings](synthetic.csv) · [Both development cases](development.csv)

The [current release](../README.md) adds separate input and edit checks. Replaying preparation, the Blender crossing and restoration on both development inputs with the updated implementation matched the original detailed OBJs and full-resolution native returns. Decoded X, Y and Z agreed at every slot, including missing samples. The output UUIDs differed as expected.

For a separate test we used Blender's [Nearest Face Interpolated transfer](../editor-transfer/README.md) on the two development surfaces. The native converter produced outputs on both, even though UV orientation checks found inverted and collapsed faces. The original-grid approach kept the per-vertex correspondence on these two examples.

## The test that distinguishes the settings

Blender 4.5.18 LTS, build `4b433dc91dcc`, imported an actual OBJ, edited active UV face corners and exported OBJ in a fresh background process. The synthetic sheet has 76 vertices and 108 oriented triangles. The two creases fall on edges. At scale 0.05 the prescribed shear adds 4 × min(t,128−t) to U for t = (V/20) mod 128. The [fixtures](REFERENCES.md) include independent texture indexing, groups and coincident positions.

| Synthetic crossings | Geometry and UV comparison | Frozen ordered topology check |
|---|---|---|
| 5 operator defaults | All within 0.002 per component. UV exact. Each changed 140 of 228 float32 XYZ components across all 76 positions. | 0/5 pass |
| 5 matched Y/Z | Exact UVs, unchanged float32 XYZ and winding. | 5/5 pass |
| 1 matched Y/Z plus reversed vertex order | Directed triangles and UVs equivalent after unique XYZ correspondence. All 76 indices moved. | Refused |

The CSV status records the synthetic correspondence check. It allows unique geometric reindexing and cyclic rotations. The original tool additionally requires exact ordered float32 XYZ. We ran its indexed topology helper separately on these synthetic exports. Full restore uses the source and receipt and was tested on the two development examples below.

All six invalid crossings produced real exports and were rejected by the bridge. These include a flipped triangle, a moved vertex, a weld (76→75 positions and 108→107 faces), a new UV seam, an existing seam and coincident vertices with distinct IDs. The weld first triggered a seam failure. The last two inputs already fail the bridge’s precondition. The frozen topology helper alone accepts coincident positions when the same IDs survive. No geometric fitting or repair was performed.

Default axes (−Z forward, Y up) gave up to 0.0009770625 absolute XYZ component drift. With paired Y/Z, serialized decimal differences reached 0.0000005 on the synthetic sheet. Both profiles lost group labels, including the two-group case, and added an object record. The 324 equal-valued corner aliases reduced to 76 texture records. Defaults also wrote normals and a material sidecar. No interactive viewport was tested.

## Two exposed development cases

Before opening either example we fixed the metric profile from the synthetic comparison, the scale-0.05 shear, step 8, the first frozen restore implementation and one run per case. We checked all seven source hashes, the source TIFXYZ, prepared OBJ and receipt, then used the untouched return. We compared the full OBJ to the direct adaptive step-8 edit. Villa `54e1f07` then imported that restored OBJ using `--uv-metric --uv-downsample=4`. Its decoded grids were compared in place with the corresponding stock full-resolution edited return.

| Case | Compact vertices / triangles | Changed UV corners / total | Native rows × columns | Valid points | Complete quads |
|---|---:|---:|---:|---:|---:|
| 0841 | 1,254 / 1,973 | 5,738 / 5,919 | 1,041 × 1,194 | 908,450 | 905,977 |
| 0343 | 1,046 / 1,588 | 4,747 / 4,764 | 651 × 1,685 | 658,850 | 656,117 |

Both compact crossings kept vertex and triangle order, winding, unit scale 1 and identity object transforms. XYZ decimal differences reached 0.00005 with zero binary32 changes. All corner UVs exactly matched the formula. Read the two indices in each OBJ corner separately. They differed in 5,918/5,919 and 4,761/4,764 corners after export. Blender removed the input normals and added object and smoothing records. OBJ itself declares no physical units.

**Zero differences in 7,019,667 decoded float32 XYZ words**, including invalid points, across 2,339,889 slots. Neither return had a separate mask TIFF. We derived validity from finite XYZ, X and Y nonnegative and Z positive. Validity and four-valid-corner cell maps matched everywhere. Scale matched and the only changed metadata field was UUID.

These are two exposed examples of one controlled UV edit. The result does not validate arbitrary editing, seam splitting, other Blender versions, primary study cases, ink recovery or operator time. Default axes were tested only on synthetic data.

## Cost and provenance

Windows x64, CPU only, one process per case with single-core affinity. The launcher sampled the process peak working set at roughly 10 ms intervals. Blender wall time includes startup, import, edit, export, reporting and shutdown. It excludes parent verification, restore and native import.

| Run | Blender wall seconds | Peak working set bytes | Restore seconds | Stock import seconds |
|---|---:|---:|---:|---:|
| Synthetic, 17 cases | 1.662 median, 1.598–1.766 range | 169,377,792 maximum | — | — |
| 0841 | 1.791 | 168,398,848 | 1.060 | 0.803 |
| 0343 | 1.622 | 168,620,032 | 0.801 | 0.631 |

The Blender Foundation’s [official bpy package](https://pypi.org/project/bpy/4.5.18/) ran in CPython 3.11.9. The ten [runtime archives](runtime.json) totaled 357,248,799 bytes. The launcher used CPython 3.12.16. The hashes below identify the original test files.

| Item | SHA-256 |
|---|---|
| Study Blender edit script, original Windows line endings | `b6789b4f9ac9987b63a1b4996c988a676c0b52cae468f8fbee32c95f6a56fd43` |
| Released Blender edit script, LF line endings | `e54aa7f7b6b33085fc5b54970b230df7d91952375614d9aba2f022f2aafc11e4` |
| Frozen restore entry point | `5880773afeb21a460323e163907a201e190c1fde0efb4f51c514b591a352ffaf` |
| Stock Windows importer | `8ca9e709e2b3eafe0f4c99d8e61c35399b29c168d2eef6683325223ab4b0bb76` |

Original geometry credited to the [Vesuvius Challenge and Angelotti et al.](https://scrollprize.org/data#how-to-cite) under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). Only the prescribed UV edit and derived comparison counts are described here. No original or derived development meshes, grids or third-party software are supplied. Codex AI agents implemented and tested this check. No endorsement is implied.
