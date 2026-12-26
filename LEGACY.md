# Earlier Villa UV transfer matched this edit on complete meshes

Villa already accepted three separate OBJ inputs for transferring an external UV edit. [PR 941](https://github.com/ScrollPrize/villa/pull/941) introduced that workflow in May 2026. [PR 2358](https://github.com/ScrollPrize/villa/pull/2358) removed the standalone program on 29 October after integrating the pipeline into flatboi. The [removal commit](https://github.com/ScrollPrize/villa/commit/fd460e32c8bf8a67c9e74a7ec3db4215ae347405) also describes displacement from matching coarse and fine UV bounds at irregular borders.

We compiled the [unmodified 28 October source](https://github.com/ScrollPrize/villa/blob/7154682e174205bcaafe06a4962668becd85bb56/volume-cartographer/apps/src/vc_obj_uv_lift.cpp) locally with MinGW GCC 16.1.0, Eigen 3.4.0 and [Villa’s pinned libigl](https://github.com/ScrollPrize/villa/blob/7154682e174205bcaafe06a4962668becd85bb56/volume-cartographer/cmake/FetchLibigl.cmake#L7-L16). A generated plane using the historical decimated-grid convention matched all 24 expected texture corners. A count mismatch exited 2. A collapsed edit with unchanged counts exited 0.

The retrospective comparison used the seven previously measured surfaces and the same synthetic UV shear. The coarse and fine inputs retained their modern grid units. We ran each combination once on one CPU thread, then used the [stock 54e1f07 importer](https://github.com/ScrollPrize/villa/tree/54e1f07ad8097953035351f4b1db834ee1d59c99/volume-cartographer).

```text
vc_obj_uv_lift coarse_grid.obj coarse_edited.obj stock_full.obj lifted.obj
vc_obj2tifxyz lifted.obj returned.tifxyz --uv-metric --uv-downsample=4
```

All 35 lifts and imports succeeded. The **complete-rectangle proxy**, [jhrch7 adaptive export](https://github.com/jhrch7/vesuvius-tifxyz-adaptive-export/tree/36a9ea869eaaccba8361061d3f257cc58c3ba8f0) at span 8 and fidelity 16, simple mixed-tile fallback, and full-grid control each matched the full edited reference on **7/7 surfaces**. Each reproduced 7,662,350 valid samples, 7,643,052 complete returned quads, the decoded XYZ planes bit for bit and the saved scales.

With stock stride 8, every surface had collapsed or reversed UV triangles. Six returned grids had different horizontal spacing, precluding direct point and quad comparisons. On the one aligned grid, PHerc. 800, the transfer lost 42,596 points and 42,529 complete quads, added none, and differed by up to 240.01 native voxels at common valid points.

The practical contribution to evaluate is preparing a compact mesh, checking correspondence and rejecting unsafe edits. These results establish no unique lift or accuracy advantage. They concern one aligned deformation, without a SLIM solve. The [historical component license](https://github.com/ScrollPrize/villa/blob/7154682e174205bcaafe06a4962668becd85bb56/volume-cartographer/LICENSE) is GPLv3. No comparator code, binary or mesh accompanies this note. Credit [Vesuvius Challenge, Angelotti et al. and the original tracers](https://scrollprize.org/data#how-to-cite) under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). OpenAI Codex assisted with the comparison.
