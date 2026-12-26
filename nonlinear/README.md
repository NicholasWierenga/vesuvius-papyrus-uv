# A smooth edit between coarse vertices

**Restoring XYZ helped on all seven surfaces, but did not reproduce this edit exactly on any of them.** The [first comparison](../RESULTS.md) used a shear whose bends aligned with the stride-eight grid. This follow-up used one smooth horizontal displacement with a period of 23 source rows. A coarse editor samples only the edits at its vertices. Even exact transfer of the resulting triangle map cannot reconstruct bends the editor never sampled.

This is a post hoc sensitivity check on the same seven public meshes. The first result was known. The formula, inputs and comparisons were fixed before this run. Neither edit came from a person flattening papyrus. The distances below measure disagreement with an equally edited full-density native return. They do not measure a physical tracing error.

## What changed

The full reference had **7,663,126 valid points and 7,644,953 complete quads**. On the 7,662,989 sites valid in the reference and both compact returns, XYZ root mean square error fell from **13.802 to 0.998 native voxels**. Of those sites, 7,563,975 improved, 87,634 worsened and 11,380 tied. Restoration recovered 98 missing reference points and lost 20 others. It removed 45 extras and introduced 18. Only PHerc. 343 matched both support counts without any additions or losses. The maximum XYZ discrepancy exceeded 0.01 voxel in every case, ranging from 4.15 to 7.98.

All seven inputs are pooled by sample. Each row uses that method's intersection with the full reference for XYZ. Added and lost counts include the entire union, including cropped edges. The last three columns are in native voxels.

| Edited mesh and return | Editable bytes | Points added / lost | Quads added / lost | RMSE | p95 | Maximum |
|---|---:|---:|---:|---:|---:|---:|
| Full, same writer | 57,454,332 | 0 / 0 | 0 / 0 | 0 | 0 | 0 |
| Stock stride 8, direct | 817,667 | 491 / 624,490 | 512 / 622,716 | 14.162 | 26.671 | 386.713 |
| Compact, direct | 1,275,239 | 84 / 117 | 84 / 116 | 13.802 | 26.050 | 387.008 |
| Compact, restored | 1,275,239 | 57 / 39 | 57 / 39 | 0.998 | 2.407 | 7.976 |
| Unit fallback, direct | 5,731,401 | 1 / 16 | 1 / 16 | 13.205 | 25.260 | 396.790 |
| Unit fallback, transferred | 5,731,401 | 11 / 2 | 11 / 2 | 0.997 | 2.407 | 7.976 |
| Published adaptive, direct | 28,006,410 | 10 / 10 | 10 / 10 | 0.824 | 1.799 | 4.788 |
| Published adaptive, transferred | 28,006,410 | 2 / 11 | 2 / 11 | 0.136 | 0.248 | 4.175 |

**The denser published editor had lower RMS error than the step-8 restoration**, even on direct import. A [later density comparison](../density/README.md) also tested steps 4 and 2. On the same 7,038,630 sites valid in all nine registered arms, RMSE was 1.041 for compact restoration, 0.843 for published direct and 0.141 for published transfer. Its editable files were about 22 times larger. The compact total includes preparation receipts. The published total includes both sidecars. Controls reused known source correspondences without extra receipts. Editable size excludes the required source, working copies and detailed OBJ. The current release wrote 61,066,029 bytes of temporary detailed OBJs for the seven compact restorations.

[Case settings and paired results](cases.csv) give the fixed rectangles and paired comparisons. [All 70 outcomes](outcomes.csv) include per-case median, p95, p99, maximum and counts above 0.01 voxel, with blanks for unavailable comparisons. Count each editor's bytes once, even where both return modes are listed.

## Reproduce the edit

For a local comparison on any original directory listed in [sources.json](../sources.json), run this command from the repository root with the [native tools](../REPRODUCE.md). Use a new private output directory.

```sh
python -B replay_warp.py PATH_TO_TIFXYZ NEW_OUTPUT --bin PATH_TO_VILLA_BIN
```

The command verifies all four source files, prepares the compact mesh, applies the fixed deformation independently to the full and compact meshes, restores detail, and imports all three results. It checks the added and lost samples and quads plus the maximum and RMS errors against [the saved results](outcomes.csv). Floating error summaries use relative and absolute tolerances of 0.000001. This tolerance is for the comparison of reported numbers. The geometric errors themselves can be much larger. Refer to the generated `nonlinear.json` on disagreement. The script tests the current compact and full workflows. It does not run the separate external competitors.

Run `python -B nonlinear/edit.py` from the repository root for a generated NumPy example. No mesh is bundled. For authorized [source copies](../sources.json), follow the [operator instructions](../README.md), using step 8. Compute the edited texture coordinates with `edit_metric(vt, (a, c, b, d))` from [edit.py](edit.py) and the corresponding row in cases.csv. Keep the same vertex order, XYZ values, face orientation and metric units. Retain the edit digest independently. Use both direct import of the edited proxy and receipt-checked restoration followed by import.

Use face-referenced texture coordinates divided by 20 to get source cells (u, v). The box is the intersection of the five unedited bounding rectangles in one case. Its corners are (a, c) and (b, d). Keep the border and exterior fixed. For W = b − a, H = d − c and y = v − c, use

~~~text
θ  = π (u − a) / W
h  = min(0.20, 0.45 π / W) sin²(π y / H) sin(2 π y / 23)
u′ = u + (W / π) atan2(h sin²θ, 1 − h sinθ cosθ)
v′ = v
~~~

The map is continuously differentiable, including across the box edges. Horizontal displacement is at most 0.45 source cell. The determinant is 1 / [(cos θ − h sin θ)² + sin² θ], between 0.819 and 1.221. Since cot θ′ = cot θ − h, negating h exactly inverts the continuous map. Serialization to float32 can erase small shifts.

We evaluated this rule separately at each mesh's vertices, multiplied by 20, rounded to float32 and wrote nine significant digits. The five editors were stock full (`--keep=100`), stock stride 8 (`--keep=1.5`), compact stride 8, unit fallback for partial tiles, and jhrch7's adaptive exporter at 36a9ea8 (`--max-span 8 --fidelity 16`). The published transfer used our barycentric lift on that exporter’s mesh. A full grid regenerated from the TIFXYZ matched the stock full reference at every registered point. A separate replay using the release's edit-digest checks and decimal writer reproduced all seven compact returns, including validity, XYZ planes and saved scales.

## How to interpret the errors

The last three fields in cases.csv are in **metric UV units**, 20 per source cell. At full source nodes the coarse triangle map differed from the prescribed formula by up to 4.7055 units. Rebuilding the fine triangles changed the supplied coarse map by at most 0.000245 at those nodes, yet by up to 0.347 across the continuous faces, including triangle-edge crossings. The node comparison samples the formula. It does not bound the unsampled curve. The receipt measures transfer of the supplied edit, so a small receipt discrepancy alone cannot certify fidelity to the intended warp.

Every import used Windows Villa 54e1f07 with `vc_obj2tifxyz --uv-metric --uv-downsample=4`. We checked the face-used metric endpoints and actual dimensions on the absolute step-four grid. Saved XYZ scale does not define the UV origin. A valid point has finite XYZ, nonnegative X and Y and positive Z. A complete quad needs four valid points. Blank edges stay in the comparison. All direct returns registered, including the cropped stock grid.

**Seven regular-grid continuation returns were unregistered.** This separate stock control extrapolated texture values for 25,334 source vertices outside the coarse triangles. Extrapolation moved both horizontal extrema despite the fixed analytic boundary. Each returned array had the reference dimensions, yet none shared a horizontal lattice coordinate with it. Matching by array index would compare different positions. We retained the failures and left the error fields blank.

Geometry credit goes to the Vesuvius Challenge and Angelotti et al. Data and derived measurements are subject to CC BY-NC 4.0. The original software is MIT licensed separately. Codex and delegated AI workers developed and ran this check. No expert validation or endorsement is implied.
