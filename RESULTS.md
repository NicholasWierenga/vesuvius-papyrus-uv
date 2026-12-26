# Controlled edit on actual papyrus geometry

**Use the compact mesh as an editing surface and restore the original XYZ before native import.** On the three primary inputs the compact editable files plus preparation receipts occupied 602,499 bytes. Unedited full-resolution OBJs from the same writer occupied 28,010,115 bytes. Reapplying the edit to all original supported vertices reproduced all 3,725,475 valid native XYZ samples and 3,716,949 complete output quads of the full-resolution edited control. The temporary detailed files still occupied 28,014,979 bytes.

The experiment uses a deterministic **synthetic UV edit on existing public geometry**, no CT and no labels. It tests a known deformation. It cannot establish how a different flattening, physical tracing or editor session will perform. The operator does not estimate a flattening.

**A different edit exposes approximation error.** On a [second, nonlinear edit](nonlinear/README.md), the restored result differed from the full-density reference on every surface. A denser alternative did better with larger editable files. The controlled comparison below uses the original piecewise linear shear. Its bends happen to align with the tile edges.

[Primary error maps](figures/OBJ-primary.png) · [Development examples](figures/OBJ-development.png) · [Additional tracings](figures/OBJ-supplementary.png) · [Attribution](DATA.md)

**Interpretation.** An exact match can also reproduce an error in the reference. The [sampling counterexample](METHOD.md#inspect-the-sampled-grid) shows why a close agreement still requires an inspection of the final grid.

## Locked native comparison

Every control used the same source and an identical UV rule evaluated at that mesh's original nodes. The primary reference was the current full-resolution Villa export, edited and reimported with the modern stock tool. See [reproduction](REPRODUCE.md) for the equation, versions, masks, controls and frame checks.

| PHerc. | Source complete cells | Stock stride 8 added / removed area | Stock added / lost return points | Proxy + receipt bytes | Full / editable | Proxy-only max XYZ error, voxels |
|---|---:|---:|---:|---:|---:|---:|
| 9B | 68,841 | 2 / 5,291 | 50 / 132,275 | 214,806 | 60.26× | 48.69 |
| 1447 | 74,395 | 6 / 4,577 | 150 / 114,425 | 311,315 | 45.19× | 122.79 |
| 800 | 5,783 | 0 / 1,367 | 0 / 34,175 | 76,378 | 13.06× | 19.20 |
| 211, supplementary | 21,957 | 11 / 2,768 | 275 / 69,200 | 113,398 | 35.56× | 69.84 |
| 306B, supplementary | 72,826 | 0 / 4,282 | 0 / 107,050 | 240,072 | 57.37× | 387.20 |
| 841, development | 36,338 | 0 / 3,122 | 0 / 78,050 | 176,159 | 38.39× | 79.19 |
| 343, development | 26,354 | 0 / 3,570 | 0 / 89,250 | 143,111 | 34.09× | 84.17 |

The last column measures **direct** reimport of the edited coarse OBJ over shared sample slots. It is a warning about using those 3D approximations. All seven compact proxies matched the exact source UV domain and boundary checks. The restored native returns had **zero added or lost points, zero added or lost complete quads and zero XYZ difference** against the equally edited full-resolution native control. The sum was 7,662,350 valid samples and 7,643,052 reconstructed complete quads. This reference shares the native half-open edge convention. No claim is made to recover source vertices that native full import omits.

At stride 8 only three real grids had any added area. All 19 added cell-area units were in exterior-connected gaps or indentations. The development grids had no added area. Only 211 had enclosed invalid cells (12), none covered by the stride-8 control. The real evidence mainly concerns **retained boundaries and edit transfer**. Synthetic center hole, slit and indentation tests using a same-resolution mask, a 2× block mask and coordinate sentinels each gave the same result. Stock added 138 source-cell area units including 66 enclosed, lost 720, and returned 3,450 extra points while losing 18,000. The compact mesh covered exactly the source domain. The restored returns were identical to the full edited reference.

## Strong controls on the primary set

The table sums logical file sizes and point counts over the three primary inputs. The last column is the largest common-slot discrepancy over the three edited returns **before** optional detail restoration. The proxy treatment deliberately spends more editable bytes than stride 8.

| Input to edit | OBJ bytes | Required or generated auxiliary bytes | Extra / lost return points | Worst XYZ error |
|---|---:|---:|---:|---:|
| Stock full, native writer | 31,453,026 | 0 | 0 / 0 | 0 |
| Stock stride 2 | 7,508,917 | 0 | 150 / 40,225 | 55.49 |
| Stock stride 4 | 1,757,499 | 0 | 125 / 113,200 | 52.03 |
| Stock stride 8 | 398,777 | 0 | 200 / 280,875 | 122.79 |
| Reject any unsupported triangle | 345,556 | 0 | 0 / 283,095 | 122.79 |
| Local refinement to unit cells in mixed tiles | 2,600,797 | 0 | 0 / 0 | 122.79 |
| All boundary vertices + Delaunay, stride 8 | 759,572 | 0 | 0 / 0 | 103.38 |
| All boundary vertices + Delaunay, stride 4 | 1,947,807 | 0 | 0 / 0 | 71.67 |
| Published adaptive span 8, fidelity 16 | 11,848,675 | 748,786 | 0 / 0 | 4.65 |
| meshoptimizer LockBorder at proxy face budget | 763,236 | 0 | 22 / 0 | 66.95 |
| Complete-rectangle proxy | 599,385 | 3,114 | 0 / 0 | 122.79 |

* The native stride-8 returns also added 205 and lost 280,003 complete quads. Applying the exact aligned full-reference validity mask to those returns removed all extra points and still lost all 280,875 missing points. Masking cannot reconstruct missing geometry or improve the interpolated XYZ of retained samples. This privileged control needs the registered reference mask.
* The simple unit fallback and published adaptive exporter both matched the reference with our lift on all seven inputs. The published proxy retained substantially better **direct** 3D fidelity. Its two sidecars are counted separately. The baseline lift experiments used their known source coordinates, with no charge for a new preparation receipt. This favors the controls.
* Delaunay at stride 8 plus our transfer matched five of seven, with residual differences on 343 and 1447. On 800 it matched using just 62,330 bytes against the proposed 76,378. Our fixed shear aligns with stride-8 tile boundaries. Delaunay faces can cross those creases. A different edit can favor different triangles.
* Both meshoptimizer LockBorder and the supplementary explicit boundary-index variant produced identical OBJ pairs on all seven inputs. Despite preserving the boundary indices, every matched-budget output failed UV validity. The raw returns are counted. Nonpositive faces prevented accepting these as safe transfer inputs. This does not characterize meshoptimizer under other error settings or higher budgets.
* An analytical regular-grid continuation control on the stride-8 stock proxies produced fold rejections on four grids. On the remaining three, 343, 9B and 800, the worst XYZ discrepancies were 24.40, 56.47 and 32.20 voxels. This external-edit control approximates the native grid lift and is not an execution of flatboi's solver.

## What the files cost

Across all seven, the original complete-grid OBJs from our writer occupied 57,454,332 bytes. The prepared editable OBJs plus receipts occupied 1,275,239 bytes. Restoring expanded the OBJs to 57,463,385 bytes. The final native directories occupied 118,158,466 bytes. These are logical bytes. The original geometry, edited copies, temporary workspace, reports and outputs also need storage. See [costs.csv](costs.csv) for each item, including source dependency, edit, separate restore report, grid dimensions and measured wall times. The local one-thread integration checks took 0.21–1.90 seconds per restoration, excluding native import. These are single-run observations on a Windows CPU environment, with uncontrolled OS caches. No performance leadership is claimed.

The [comparison table](comparison.csv) includes every method and all inputs, controls that lost material, 3D normal diagnostics, and per-method scale measurements. The proxy's geometry is approximate. For example, 56 proxy faces on 306B opposed a local original bilinear normal estimate. No UV support guarantee establishes 3D fidelity or absence of folds in the underlying scan.

## Post-study validation

The original study used binary32 texture coordinates. Subsequent generated cases exposed stale file attribution, precision loss, accidental normalized output and a point-contact weld in the restored OBJ. Integration added single-snapshot receipt and edit parsing, independent edit-digest checking, binary64 input validation, bounded rounding loss, exact decimal texture output, a minimum span test, explicit pre/post grid sizes, and split vertex fans at corner-only contacts. A clean run on the seven original edits reproduced all prepared files and all native decoded XYZ planes and saved scales. Six detailed OBJs remained byte-identical. On 1447 the detailed OBJ gained one separate corner index. Each triangle's position and texture coordinates remained identical. The locked measurements and failures were retained.
