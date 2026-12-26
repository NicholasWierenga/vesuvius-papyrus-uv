# Check the native return before using it as a surface

**A perfect XYZ match to a full-resolution import can still contain a false connection.** When a gap falls between native sample sites, four valid samples can become a complete cell across that gap. The reader can then interpolate through unsupported material. This optional command checks the actual returned TIFXYZ. It never changes the OBJ, the input or the returned grid.

## Run after import

Use this add-on with the B10 CPU program that writes the split-contact, full-detail OBJ and a restore receipt. Keep the `finalcheck` folder at the B10 root, or put the B10 root on `PYTHONPATH` and run from the parent of `finalcheck`. Python 3.12, NumPy and tifffile were used. No extra executables, viewer or SciPy are required for the checker. Work on closed, immutable inputs.

The supported import is the modern [Villa 54e1f07 file command](https://github.com/ScrollPrize/villa/blob/54e1f07ad8097953035351f4b1db834ee1d59c99/volume-cartographer/apps/src/vc_obj2tifxyz.cpp) with `--uv-metric --uv-downsample=4`, stretch 1, no source flag, cap, normalization, store or other grid changes. Use the detailed restored OBJ. Calibrating the file by another route does not automatically give an equivalent raster.

```powershell
python -B -m finalcheck $source $detail $returned --sha256 $restorePin
$LASTEXITCODE
```

Here `$source` is the original TIFXYZ, `$detail` contains the detailed `surface.obj` and its `receipt.json`, and `$returned` is the actual native output directory. Use the **restore** receipt digest retained independently when the detailed object was created. The preparation digest belongs to a different step. Keep the machine-readable output private. It includes geometry digests and metric bounds.

| Exit | Decision | Action |
|---:|---|---|
| 0 | PASS | No tested sampled-support hazard was detected. Review the largest jumps and verify the intended edit separately. |
| 1 | WARN | Do not assume continuity. Inspect the original support, chart spacing and returned geometry. Revise the layout or sampling plan before relying on these cells. |
| 2 | INCONCLUSIVE | Stop. Check the restore receipt, source, importer options, shape, sentinels and numerical agreement. No valid topology decision was made. |

If the use case supplies an adjacent-edge limit, add `--warn-jump 20`, for example, to warn above 20 native XYZ voxels. No universal threshold is assumed. A short edge can still span a different component. A long edge can be inherited from the source geometry. The optional limit also checks valid neighbors outside complete cells.

## Reproduce the failure

```sh
python -B -m finalcheck.demo
python -B -m unittest discover -s finalcheck -t . -q
```

The demo generates four 3×3 vertex islands on a 3×15 source grid. Each is separated from the next by one invalid column. The tested metric UV pitch is 20. The inner two texture islands translate by +1 and −37 so their facing edges lie at 121 and 123. No native sample at a multiple of four falls between them. The outer chart bounds and number of valid points stay unchanged.

| Case | Shape | Valid points | Complete cells | Components before → after | Mixed cells | Longest jump, voxels | Decision |
|---|---|---:|---:|---:|---:|---:|---|
| No edit | 11×71 | 400 | 324 | 4 → 4 | 0 | 4 | PASS |
| Gap of 6 | 11×71 | 400 | 324 | 4 → 4 | 0 | 4 | PASS |
| Gap of 2 | 11×71 | 400 | 333 | 4 → 3 | 9 | 542 | WARN |

The demo uses an analytic raster for these rectangles. Each generated source and return matched the recorded native XYZ planes. To retain the generated fixtures under a new private directory, run `python -B -m finalcheck.demo --out trial`. The printed pins apply to that invocation. For a separate native check on generated material, import `trial/gap2/restored/surface.obj` to a fresh destination with the above flags, then check it against `trial/gap2/source.tifxyz` and `trial/gap2/restored`.

## What is compared

1. Bind the original inputs and restored OBJ to the pinned receipt. Reconstruct the exact ordered native unit triangles from the original complete cells. Require the same float32 XYZ and split contacts, exact serialized binary32 texture positions, positive orientation, nonoverlap and the recorded metric bounds. Reject modified OBJ ordering, a mask on the returned grid, inconsistent missing triples, unsupported dimensions and ambiguous samples.
2. Independently replay each [native sample](https://github.com/ScrollPrize/villa/blob/54e1f07ad8097953035351f4b1db834ee1d59c99/volume-cartographer/core/src/SurfaceMeshing.cpp) from the face-referenced bounds. The raster size per axis is the greater of 2 and one plus the floor of the ceiling of the binary32 extent divided by four. Verify actual plane dimensions. Normalize at the endpoints, snap to 1/256 of a raster interval and test integer triangle edges. For positive UV triangles an edge is closed when its vertical increment is negative or when it is horizontal and directed left. A filled rectangle includes its left and bottom samples, excluding right and top. Only the unbiased weights go into the XYZ calculation.
3. Compare all valid point positions against the analytical replay, with an absolute Euclidean discrepancy ceiling of 0.01 native voxel at each common site. `points` and `complete_quads` count extra and lost entries versus replay of this same detailed OBJ. A position or coverage mismatch makes the result inconclusive. The saved metadata scale is measured from geometry and is not used to place the raster.
4. Label four-neighbor **complete source cells**. A diagonal-only contact does not connect two cells. Assign each verified native sample its source triangle and component. Flag complete returned cells whose four samples belong to different components. Count cross-component edges separately. Warn on a component disappearing or splitting. A mixed cell can occur even if no samples are missing, added or displaced. In the two-unit example all 400 positions agreed and ten adjacent edges crossed between components.
5. Independently check the interior of each complete cell against the **snapped** chart. Cancel interior edges and coincident boundary intervals. A remaining boundary segment entering the open unit square exposes a positive-area gap. Without such a segment, coverage is constant in the interior, so center winding also catches a wholly empty square. Edge-only contact does not count. This catches thin slits within a continuous source component. The synthetic connected U-shaped slit test has two such cells with zero mixed owners. `flagged_quads` counts the union, avoiding double counting the nine island bridges.

## Evidence and limitations

[Aggregate observations](observations.csv) are from the three recorded native controls and seven existing metric row-shear returns. All 7,662,350 valid samples agreed exactly. No mixed or gap-crossing cells were detected among 7,643,052 complete real return cells. A second run reproduced the table. These are the same exposed inputs and scripted shear as the B10 study. No new real imports or scientific data were acquired.

The largest adjacent jump reached 112.396 voxels on 306B and 25.005 on 1447 despite passing the default checks. There is no proof of 3D fidelity, correct sheet tracing, safety between samples, equivalence to the intended edit, or successful nonlinear flattening. The checker measures consistency with the supplied restored chart. A common offset in UV can disappear under normalization. An altered scale field or coincident geometry cannot in general be authenticated from XYZ. Independently retain the native invocation and the intended edit provenance. Only the snapped domain is tested for internal gaps. Subpixel changes before snapping can be invisible.

The loaded native return is limited to four million samples. The source and restored mesh limits of B10 also apply, plus bounded work for scanline and boundary checks. Treat any failure to finish as inconclusive. This is a read-only guard. It does not remove cells or make a hazardous grid safe.

Developed and tested with OpenAI Codex. Geometry credit to the Vesuvius Challenge and Angelotti et al. See the [organizer's citation guidance](https://scrollprize.org/data#how-to-cite) and [CC BY-NC 4.0 terms](https://creativecommons.org/licenses/by-nc/4.0/). Respect the upstream data notices and keep registered outputs private. Only original code, generated tests and aggregate observations accompany this add-on.

## Observations on real tracings

All seven grid-aligned edits passed the listed support checks. A separate [Blender deskew trial](../deskew/README.md) returned **WARN** despite a bit-for-bit match to the full-resolution imported XYZ. One complete cell among 801,537 had a partial gap within the same connected piece. Its center was covered and no edge crossed components. Rational clipping found that 2.7466% of the cell was unsupported on the snapped grid. That percentage concerns one cell in the flat layout. These cases do not measure false-positive rates or physical accuracy.
