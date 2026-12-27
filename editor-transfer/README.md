# Blender UV Data Transfer on two exposed examples

**Both full meshes retained their original XYZ and face indices. Both failed the UV orientation check.** The stock converter still wrote both grids. An exit code of zero alone would have missed these changes.

This optional test asks whether Blender's built-in **Nearest Face Interpolated** transfer can replace the source-grid lifting step for a known edit. The two development examples and the prescribed scale-0.05 shear are the same as in the [single-object test](../editor/RESULTS.md). No other cases, hand edits or tuning. These are examples of one setting, with no claim about other surfaces or possible Blender workflows.

## How to repeat the comparison

Use the source checkout with `editor/` and `editor-transfer/` beside the main Python modules. Follow [the editor instructions](../editor/USAGE.md) through the compact edit, full restore and native return. Use only trusted local copies and fresh destinations. The helper checks the raw SHA-256 of `editor/blender_edit.py`. Preserve original file bytes. The editor requires the same official Blender 4.5.18 LTS build `4b433dc91dcc`. Keep inputs, logs and results private.

Run the following from the project root. The first command creates a full mesh with the frozen grid and unedited UVs, loads that target and the already edited compact source, applies the native modifier and exports only the full mesh. The second runs the separate stock converter for diagnostic purposes. The third compares the results against the restored full OBJ and its stock return.

```sh
python -B editor-transfer/run.py --python ../editor-env/Scripts/python.exe --input ../local/input.tifxyz --edited ../local/edited/returned.obj --out ../local/transfer
vc_obj2tifxyz.exe ../local/transfer/output.obj ../local/transfer/returned.tifxyz --uv-metric --uv-downsample=4
python -B editor-transfer/score.py --full ../local/transfer/full.obj --transferred ../local/transfer/output.obj --direct ../local/restored/surface.obj --returned ../local/transfer/returned.tifxyz --reference ../local/returned.tifxyz
```

A non-equivalent result exits 1. Both reported cases are expected to do so. Keep the full output, including failures. A geometry mismatch or split UV blocks node comparison. For a different grid the checker withholds pointwise XYZ results. The check assumes matching trusted sources and the same stock command. It cannot authenticate a historical return.

## Frozen choice

Use complete original quads and the original diagonal, supplied by the frozen `patchobj.full_grid`. Load the two actual OBJs in a fresh, isolated, offline background process with Y forward, Z up, scale one, no clamp or splitting and identity transforms. Give the full target its original metric UVs. Apply Blender's Data Transfer modifier to that target using only UV face corners from the edited source. Choose `POLYINTERP_NEAREST`, object transforms on, `REPLACE` at 1, no maximum distance, islands precision zero. Select the one active layer on each by its actual name. Keep default modifier application including `merge_customdata=True`. Export the selected target only with the original paired axes, UVs on, normal and material output off. No additional geometry editing or postprocessing.

The initial synthetic call tried the literal enum `ACTIVE`, which this Blender build rejected. Naming the active layer worked and reproduced every corner on an identical-geometry synthetic pair. We then froze this setting and ran each development pair once. The trial notes recorded SHA-256 `1cd9f316893387dc8e433a372b25ad64da5d2673db6acf87678408b6154272d4` for the transfer script. The [released script](transfer.py) has SHA-256 `3c9c8754916ff90750ea06e4e7d4af2f59d05658f1d784ab66625fcb7096e961`. It checks the exact bytes of the [released Blender helper](../editor/RESULTS.md). Preserve LF line endings when checking either file. The launch and scoring wrappers reproduce the private checks without including any original geometry. Blender reported three unfreed memory blocks at shutdown in each transfer process (0.001156 and 0.000950 MB). Both processes exited 0.

## What changed

At binary32 precision, both outputs matched every full XYZ and directed face in original order. No vertex acquired multiple UVs. Raw decimal XYZ strings did change. The reference edits had no nonpositive UV triangles. Their node UVs also matched direct application of the formula on the full grid. The nearest-face output passed neither frozen fine UV check. A separate count using exact decimal arithmetic agreed with the binary32 orientation counts.

| Development case | 0841 | 0343 |
|---|---:|---:|
| Full vertices | 36,807 | 26,875 |
| Changed UV nodes | 35,551 | 25,829 |
| Nodes over 0.002 in either UV component | 35,541 | 25,822 |
| Changed UV corners | 212,097 / 218,028 | 153,360 / 158,124 |
| Affected triangles | 72,583 / 72,676 | 52,632 / 52,708 |
| Inverted UV triangles | 687 | 2,162 |
| Zero-area UV triangles | 70 | 60 |
| Mean signed U, V difference | −0.087, −0.063 | −129.052, −5.909 |
| Node UV distance, RMS / p95 / max | 8.697 / 16.072 / 174.278 | 1,632.684 / 5,092.719 / 5,180.917 |

Every node that should have moved did change. UV differences use metric texture units and Euclidean distances. The test compares the transfer to a fixed desired mapping. A closest point in three-dimensional space need not have the target’s original grid coordinates.

## What the converter accepted

The unmodified Villa `54e1f07` importer produced grids with the same referenced UV extrema, axes, four-unit pitch and shape as the corresponding direct controls. The original direct stock return also matched the independent full-resolution stock edit in all decoded XYZ words. We compared the transfer on that fixed lattice, without fitted alignment. Scale estimated from written geometry differed in both returns, as did bounding box and UUID. On 0343 the X scale went from 0.25328 to 4.37171. That metadata does not set the nominal UV sampling pitch.

| Direct comparison | 0841 | 0343 |
|---|---:|---:|
| Grid rows × columns | 1,041 × 1,194 | 651 × 1,685 |
| Valid points, reference → transfer | 908,450 → 907,591 | 658,850 → 728,222 |
| Lost / gained valid points | 901 / 42 | 7,550 / 76,922 |
| Lost / gained complete quads | 959 / 37 | 8,001 / 77,111 |
| Changed XYZ locations on common valid support | 905,172 / 907,549 | 650,208 / 651,300 |
| Changed float32 XYZ words across every slot | 2,717,120 | 2,203,675 |
| Common-valid distance above 0.01 | 904,449 | 649,851 |
| Common-valid XYZ distance, RMS / p95 / max | 6.900 / 14.124 / 90.835 | 872.235 / 1,658.132 / 1,958.638 |

XYZ distances are Euclidean in native coordinates. Validity requires finite coordinates, nonnegative X and Y, and positive Z. There were no mask TIFFs. A quad requires all four corners. Gains and losses are relative to the specified edit and do not establish ground truth or ink recovery.

## Additional work after the compact edit

| Two-object job | 0841 | 0343 |
|---|---:|---:|
| Edited compact source, bytes / triangles | 134,275 / 1,973 | 108,584 / 1,588 |
| Additional full target, bytes / triangles | 6,762,141 / 72,676 | 4,878,188 / 52,708 |
| Transferred full output, bytes | 5,049,973 | 3,627,668 |
| Direct full output, bytes | 6,763,289 | 4,878,879 |
| Target creation seconds, including source load | 0.228 | 0.185 |
| Blender process seconds / peak working set bytes | 2.547 / 196,718,592 | 2.349 / 187,514,880 |
| Native import seconds | 0.801 | 0.911 |

The two jobs together loaded an additional 11,640,329 bytes and 125,384 triangles into Blender. Each route writes a full output. The reference lift also needs the original TIFXYZ. The measurements cover single CPU runs, including Blender startup and shutdown. They do not estimate human effort or establish a speed ranking.

The original geometry is credited to [Vesuvius Challenge and Angelotti et al.](https://scrollprize.org/data#how-to-cite), [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). This comparison uses modified UVs. No meshes, image data, grids or Blender distribution are included. Codex AI agents implemented and checked the test. No endorsement is implied.
