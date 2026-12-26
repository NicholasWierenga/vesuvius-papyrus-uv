# Cost of a prescribed Blender deskew on one fresh tracing

**The compact editing handoff took 157,673 bytes with its receipt, versus 5,979,215 bytes at full resolution.** After restoration Villa reproduced all 803,979 valid positions and 801,537 complete cells in the edited full-resolution reference. Every decoded XYZ word matched, including invalid slots.

The operational benefit here is a **37.92× smaller file package to edit**. The original tracing, final large OBJ and native return are still needed. The same known correction could be applied directly in code. That control was fastest, at 1.35 seconds, and produced an OBJ byte-identical to the restored one.

## Scope and fixed task

We measured one scripted correction on a real tracing. Imagine an external layout with a known rightward drift of one unit per sixteen units vertically. Subtract V/16 from U at every corner, preserving V and the file origin. This area-preserving shear yields fractional coordinates and differs from the earlier periodic edit. We did not observe or estimate skew in the original papyrus. This is a synthetic editing task. A genuinely hand-chosen edit may differ.

The [plan](PLAN.md) was recorded before opening geometry. The single original 9.362 µm grid of PHerc0500P2 segment `20250825181907-0` comes from a different specimen than all 44 earlier acquisitions and the seven B10 tracings. We selected the zero-index tracing from two metadata suggestions, excluded the alternate t2 and all other acquisitions, and checked for identical XYZ files against the seven listed public inputs. The earlier 44 are excluded by specimen history. Freshness is relative to these B10 examples. No replacement, retries, labels or CT samples.

## Observed cost

One sequential Windows x64 CPU run per method, in the order shown excluding the shared diagnostic row. Each Blender run started a new isolated background process with matched Y-forward, Z-up axes, scale 1, no splitting, modifiers, materials or normalization. All four passed the exact ordered binary32 XYZ, orientation and UV checks. All programs exited 0. The one stock stride-4 warning reported a skipped coarse face without full support.

| Route | Editable bytes | Prepare s | Blender process s | Restore s | Import s | Elapsed s | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| Full grid | 5,979,215 | 0.440 | 2.200 | — | 2.627 | 5.312 | 183.46 |
| Step 8 and restore | 157,673 | 0.367 | 1.796 | 1.218 | 0.865 | 4.293 | 166.07 |
| Stock stride 4 | 323,191 | 0.522 | 1.791 | — | 0.235 | 2.591 | 160.56 |
| Stock stride 8 | 72,670 | 0.538 | 3.485 | — | 0.205 | 4.277 | 160.71 |
| Direct formula | — | 0.511 | — | — | 0.821 | 1.351 | 55.28 |
| Shared step-8 edit imported directly | 157,673 | 0.367 | 1.796 | — | 0.226 | 2.427 | 160.52 |

**No timing advantage is established.** Preparation, Blender and restoration totaled 3.381 s versus 2.640 s for full preparation and editing. The first native import took 2.627 s, over 1.7 s longer than the restored import. That difference exceeds the entire elapsed gap. Cache state and other activity were uncontrolled. The direct proxy diagnostic reuses the same preparation and edit. Elapsed time includes process setup, digest checks and local bookkeeping, excluding acquisition and independent scoring.

| Blender input | Vertices / faces | Open ms | Edit ms | Export ms | Written OBJ bytes |
|---|---:|---:|---:|---:|---:|
| Full | 32,632 / 64,320 | 129.96 | 49.43 | 59.15 | 4,416,536 |
| Step 8 | 1,128 / 1,777 | 4.77 | 1.47 | 2.52 | 118,571 |
| Stock stride 4 | 2,040 / 3,851 | 8.53 | 4.41 | 4.76 | 242,398 |
| Stock stride 8 | 507 / 904 | 2.75 | 0.78 | 3.15 | 55,158 |

These are operator calls inside Blender. A full launch also includes startup, safety checks, parsing, verification, reporting and shutdown. The step-8 input is 156,634 OBJ bytes plus a 1,039-byte receipt. Separate trusted digests and machine logs are excluded. At restore the original 591,515-byte TIFXYZ and the edited proxy are read, the 156,634-byte original proxy is regenerated temporarily and a 6,041,466-byte detailed OBJ and 3,562-byte receipt are written. Native output totaled 14,453,194 bytes for each equivalent route. A smaller editing file alone does not imply a smaller total workspace.

Peak means the largest observed single-process Windows peak working set across the route, including temporary objects. Full peaked in Blender and the restored path peaked in restore. Concurrent sampled process-tree RSS reached 183.34 and 157.00 MiB respectively. Polls use 10 ms waits plus enumeration time, can miss short peaks and can count shared pages twice. The monitoring process is excluded. Single-core affinity was requested at launch on an Intel Core Ultra 9 275HX with one numeric thread. No measurement of human time, startup repeatability or adoption.

## Fidelity and native support

| Return | Rows × columns | Valid positions | Complete cells | Missing / extra positions vs edited full | Common XYZ RMS / p95 / max |
|---|---:|---:|---:|---:|---:|
| Before edit, stock full | 1,451 × 826 | 804,000 | 801,646 | Different frame | — |
| Full edit | 1,451 × 830 | 803,979 | 801,537 | Reference | — |
| Restored or formula | 1,451 × 830 | 803,979 | 801,537 | 0 / 0 | 0 / 0 / 0 |
| Step 8 without restore | 1,451 × 830 | 803,979 | 801,537 | 0 / 0 | 5.433 / 11.531 / 35.370 |
| Stock stride 4 | 1,421 × 816 | 770,210 | 767,842 | Different frame | — |
| Stock stride 8 | 1,401 × 778 | 722,749 | 720,504 | Different frame | — |

All three aligned alternatives had zero lost or added complete cells. Without restoration 802,024 of 803,979 common positions differed by more than 0.01 native voxel. Only 987 matched exactly. The compact direct and restored routes used exactly the same edited Blender file.

The 293 × 168 input has 32,635 valid points, of which 32,632 participate in 32,160 complete quads. No separate mask was present. Validity uses finite XYZ, nonnegative X and Y and positive Z. A cell needs four valid corners. The edited full sampling pitch is approximately 4.000302 by 4 in metric UV. We require identical face-used UV extrema and actual grid dimensions before comparing absolute locations. We did not treat a different grid's count deficit as paired losses.

A secondary exact source-grid area audit compared the stock alternatives without fitting or interpolation. Of 32,160 complete-cell area units, stock stride 4 omitted 1,352 across 1,354 cells and stride 8 omitted 3,232 across 3,232 cells. Neither added unsupported area. Both the full and compact B10 inputs covered all of it. The unedited stock full OBJ had different indexing but matched the complete-grid writer on all source vertices, XYZ and oriented triangles after exact UV index matching. The raw-order checks in [results.json](results.json) and reindexed audit in [support.json](support.json) capture this distinction.

## A partial gap shared with the full import

The [post-import checker](../finalcheck/README.md) returned **WARN** for the restored Blender edit. One of 801,537 complete cells straddled a gap within a single connected piece. No edge joined separate pieces. Every cell center was covered. The largest neighboring XYZ distance was 4.507 voxels. That maximum is over the entire grid.

A separate calculation intersected the projected triangles with the cell using rational arithmetic. The missing triangle has legs 15/256 and 240/256 of a grid interval after the importer rounds coordinates. Its area is 225/8192 of that cell, or 2.7466%. Before rounding it occupied 2.7663%. All four corners and the center were covered. This small gap extends almost the length of one cell edge. It measures missing area in the flat layout and gives no estimate of a physical displacement.

This follow-up used the existing return, without modifying any trial or threshold. The full reference had the same chart support and output samples. A comparison of their XYZ values alone cannot detect this hazard. Inspect the sampled chart before using a complete cell to interpolate.

## Reproduction

Use the pinned B10 checkout with this `deskew/` directory, its existing `editor/` and the root Python modules. Run on trusted local files. Keep the geometry, logs, receipts and native files private. The [source manifest](source.json) supplies the exact public prefix and SHA-256 pins for the four TIFXYZ files from the [Vesuvius Challenge data bucket](https://registry.opendata.aws/vesuvius-challenge-herculaneum-scrolls/). Use an authorized copy in a folder containing only those four files. No data retrieval is performed by the runner.

Use the [release dependencies and official Villa binaries](../REPRODUCE.md), the [isolated Blender interpreter](../editor/USAGE.md) and psutil 7.2.2 in the launcher. Measured on CPython 3.12.16 with the Windows x64 official Blender 4.5.18 LTS Python module build `4b433dc91dcc` under CPython 3.11.9. The [release pins](software.json) are byte checks. Use a checkout with LF line endings (for example, `git -c core.autocrlf=false clone`). The [original Windows fingerprints](measured-windows.json) record the earlier CRLF copies of `lift.py` and `oracle.py`. The distribution pins differ only for those two files after line-ending conversion. The packaged launcher adds a preflight-only switch and supports a conventional Windows virtual environment alongside the measured embedded interpreter layout. The timed commands and actual editor script are unchanged.

From the checkout root with the four PowerShell variables set to the local source directory, binary directory, bpy interpreter and a fresh output path with an existing parent, run

```powershell
$env:OMP_NUM_THREADS = '1'
$env:OPENBLAS_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
python -B deskew/bench.py --release . --source $source --bin $bin --bpy $bpy --out $out --preflight
python -B deskew/bench.py --release . --source $source --bin $bin --bpy $bpy --out $out
python -B deskew/report.py --release . --source $source --run $out --output "$out/results.json"
python -B deskew/support.py --release . --source $source --run $out --output "$out/support.json"
```

Check every trial for completion before scoring. Preserve any refusal and stop the comparison on incomplete outputs. The release CLI uses step 8 and both retained SHA-256 digests. The dense editor case uses `patchobj.full_grid` and the same OBJ writer. Stock controls use native `--keep=6.25` and `--keep=1.5`, prune only unreferenced indices and use that writer before editing. Both export and conversion time are charged. Native reimport always uses `--uv-metric --uv-downsample=4`. Unedited native `--keep=100` is a separate baseline. No score-based shifts, rescues or mesh replacements.

Credit [Giorgio Angelotti et al., Vesuvius Challenge](https://scrollprize.org/data#how-to-cite) and the original tracers. Derived measurements of changed UVs and restored geometry retain [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/). See [the project credits](../DATA.md). No endorsement is implied. Codex AI agents implemented and verified this test. No geometry or binaries are supplied.
