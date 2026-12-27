# A second edit on a saved chart

When a new proxy samples the old chart at fewer vertices, restoring that proxy can change the detailed result even if the editor did nothing. In this example ordinary interpolation moved **18 extra UV pairs**. [Adding only the new displacement](README.md) kept all of them in place.

[Try a small arithmetic example](TWO_EDITS.md) · [Original Blender study](../deskew/README.md) · [When to check an import](../finalcheck/README.md)

## What was edited

We reused the accepted detailed OBJ from the earlier PHerc0500P2 deskew. Its original geometry has 32,160 complete source cells. We scripted two new local changes. The tracing is real. The edits are prescribed and do not identify a fault in the papyrus. The earlier deskew and these changes share a source. No new Blender session was timed.

We chose the eligible site closest to the grid center, breaking ties by row and then column. The site had to be on both the step-3 and step-2 grids, with regular six-triangle neighborhoods, a supported 7 × 7 square and no step-8 control among the seven sites of the second edit. No substitution was allowed.

1. Restoring the unmodified step-3 seed reproduced the saved full OBJ exactly. Adding 3 to one U control changed 19 detailed UV pairs. That restored file became the baseline for the next edit.
2. On a step-2 proxy sampled from this baseline, the requested change was +1 in V at the same control. A direct update on the detailed chart added 1 at the center and ½ at its six lattice neighbors. The first edit had to stay intact.
3. We checked every indexed UV pair, vertex position, normal, triangle and face index. We also checked the ordinary step-2 seed without the second edit. The same 18 extra U changes were already present in that control.

| Compared with the first revision | UV pairs changed | Unrequested pairs | Triangles touching a change |
| --- | ---: | ---: | ---: |
| Direct edit at full density | 7 | 0 | 24 |
| Ordinary step 2 with no new edit | 18 | 18 | 72 |
| Ordinary step 2 after the V edit | 25 | 18 | 96 |
| Displacement on the first revision | 7 | 0 | 24 |

The unwanted U changes were ½ metric unit each. The displacement result and the direct result agreed byte for byte over the entire 6,041,478-byte OBJ. All **32,625** other detailed UV pairs retained the earlier values. A separate reader checked the saved second-edit differences. The packaged program then used the pinned step-3 preparation and earlier edit to reproduce the baseline, the step-2 seed and the checked final OBJ and receipt. The original comparison used differences of two binary64 interpolations. The companion interpolates weighted control displacements with compensated arithmetic. Both agreed here. Floating-point equality across all possible inputs is unproven.

## What the smaller file costs

| Logical file lengths | Step 2 with displacement | Direct full edit |
| --- | ---: | ---: |
| Indexed UV controls | 8,656 | 32,632 |
| Starting OBJ for second edit | 1,454,314 B | 6,041,466 B |
| Edited OBJ | 1,454,314 B | 6,041,478 B |
| Both editor files together | 2,908,628 B | 12,082,944 B |
| Total newly retained files in each workflow | 15 files, 29,157,366 B | 5 files, 18,066,688 B |

If the kit stays with the operator, exchanging only the starting and edited OBJs would take **75.93% fewer bytes**. We measured file lengths. We did not measure network transfers or operator effort. Keeping the kit, the returned edit and the application outputs costs **61.39% more** in this layout.

The last row counts the eight-file kit, the returned edit and the six application outputs. The other route keeps a two-file step-1 preparation, a full edit and a two-file restoration. The full starting OBJ was already available. The last row overlaps the editor rows and cannot be added to them. It excludes the original source, earlier work already on disk, programs, logs and temporary files. The kit includes new copies of some earlier work. Deduplication and other retention choices change the totals. The program reconstructs the previous full chart more than once.

**A known correction is simpler to script directly.** Here, keeping U from the earlier detailed chart and V from the ordinary edit would also give the requested numerical result. We did not independently deliver a file with that shortcut. The example does not establish a speed advantage or a general need for the companion.

## Downstream check

We rejected the five-way comparison of native returns because the saved scale values differed across methods. The tested Villa importer was revision `54e1f07`, using metric UVs and downsample 4. The direct and displacement OBJs were identical inputs. Their separate imports produced byte-identical X, Y and Z TIFFs. That checks repeatability on that pair.

Each of the five returns matched its own grid replay on 803,979 valid positions and 801,537 complete cells. Each had **one warning for a complete cell spanning uncovered chart area**. A separate readback confirmed equal validity masks, complete-cell masks and the same flagged grid index in these five returns. It did not relax the scale requirement. The earlier Blender study also reported a warning. There is no demonstrated improvement in native sample accuracy or physical placement.

## Reproducibility and rights

The [arithmetic exercise](TWO_EDITS.md) and [companion tests](README.md#try-it-without-an-input) use invented geometry only. They do not reconstruct the stored Blender handoff. This report contains aggregate results. The original geometry, editing files, private receipts and native returns are excluded.

The [source credits and CC BY-NC 4.0 conditions](../DATA.md) apply to the tracing and source-derived measurements. The [software license](../LICENSE) covers the original program. AI agents developed, ran and checked the work. No human trial, adoption or organizer endorsement is claimed.
