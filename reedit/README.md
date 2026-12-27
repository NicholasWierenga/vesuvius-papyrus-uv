# Continue a metric UV edit at step 2

Use this Python companion when a previously edited Papyrus UV chart has fine detail you want to keep, but you want fewer controls than a full mesh for the next edit. Ordinary absolute interpolation on a new grid can move old UVs even when you make no edit. This tool restores the old chart first and adds only the new displacement. If you already have a full-resolution edit, use ordinary step-1 preparation and restore directly.

[Why the grid matters](TWO_EDITS.md) · [Saved-chart results and storage costs](RESULTS.md) · [Source and rights](../DATA.md)

**Use this for a displacement.** Choose it when a new edit should move the sampled controls relative to the saved chart. A change in global scale or rotation may need the transformation applied to every original position. For a known formula, updating the full chart directly can be simpler. Avoid this workflow when the intended result is a new absolute chart.

## Try it without an input

Run these commands from the root of a clean, trusted checkout of this repository. Use Python 3.12 with the [pinned packages](../requirements.txt). Eight Python modules are checked against their original LF bytes from revision `114ad354`. Use a fresh checkout without stale bytecode. See [setup and scope](../README.md#first-run).

The uppercase words in the commands below are placeholders. Quote paths that contain spaces. Supply canonical absolute local paths without links or `..`, and independently retained lowercase SHA-256 pins. Choose new output folders under existing private parents outside the checkout, original source and kit. For a quick arithmetic check with no packages or output files, [start here](TWO_EDITS.md).

```sh
python -I -B reedit/test_residual.py --base . --scratch FRESH_TEST_DIRECTORY
```

The test creates tiny invented TIFXYZ files, runs file-based public preparations and restorations, and retains the examples in the new scratch directory. Require exit 0 and `test-report.json`. The test deliberately leaves a failed output marked `INCOMPLETE` under `no-output`. Do not use it.

## Continue an edit

1. Start with the unchanged authorized TIFXYZ directory, its old **preparation** receipt and the exact old edited OBJ. Use the receipt hash retained at preparation and the intended edit hash retained at finalization. The receipt must reproduce byte for byte with this dependency. Use a new kit directory.

```sh
python -I -B reedit/residual.py --base . prepare SOURCE KIT --receipt OLD_PREP/receipt.json --receipt-sha256 OLD_RECEIPT_PIN --old-edit OLD_EDIT.obj --old-sha256 OLD_EDIT_PIN
```

2. Retain the printed `sha256` of `KIT/lineage.json` separately as `KIT_PIN`. Review `ordinary_noop_changes` and `ordinary_noop_max` in the report. These measure the effect of ordinary absolute step-2 restoration of this seed. The kit keeps the parent inputs, realized full baseline, pristine proxy preparation, seed and lineage. **Make a copy of KIT/seed.obj outside KIT and edit that copy.** Keep metric units, vertex identities, exact XYZ, one UV pair per vertex and oriented faces. No welding, seams, normalization or vertex reordering. Leave the kit unchanged. Associate the finished file with its kit and independently retain the intended edit SHA-256 as `NEW_EDIT_PIN`. For a no-op test, use `KIT/seed.obj` as the edited file and the prepare response’s `report.seed` as its digest. Keep using the top-level prepare `sha256` as the kit pin.

3. Supply the edited absolute UV coordinates. The program computes their differences from the seed and applies those differences to the detailed chart. Use a fresh output directory.

```sh
python -I -B reedit/residual.py --base . apply SOURCE KIT OUT --kit-sha256 KIT_PIN --edited NEW_EDIT.obj --edited-sha256 NEW_EDIT_PIN
```

4. For **both commands**, require exit 0, one JSON success record, no `INCOMPLETE` marker and the printed `sha256` matching the delivered manifest (`lineage.json` or `summary.json`). The JSON is printed before the marker is removed. Wait for the process to exit. An incomplete input folder or output parent can prevent delivery. Never reuse a failed or partial result. Inspect the report and `OUT/detail/receipt.json`, including the raster dimensions and warnings. The delivered full file is `OUT/detail/surface.obj`. Retain the report, its hash and the original provenance separately. An independent ordinary restore can use the report's `step1_receipt` and `candidate` hashes. Expect its `obj_sha256` to equal `candidate`.

```sh
python -B papyrus_uv.py restore SOURCE FRESH_CHECK --receipt OUT/step1/receipt.json --sha256 STEP1_RECEIPT_PIN --edited OUT/candidate.obj --edited-sha256 CANDIDATE_PIN
```

Use local single-writer storage, ordinary unlinked files, separate output paths with existing parents, and the same software throughout. Keep the source and files stationary. Hashes identify bytes. They cannot establish who edited a file or whether the supplied file was based on the correct seed. Check that association independently. The exact pristine proxy is refused when it differs from the seed. Other valid but unintended edits can pass. Keep a dated record of which copy came from `seed.obj`. Compare the changed control locations and count with the intended edit. Discard an unexpected result, even if the checks pass. For a later revision, the new preparation receipt is `OUT/step1/receipt.json` and the corresponding edit is `OUT/candidate.obj`. Retain their independent pins. The receipt under `detail` describes the restoration.

## What is preserved

For an incident lattice vertex q, let B be the old restored binary32 UV, S the step-2 seed sampled from B and N the new edit parsed at the same binary32 precision. The target is

```text
B(q) + sum_i weight_i(q) * (N(i) - S(i))
```

Weights come from integer lattice triangles of the new proxy. The implementation uses compensated binary64 differences and sums, then checks the full target before writing binary32 UVs. At coincident point contacts it preserves distinct incident fan identities and requires agreeing UVs. Every retained control must recover the edited value. Changes below binary32 resolution can disappear. `raw_only_components` counts parsed text components that differ from the seed yet round to the same control.

Support is component-wise. A component is supported if at least one changed control component has strictly positive barycentric weight in any covering triangle. `support_vertices` counts the union across both components. Cancellation or rounding can leave a supported value unchanged. Outside support the old binary32 bits must survive, and an accepted no-op must reproduce the regenerated `KIT/baseline/surface.obj` byte for byte. Compare that file independently with any prior full handoff you need to preserve. A rejected seed or failed ordinary check can prevent delivery even without an edit. A moved vertex can affect every adjacent triangle. No preservation guarantee extends to arbitrary raster pixels or the continuous layout a person might have intended.

The program regenerates the original preparation and all kit files. It requires valid ordinary restoration of the old edit, seed and new absolute edit. It then prepares step 1 afresh, writes the candidate and runs normal step-1 restoration and readback. No receipt is patched. Adding the displacement to old detail can fold a triangle even when ordinary proxy restoration succeeded. Any such failure stops delivery. Only a strictly smaller step-2 proxy relative to step 1 is supported. The full chart is still held and checked, with extra processing and storage.

## Generated evidence and limits

On a 14 × 14 plane with clipped last cells, the old step-3 edit had 36 controls. Step 2 has 64 and the full mesh has 196. The local request moved one control at (10,10) by +2 U. The expected full edit was independently constructed from an integer triangular basis.

| Case | Ordinary step-2 vertices moved | Residual vertices moved | Ordinary / residual outside support |
| --- | ---: | ---: | ---: |
| No new edit | 14 | 0 | 14 / 0 |
| One local move | 21 | 7 | 14 / 0 |

Ordinary restoration missed the target by at most 1 metric UV unit in both cases. The residual result matched a separately calculated step-1 reference byte for byte in both. The local move affected 24 incident fine triangles. The seed was 6,323 bytes and the detailed file 22,139 bytes, while the retained kit was 44,945 bytes. The practical benefit here is fewer editable controls than step 1 with the original detail preserved.

The tests also cover a masked, unequal-scale grid checked by rational area weights, point contacts, cancellation, a tiny midpoint and 22 refusal cases. These tests exercise generated inputs alone. The [separate saved-chart study](RESULTS.md) checks one scripted handoff on real tracing geometry. The step-1 discrepancy concerns that final chart only. Follow the [downstream imported-grid checks](../finalcheck/README.md) for gaps and false connections before relying on a sampled surface. Preserve all applicable source rights and credits. This companion and tests were developed with AI assistance.
