# Why did a V edit move U?

**Try the second grid without editing it.** In this example, rebuilding the saved texture coordinates on a different grid moves U at 18 sites before anyone touches V. Interpolating only the change preserves all the saved U values.

![Three views of the same invented lattice. The first U edit changes 19 sites. The V nudge changes 7. Rebuilding absolute UVs also adds half a unit of U at the 18 sites on ring 3.](two_edits.svg)

[Open the full-size diagram](two_edits.svg) · [Use the companion](README.md) · [See the separate tracing study](RESULTS.md)

## Check one point by hand

Start from a saved U shift that falls by one unit per ring. Three columns to the right of the center, the shift has reached zero.

A grid with spacing 2 skips that point. It samples the shifts at columns 2 and 4, measured from the center. They are **1 and 0**. The midpoint of the straight line through those two samples gives **½**. The new V edit contributes nothing there.

Every ring-3 site is the midpoint of a step-2 edge with one endpoint on ring 2 and the other on ring 4. Each of the six sides has three intervals. Counting each shared corner once gives 18 sites. Rebuilding the absolute coordinates changes **25 sites** relative to the saved map, including the seven intended changes. Repeating the same reconstruction on its own result makes no further change in this example.

## Run the check

From the repository root, run [two_edits.py](two_edits.py) with Python 3.12. It uses only the standard library and needs no input files.

```sh
python -I -S -B reedit/two_edits.py
```

The program interpolates over triangles with exact fractions. It compares the two transfers with a direct update and checks the untouched second grid, shared edges, positive triangle orientation and the unchanged exterior. Expect two `PASS` lines.

| Ring d | Sites | Saved U shift | Intended V change | Extra U from rebuilding |
| ---: | ---: | ---: | ---: | ---: |
| 0 | 1 | 3 | 1 | 0 |
| 1 | 6 | 2 | ½ | 0 |
| 2 | 12 | 1 | 0 | 0 |
| 3 | 18 | 0 | 0 | ½ |
| 4 | 24 | 0 | 0 | 0 |

The drawing shows the 61 sites through ring 4 at their original positions. Marks describe changes in metric UV units. Ring 4 supplies the outer endpoints needed to check the interpolation. Every site farther away is unchanged.

## How the example is built

Use a fully supported 13 × 13 lattice with coordinates 0 through 12, center (6, 6), and starting map (4x, 4y). Columns increase rightward and rows downward. Split each square from bottom left to top right. For offsets (i, j) from the center, let `d = max(abs(i), abs(j), abs(i+j))`.

1. On the grid spaced by 3, add 3 to the center U. Linear interpolation gives the saved shift `max(0, 3 − d)`.
2. Sample that saved map on the grid spaced by 2. Add 1 to the center V. The intended change is `max(0, 1 − d/2)` in V alone.
3. Compare interpolating the edited absolute coordinates with interpolating the difference between the edited and untouched samples and adding it to the saved map.

Why start four metric units apart? A one-unit lattice with this U edit would flatten some triangles. Here, if two positions are separated by a maximum coordinate difference of r, their ring distances differ by at most 2r. Each shift changes by at most 2r, while the base map separates the positions by 4r in at least one coordinate. The edited map keeps them apart.

The center is a node of both grids. Thirteen vertices per side give the smallest centered square with complete, unshortened steps of both sizes and room for ring 4. If shortened outer tiles are allowed, an 11 × 11 grid suffices with the edit at (6, 6). The script checks that smaller case too.

## Which route to use

If the formula is known, **add the seven changes directly**. If the edit arrived as a revised coarse mesh, keep its exact untouched seed and verified vertex correspondence. Interpolate the edited-minus-seed displacements and add them to the detailed saved map. Check that a zero edit leaves every coordinate unchanged. Validate the resulting triangles and support separately.

The counts depend on this affine starting map, shared center, diagonal and complete support. Holes, seams or different sampling can change them. This exercise covers texture coordinates only. It makes no claim about edited geometry, native raster values, file identity or editing time.

Grid conventions follow [Papyrus UV](../METHOD.md), revision `114ad354`. The lattice, plot and arithmetic are synthetic.
