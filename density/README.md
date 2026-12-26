# Choosing a proxy step

**For this curved edit, step 2 kept every comparable XYZ error below one voxel. It still lost 11 reference points and added 3.** Use the full-density workflow when matching support is essential. If editor size is the limit, measure the prepared folders first. A smaller step samples bends more densely, but the files can grow quickly.

These are results for one [scripted nonlinear warp](../nonlinear/README.md) on seven known inputs. The step-2 and step-4 comparison was planned after seeing the step-8 result. Every case stayed in. XYZ discrepancies measure agreement with the same edited full mesh after Villa conversion. They do not measure a tracing's physical accuracy or predict an error bound for your own edit.

| Editor and return | Prepared bytes | RMSE | Median | p95 | Maximum | Points lost / added |
|---|---:|---:|---:|---:|---:|---:|
| Step 8, restored | 1,275,239 | 0.9983 | 0.2186 | 2.4069 | 7.9764 | 39 / 57 |
| Step 4, restored | 3,756,187 | 0.2619 | 0.0563 | 0.6380 | 2.4187 | 20 / 10 |
| Step 2, restored | 14,094,040 | 0.0563 | 0.0119 | 0.1343 | 0.6784 | 11 / 3 |
| jhr8, transferred | 26,360,686 | 0.1355 | 0.0093 | 0.2475 | 4.1752 | 11 / 2 |
| Full, same writer | 57,454,332 | 0 | 0 | 0 | 0 | 0 / 0 |

Bytes sum all seven preparations. XYZ values are native voxels on the same 7,663,086 valid positions, pooled by point. The maximum also matched each method's maximum on its own overlap with the reference. Support counts use the entire union. Four-corner quads had the same lost and added counts as points here. The full reference had 7,663,126 points and 7,644,953 complete quads. The same-writer full control was a separate full-grid export, not an additional `--step 1` trial.

- **Step 8** had the smallest prepared payload. An edit with bends between its vertices could not be recovered just by restoring the original geometry.
- **Step 4** took about 2.95 times the step-8 bytes. Errors fell at 6,224,887 shared sites but rose at 595,441. The remaining 842,758 tied.
- **Step 2** took about 3.75 times the step-4 bytes. All seven case RMSEs were lower than the transferred [jhrch7 adaptive control](https://github.com/jhrch7/vesuvius-tifxyz-adaptive-export/tree/36a9ea869eaaccba8361061d3f257cc58c3ba8f0). That control still had a lower pooled median. Step 2 was closer at 1,749,717 sites, farther at 1,404,530 and tied at 4,508,839.
- **Full** was the only tested choice to meet exact point and quad support plus a maximum error of 0.01 voxel across all seven cases. No lifted proxy passed that check on any case. Even relaxing the maximum to 1 or 5 voxels left the full control as the only seven-case match when support had to be exact.

## Check your own budget

Use Python 3.12 with the [project dependencies](../requirements.txt) and the [original operator instructions](../README.md). Run from the repository root with fresh, private output paths. Keep the input grid and store each preparation SHA-256 separately.

```sh
python papyrus_uv.py prepare input.tifxyz prep-2 --step 2
python papyrus_uv.py prepare input.tifxyz prep-4 --step 4
python papyrus_uv.py prepare input.tifxyz prep-8 --step 8
python density/payload.py prep-2 prep-4 prep-8 --budget-bytes 1000000
```

`payload.py` compares existing directories and checks the OBJ digest and common source identities in the receipts. The minimum is the prepared OBJ plus its required receipt. Staged size includes all other regular files in each folder, even unrelated leftovers. The budget is inclusive. Use `--json` to inspect the inventory. It checks consistency, not the provenance of a receipt or the quality of an edit.

A smaller editor need not save working space at import. Step 2 expanded to **60,944,294 OBJ bytes**, compared with 59,187,539 for the edited same-writer full control. The local original geometry, expanded output, separate restore receipt and resulting grid all need space. The jhr8 cost above uses its original OBJ only. The two published sidecars added 1,645,724 bytes, giving the earlier total of 28,006,410. The benchmark transfer did not read them. The original writers differ. After reserialization for this edit, the jhr8 OBJ was smaller than step 2 in three cases.

## Check an existing return

`returns.py` compares already imported, unmasked metric grids. Supply the actual edited OBJ used for each import and its return folder. All pairs must represent the same source, edit and frame. The reader checks geometry and dimensions but cannot infer that pairing. Use the same `--uv-metric --uv-downsample=4` conversion. No native executable runs in this diagnostic.

```sh
python density/returns.py --reference full-edit.obj full.tifxyz --candidate s2 detail-2/surface.obj result-2.tifxyz --candidate s4 detail-4/surface.obj result-4.tifxyz
```

`pair` uses each return's own overlap with the full reference. `common` restricts errors to positions valid in every supplied return. Use both alongside lost and added counts. `strict` uses the whole pairwise overlap and requires exact support. The reader checks integral face-used UV bounds, downward V and corresponding native dimensions. Each grid is limited to four million positions. A refusal or an empty intersection gives no evidence of fidelity.

[Individual cases](cases.csv) · [Grouped results](pooled.csv) · [Matched-site changes](changes.csv) · [Reproduction](REPLAY.md)

All 14 new preparations, edits, restorations and imports succeeded with the precision guard active. No native warnings appeared. The operator still warns to preserve metric UV units and check output dimensions. A continuous UV estimate does not guarantee raster membership. The seven step-2 jobs took 25.83 s combined, step 4 took 20.65 s on the study machine. These elapsed times include edit and verification work. Older runs did not record an equivalent end-to-end timer.

This supplement was implemented and checked by Codex and AI workers. No human editing trial or endorsement is implied. Run the ten generated-file and lattice checks from this directory with `python -B -m unittest test_payload test_returns`. See [data terms and credits](../DATA.md).
