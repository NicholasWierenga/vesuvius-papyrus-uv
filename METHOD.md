# From source-grid support to an edited OBJ

## Geometric contract

Use the original undisturbed local TIFXYZ grid. U is column and V is row. Both start at zero in this input, even when it was cropped from a larger surface. The operator does not infer a crop's original offset. Preserve such registration separately. Geometry is stored in XYZ order, unscaled and unshifted. Metric texture coordinates are grid indices multiplied by the binary32 reciprocal of the corresponding metadata scale. With scale 0.05 the factor is 20 on each axis.

All XYZ images must be matching single-page, top-left float32 planes. A usable vertex has finite nonnegative X and Y and strictly positive Z. An optional single uint8 mask page can be the same size or an integer multiple on each axis. Any zero in that vertex's mask block invalidates it. This targets the current directory reader. Older readers used other rules. An isolated point without a complete incident quad does not support a face. A **complete cell** has all four usable corners. This condition defines the projected reference domain. It is independent of the areas or angles of the 3D triangles.

## Compact editing mesh

1. Mark complete unit cells. Partition the field into stride-sized tiles starting at the input origin. Include shorter final strips. Skip empty tiles. Keep full tiles as rectangles. Within each mixed tile, form runs of complete cells in each row and merge identical runs across consecutive rows.
2. Retain every rectangle corner. Split shared edges at the union of neighboring endpoints. Triangulate each rectangle using the bottom-left to top-right diagonal and subdivide the two legs at required junctions. Exact integer UVs provide an unambiguous shared grid. Every exported vertex uses an original supported XYZ value. No additional points are guessed inside a hole.
3. Separate the two vertex fans at a diagonal-only cell contact. Preserve this split on return. An editor must not weld these indices. Editing the two copies to different UV values cannot map to a single source point and is refused. Do not mesh adjacent crops independently if a common seam is required.

The rectangle interiors partition the complete domain. The subdivision adds no area and does not omit material. Its piecewise planar XYZ between vertices can be far from the source. The normals are area-weighted graphics aids recomputed from incident faces, with a fallback for zero accumulated normals. The method does not certify 3D geometry, native rendering normals, or material continuity.

## Correspondence and transfer

The preparation receipt identifies each exact input file, shape, scale, step, counts and proxy digest. Restoration verifies the separately supplied receipt digest against a single immutable byte snapshot. It regenerates the pre-edit proxy and checks the digest. Intended edited OBJ bytes can be verified against their own independently retained SHA-256. The parser and recorded digest use that same snapshot. Keep a separate editor job record of the source, prepared proxy and intended edit. A foreign edit can have identical positions and topology. Without a trusted association, there is no proof of identity across applications.

Use positive one-based triangular OBJ indices with position and texture references. Vertex positions and their order must be preserved after binary32 conversion. Changes of face order, cyclic starting corner, texture numbering, material and normal metadata do not affect a valid correspondence. Reversed faces, seams at one position index or moved geometry fail. Preserve the original units and orientation. Input groups, materials and custom normals are not reconstructed.

For each original vertex incident on a complete cell, find every covering proxy triangle by integer scanlines. Interpolate its edited texture coordinates using barycentric weights. Require agreement among all incident pieces within 1e−9 plus 32 binary64 machine epsilons times the coordinate magnitude. No extrapolation across unsupported cells is performed. Attach the lifted coordinates to the original full XYZ lattice and retessellate using the native diagonal. The result contains the full original **supported** XYZ corners. It is an intermediate for a new native import.

## Why the checks are separate

* A small change in coordinates can flip a thin triangle. Validate positive orientation and absence of positive-area overlaps in the input parsed as binary64, again after native binary32 rounding, on the detailed binary32 mesh and at the native fixed-point raster vertices. Reject when the orientation or comparison budget is exhausted. Overlap uses separating-axis tests and exact dyadic-sign fallback. Boundary touches are permitted. Initial decimal text beyond binary64 precision is outside this guarantee.
* Reject input-contract rounding above 1/1024 metric UV unit in Euclidean norm. Report smaller nonzero changes. The exact decimal expansion of each emitted binary32 texture coordinate avoids another decimal-text discrepancy. A scale collapse below four UV units along either axis, or below the original extent for smaller sources, fails with a small-source float tolerance. This test catches gross collapse. It cannot authenticate normalization, scale or registration.
* Positive coarse triangles do not imply positive fine triangles if a diagonal changes. A unit square split from top left to bottom right can have both edited triangles positive after its bottom-right corner moves to (0.2, 0.2), yet the opposite diagonal in the fine mesh inverts one face. Always check the result.
* A map can change inside a face even when every original lattice value agrees. Evaluate the difference between the edited proxy map and the retessellated map at vertices of their common refinement. These include integer sites and intersections with horizontal, vertical and native diagonal edges. Within each refinement triangle the difference is affine, so its norm is maximized at a corner. Coordinates of the crossing events use integer arithmetic. The reported distances use floating arithmetic, with no outward-rounding certificate.
* `warp.max_rounded_error` compares the accepted binary32 edit with the lifted binary32 map. `raw_to_snapped_uv_estimate` additionally sums the largest input-rounding change and the maximum final snap motion in a common metric UV frame. Convexity bounds the interpolated displacement of each stage by the largest vertex displacement. This estimate concerns the **forward** UV map. It is not a bound on inverse XYZ error or native pixel occupancy. A small edge motion can change which triangle owns a point.

## Inspect the sampled grid

Agreement with a full-resolution import cannot certify topology. In a generated 3 × 15 tracing at scale 0.05, four detached islands each occupied 3 × 3 vertices, with a single empty column between them. The two middle islands were translated horizontally by +1 and −37 in metric UV units. The new facing edges were at U = 121 and 123. With a four-unit sampling step, no sample fell in that gap.

| Layout | Valid positions | Complete cells | Connected cell components | Largest horizontal XYZ step |
|---|---:|---:|---:|---:|
| Original | 400 | 324 | 4 | 4 voxels |
| Gap of six metric units | 400 | 324 | 4 | 4 voxels |
| Gap of two metric units | 400 | 333 | 3 | 542 voxels |

All three returned grids measured 11 × 71. The full edited reference and restoration produced identical XYZ arrays. Nine new cells in the last row of the table joined samples on separate source components. This is a sampling failure. Its frequency on real surfaces is unknown. Screen the actual returned grid for implausible jumps and gaps that disappeared, including slits within one component. A change of sampling density or a larger gap can change which cells survive. Check the resulting grid again after any change.

## Practical bounds

The source is limited to two million positions and 125,000 complete quads. Parsed single planes are capped at 32 million samples. Support checks cap triangles at 250,000, texture vertices at one million and edited OBJ size at 128 MiB. Use steps from 1 to 64. The metric raster check rejects over 64 million slots, excessive extent and overlap checks beyond the documented constants in `edit_check.py`. Empty meshes and multi-page TIFFs are refused. These limits are implementation safeguards, not scaling measurements. Use closed input files and fresh output directories with exclusive use of the destination. Save each new edit to a distinct file.
